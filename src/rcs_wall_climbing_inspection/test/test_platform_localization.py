# pyright: basic
"""The main frontend endpoint reaches Wall's actual initialpose adapter."""

import math
from types import SimpleNamespace
from typing import cast

import pytest
from builtin_interfaces.msg import Time
from geometry_msgs.msg import PoseWithCovarianceStamped
from httpx import ASGITransport, AsyncClient

import rcs_wall_climbing_inspection.application as application_module
from rcs_core_service.api.context import AppContext
from rcs_core_service.application.robot import RobotService
from rcs_core_service.domain.robot.state import StateCache
from rcs_core_service.extensions.database import DatabaseManager, create_core_schema
from rcs_core_service.extensions.http import create_http_app
from rcs_core_service.project import ProjectComposition, ProjectRuntime
from rcs_wall_climbing_inspection.application import WallClimbingApplication
from rcs_wall_climbing_inspection.operation_catalog import OPERATION_CATALOG_PATH_ENV


class Publisher:
    def __init__(self):
        self.messages: list[PoseWithCovarianceStamped] = []
        self.subscription_count = 1

    def get_subscription_count(self):
        return self.subscription_count

    def publish(self, message):
        self.messages.append(message)


class UnusedPlannerResource:
    def __init__(self, node):
        pass

    def close(self):
        pass


@pytest.fixture
def localization_app(tmp_path, monkeypatch):
    monkeypatch.delenv(OPERATION_CATALOG_PATH_ENV, raising=False)
    monkeypatch.delenv("WALL_LOCALIZATION_LAYER_ID", raising=False)
    monkeypatch.setattr(application_module, "PlannerGateway", UnusedPlannerResource)
    monkeypatch.setattr(application_module, "LatestPathPublisher", UnusedPlannerResource)
    publisher = Publisher()
    stamp = Time(sec=42, nanosec=123)
    node = SimpleNamespace(
        create_publisher=lambda *_args: publisher,
        destroy_publisher=lambda _publisher: None,
        get_clock=lambda: SimpleNamespace(
            now=lambda: SimpleNamespace(to_msg=lambda: stamp)
        ),
    )
    database = DatabaseManager(tmp_path / "wall.db")
    database.initialize()
    create_core_schema(database)
    runtime = ProjectRuntime(node=node, database=database)
    project = WallClimbingApplication()
    composition = ProjectComposition(runtime, project)
    composition.start()
    robot = RobotService(StateCache("wall-test"), localization=runtime.localization)
    app = create_http_app(
        cast(AppContext, SimpleNamespace(robot=robot)),
        (),
        project_metadata=project.metadata,
        project_routers=composition.http_routers(),
    )
    try:
        yield app, publisher
    finally:
        composition.stop()
        database.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", [None, False])
async def test_common_endpoint_publishes_wall_pose(localization_app, mode):
    app, publisher = localization_app
    body = {"x": 1.25, "y": -2.5, "theta": math.pi / 2, "layerId": 3}
    if mode is not None:
        body["use_global_localization"] = mode
    async with AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False),
        base_url="http://testserver",
    ) as client:
        response = await client.post(
            "/rcs/api/v1/robot/global-localization", json=body
        )

    assert response.status_code == 200
    assert response.json()["data"] == {
        "success": True,
        "status": "published",
        "transport": "topic",
        "target": "/initialpose",
    }
    assert "completion is not confirmed" in response.json()["message"]
    assert len(publisher.messages) == 1
    message = publisher.messages[0]
    assert message.header.frame_id == "map"
    assert message.header.stamp.sec == 42
    assert message.pose.pose.position.x == 1.25
    assert message.pose.pose.position.y == -2.5
    assert message.pose.pose.orientation.z == pytest.approx(math.sin(math.pi / 4))
    assert message.pose.pose.orientation.w == pytest.approx(math.cos(math.pi / 4))
    assert message.pose.covariance[0] == 0.25
    assert message.pose.covariance[7] == 0.25


@pytest.mark.asyncio
async def test_global_search_is_rejected_before_publish(localization_app):
    app, publisher = localization_app
    async with AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False),
        base_url="http://testserver",
    ) as client:
        response = await client.post(
            "/rcs/api/v1/robot/global-localization",
            json={
                "x": 1,
                "y": 2,
                "theta": 0,
                "layer_id": 1,
                "use_global_localization": True,
            },
        )

    assert response.status_code == 400
    assert response.json()["data"]["error"] == "invalid_input"
    assert response.json()["data"]["field"] == "use_global_localization"
    assert publisher.messages == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "path,body",
    [
        (
            "/rcs/api/v1/robot/global-localization",
            {"x": 1, "y": 2, "layer_id": 3, "use_global_localization": False},
        ),
        (
            "/rcs/api/v1/wall-climbing/localization/initial-pose",
            {"x": 1, "y": 2, "theta": 0},
        ),
    ],
)
async def test_both_endpoints_report_missing_subscriber(
    localization_app, path, body
):
    app, publisher = localization_app
    publisher.subscription_count = 0
    async with AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False),
        base_url="http://testserver",
    ) as client:
        response = await client.post(path, json=body)

    assert response.status_code == 503
    assert response.json()["data"]["error"] == "dependency_unavailable"
    assert response.json()["data"]["topic"] == "/initialpose"
    assert publisher.messages == []


@pytest.mark.asyncio
@pytest.mark.parametrize("layer_field", ["layer_id", "layerId"])
@pytest.mark.parametrize("layer_id", [1, 3, -1])
async def test_frontend_layer_does_not_block_initial_pose(
    localization_app, layer_field, layer_id
):
    app, publisher = localization_app
    body = {
        "x": 2.386257768152962,
        "y": 2.4167965705140846,
        "theta": -1.4390319216600422,
        "use_global_localization": False,
        layer_field: layer_id,
    }
    async with AsyncClient(
        transport=ASGITransport(app=app, raise_app_exceptions=False),
        base_url="http://testserver",
    ) as client:
        response = await client.post(
            "/rcs/api/v1/robot/global-localization", json=body
        )

    assert response.status_code == 200
    assert response.json()["data"]["status"] == "published"
    assert len(publisher.messages) == 1
    message = publisher.messages[0]
    assert message.header.frame_id == "map"
    assert message.pose.pose.position.x == body["x"]
    assert message.pose.pose.position.y == body["y"]
    assert message.pose.pose.orientation.z == pytest.approx(
        math.sin(body["theta"] / 2)
    )
    assert message.pose.pose.orientation.w == pytest.approx(
        math.cos(body["theta"] / 2)
    )
