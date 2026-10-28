# pyright: basic
from pathlib import Path
from typing import cast

import pytest
from httpx import ASGITransport, AsyncClient

from rcs_core_service.api.context import AppContext
from rcs_core_service.config.service import load_service_config
from rcs_core_service.extensions.database import DatabaseManager, create_core_schema
from rcs_core_service.extensions.http import create_http_app
from rcs_wall_climbing_inspection.application import WallClimbingApplication
from rcs_wall_climbing_inspection.localization import LocalizationService
from rcs_wall_climbing_inspection.models import (
    GeneratedCoveragePath,
    InitialPoseInput,
    PathPose,
)
from rcs_wall_climbing_inspection.router import create_wall_climbing_router
from rcs_wall_climbing_inspection.schema import create_wall_climbing_schema
from rcs_wall_climbing_inspection.service import CoveragePathService

pytestmark = [pytest.mark.asyncio, pytest.mark.contract]


class FakeGateway:
    def generate(self, _config, **_kwargs) -> GeneratedCoveragePath:
        return GeneratedCoveragePath(
            frame_id="map",
            poses=[
                PathPose(
                    x=1.0,
                    y=2.0,
                    z=0.0,
                    qx=0.0,
                    qy=0.0,
                    qz=0.0,
                    qw=1.0,
                )
            ],
        )


class FakePublisher:
    def publish(self, _path) -> None:
        pass


class FakeInitialPosePublisher:
    def publish(self, pose: InitialPoseInput) -> None:
        del pose


def _app(tmp_path: Path):
    config_path = tmp_path / "core.yaml"
    config_path.write_text(
        "\n".join(
            [
                "database:",
                f"  path: {tmp_path / 'rcs.db'}",
                "maps:",
                f"  directory: {tmp_path / 'maps'}",
            ]
        ),
        encoding="utf-8",
    )
    config = load_service_config(config_path)
    database = DatabaseManager(config.database.path)
    database.initialize()
    create_core_schema(database)
    create_wall_climbing_schema(database)
    service = CoveragePathService(
        database,
        FakeGateway(),  # type: ignore[arg-type]
        FakePublisher(),  # type: ignore[arg-type]
    )
    app = create_http_app(
        cast(AppContext, object()),
        config.http.cors_origins,
        project_metadata=WallClimbingApplication.metadata,
        project_routers=(
            create_wall_climbing_router(service, LocalizationService(FakeInitialPosePublisher())),
        ),
    )
    return app, database


async def test_generate_and_read_latest_path(tmp_path: Path) -> None:
    app, database = _app(tmp_path)
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    try:
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            empty = await client.get(
                "/rcs/api/v1/wall-climbing/coverage-path/latest"
            )
            generated = await client.post(
                "/rcs/api/v1/wall-climbing/coverage-path/generate",
                json={
                    "use_start_pose": True,
                    "start_x_m": 0.0,
                    "start_y_m": 0.0,
                    "scan_length_m": 10.0,
                    "scan_width_m": 5.0,
                    "sweep_spacing_m": 0.4,
                },
            )
            latest = await client.get(
                "/rcs/api/v1/wall-climbing/coverage-path/latest"
            )

        assert empty.status_code == 200
        assert empty.json()["data"] is None
        assert generated.status_code == 200
        assert generated.json()["data"]["pose_count"] == 1
        assert generated.json()["data"]["poses"][0]["x"] == 1.0
        assert latest.json()["data"] == generated.json()["data"]
    finally:
        database.close()


async def test_generate_validates_positive_dimensions(tmp_path: Path) -> None:
    app, database = _app(tmp_path)
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    try:
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            response = await client.post(
                "/rcs/api/v1/wall-climbing/coverage-path/generate",
                json={
                    "scan_length_m": 0.0,
                    "scan_width_m": 5.0,
                    "sweep_spacing_m": 0.4,
                },
            )
        assert response.status_code == 422
    finally:
        database.close()
