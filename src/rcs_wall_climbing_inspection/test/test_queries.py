from pathlib import Path

from rcs_core_service.extensions.database import DatabaseManager
from rcs_wall_climbing_inspection.models import (
    GeneratedCoveragePath,
    PathPose,
    PlannerConfigInput,
)
from rcs_wall_climbing_inspection.orm import LatestPathRow
from rcs_wall_climbing_inspection.queries import get_latest_path, replace_latest_path
from rcs_wall_climbing_inspection.schema import create_wall_climbing_schema


def _database(path: Path) -> DatabaseManager:
    database = DatabaseManager(path)
    database.initialize()
    create_wall_climbing_schema(database)
    return database


def _config(length: float = 10.0) -> PlannerConfigInput:
    return PlannerConfigInput(
        use_start_pose=True,
        start_x_m=1.0,
        start_y_m=2.0,
        scan_length_m=length,
        scan_width_m=5.0,
        sweep_spacing_m=0.4,
    )


def _generated(x: float) -> GeneratedCoveragePath:
    return GeneratedCoveragePath(
        frame_id="map",
        poses=[PathPose(x=x, y=2.0, z=0.0, qx=0.0, qy=0.0, qz=0.0, qw=1.0)],
    )


def test_latest_path_is_empty_before_first_generation(tmp_path: Path) -> None:
    database = _database(tmp_path / "rcs.db")
    try:
        assert get_latest_path(database) is None
    finally:
        database.close()


def test_replace_keeps_exactly_one_latest_row(tmp_path: Path) -> None:
    database = _database(tmp_path / "rcs.db")
    try:
        first = replace_latest_path(database, _config(), _generated(1.0))
        second = replace_latest_path(database, _config(12.0), _generated(3.0))

        with database.orm_session() as session:
            rows = session.query(LatestPathRow).all()

        assert first.poses[0].x == 1.0
        assert second.config.scan_length_m == 12.0
        assert second.poses[0].x == 3.0
        assert second.pose_count == 1
        assert len(rows) == 1
        assert rows[0].id == 1
    finally:
        database.close()
