from pathlib import Path

import pytest

from rcs_core_service.extensions.database import DatabaseManager
from rcs_core_service.extensions.ros import DependencyError
from rcs_wall_climbing_inspection.models import (
    GeneratedCoveragePath,
    PathPose,
    PlannerConfigInput,
)
from rcs_wall_climbing_inspection.schema import create_wall_climbing_schema
from rcs_wall_climbing_inspection.service import CoveragePathService


class FakeGateway:
    def __init__(self) -> None:
        self.generated = GeneratedCoveragePath(
            frame_id="wall",
            poses=[
                PathPose(
                    x=0.0,
                    y=0.0,
                    z=0.0,
                    qx=0.0,
                    qy=0.0,
                    qz=0.0,
                    qw=1.0,
                )
            ],
        )
        self.requests: list[PlannerConfigInput] = []

    def generate(
        self, config: PlannerConfigInput, **_: object
    ) -> GeneratedCoveragePath:
        self.requests.append(config)
        return self.generated


class FakePublisher:
    def __init__(self) -> None:
        self.published = []

    def publish(self, path) -> None:
        self.published.append(path)


def _config() -> PlannerConfigInput:
    return PlannerConfigInput(
        use_start_pose=False,
        start_x_m=0.0,
        start_y_m=0.0,
        scan_length_m=10.0,
        scan_width_m=5.0,
        sweep_spacing_m=0.4,
    )


def test_generate_calls_gateway_and_persists_result(tmp_path: Path) -> None:
    database = DatabaseManager(tmp_path / "rcs.db")
    database.initialize()
    create_wall_climbing_schema(database)
    gateway = FakeGateway()
    publisher = FakePublisher()
    service = CoveragePathService(database, gateway, publisher)
    try:
        result = service.generate(_config())
        assert gateway.requests == [_config()]
        assert result.frame_id == "wall"
        assert service.latest() == result
        assert publisher.published == [result]
    finally:
        database.close()


def test_empty_generated_path_does_not_replace_previous_path(tmp_path: Path) -> None:
    database = DatabaseManager(tmp_path / "rcs.db")
    database.initialize()
    create_wall_climbing_schema(database)
    gateway = FakeGateway()
    publisher = FakePublisher()
    service = CoveragePathService(database, gateway, publisher)
    try:
        previous = service.generate(_config())
        gateway.generated = GeneratedCoveragePath(frame_id="wall", poses=[])
        with pytest.raises(DependencyError):
            service.generate(_config())
        assert service.latest() == previous
        assert publisher.published == [previous]
    finally:
        database.close()
