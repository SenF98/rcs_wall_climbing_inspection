# pyright: basic
"""Contract tests for the relocalization route.

`application.py` pulls in the vendor `hit_nav_interfaces` package, which is not
installed on developer machines, so this suite builds the HTTP app directly from
the router and a fake publisher.
"""

from typing import cast

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from rcs_core_service.api.context import AppContext
from rcs_core_service.extensions.http import create_http_app
from rcs_core_service.project import PROJECT_API_VERSION, ProjectMetadata
from rcs_wall_climbing_inspection.localization import LocalizationService
from rcs_wall_climbing_inspection.models import InitialPoseInput
from rcs_wall_climbing_inspection.router import create_wall_climbing_router

pytestmark = [pytest.mark.asyncio, pytest.mark.contract]


class FakeInitialPosePublisher:
    def __init__(self) -> None:
        self.published: list[InitialPoseInput] = []

    def publish(self, pose: InitialPoseInput) -> None:
        self.published.append(pose)


class UnusedCoveragePathService:
    """Only exists so the router factory can be built; these routes stay unused."""

    def generate(self, _request):  # pragma: no cover - not exercised here
        raise AssertionError("coverage path routes are not part of this contract")

    def latest(self):  # pragma: no cover - not exercised here
        raise AssertionError("coverage path routes are not part of this contract")


def _app() -> tuple[FastAPI, FakeInitialPosePublisher]:
    publisher = FakeInitialPosePublisher()
    router = create_wall_climbing_router(
        cast(object, UnusedCoveragePathService()),  # type: ignore[arg-type]
        LocalizationService(publisher),
    )
    app = create_http_app(
        cast(AppContext, object()),
        ["http://localhost:5173"],
        project_metadata=ProjectMetadata(
            name="wall_climbing_inspection",
            version="test",
            api_version=PROJECT_API_VERSION,
        ),
        project_routers=(router,),
    )
    return app, publisher


async def test_publishes_the_picked_pose_and_echoes_it() -> None:
    app, publisher = _app()
    transport = ASGITransport(app=app, raise_app_exceptions=False)

    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.post(
            "/rcs/api/v1/wall-climbing/localization/initial-pose",
            json={"x": 1.25, "y": -2.5, "theta": 0.5},
        )

    assert response.status_code == 200
    payload = response.json()
    assert payload["data"] == {"x": 1.25, "y": -2.5, "theta": 0.5, "frame_id": "map"}
    assert payload["message"] == "initial pose published"
    assert [pose.model_dump() for pose in publisher.published] == [payload["data"]]


async def test_frame_id_can_be_overridden_per_request() -> None:
    app, publisher = _app()
    transport = ASGITransport(app=app, raise_app_exceptions=False)

    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.post(
            "/rcs/api/v1/wall-climbing/localization/initial-pose",
            json={"x": 0.0, "y": 0.0, "theta": 0.0, "frame_id": "wall"},
        )

    assert response.status_code == 200
    assert publisher.published[0].frame_id == "wall"


@pytest.mark.parametrize(
    "body",
    [
        {"y": 0.0, "theta": 0.0},
        {"x": "not-a-number", "y": 0.0, "theta": 0.0},
        {"x": 0.0, "y": 0.0, "theta": [1.0]},
    ],
)
async def test_rejects_unusable_poses(body: dict[str, object]) -> None:
    app, publisher = _app()
    transport = ASGITransport(app=app, raise_app_exceptions=False)

    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.post(
            "/rcs/api/v1/wall-climbing/localization/initial-pose",
            json=body,
        )

    assert response.status_code == 422
    assert publisher.published == []
