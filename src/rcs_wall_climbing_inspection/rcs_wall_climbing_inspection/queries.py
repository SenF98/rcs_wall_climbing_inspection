"""Read and atomically replace the singleton latest-path record."""

from __future__ import annotations

import json
from datetime import datetime, timezone

from rcs_core_service.extensions.database import DatabaseManager
from rcs_wall_climbing_inspection.models import (
    GeneratedCoveragePath,
    LatestCoveragePath,
    PathPose,
    PlannerConfigInput,
)
from rcs_wall_climbing_inspection.orm import LatestPathRow

LATEST_PATH_ID = 1


def get_latest_path(database: DatabaseManager) -> LatestCoveragePath | None:
    with database.orm_session() as session:
        row = session.get(LatestPathRow, LATEST_PATH_ID)
        if row is None:
            return None
        return _to_model(row)


def replace_latest_path(
    database: DatabaseManager,
    config: PlannerConfigInput,
    generated: GeneratedCoveragePath,
) -> LatestCoveragePath:
    if not generated.poses:
        raise ValueError("generated coverage path must contain at least one pose")

    current = datetime.now(timezone.utc).isoformat()
    values = {
        **config.model_dump(),
        "frame_id": generated.frame_id,
        "pose_count": len(generated.poses),
        "poses_json": json.dumps(
            [pose.model_dump() for pose in generated.poses],
            ensure_ascii=False,
            separators=(",", ":"),
        ),
        "generated_at": current,
    }
    with database.orm_session() as session:
        row = session.get(LatestPathRow, LATEST_PATH_ID)
        if row is None:
            row = LatestPathRow(id=LATEST_PATH_ID, **values)
            session.add(row)
        else:
            for field, value in values.items():
                setattr(row, field, value)
        session.flush()
        return _to_model(row)


def _to_model(row: LatestPathRow) -> LatestCoveragePath:
    poses = [PathPose.model_validate(item) for item in json.loads(row.poses_json)]
    config = PlannerConfigInput(
        use_start_pose=row.use_start_pose,
        start_x_m=row.start_x_m,
        start_y_m=row.start_y_m,
        scan_length_m=row.scan_length_m,
        scan_width_m=row.scan_width_m,
        sweep_spacing_m=row.sweep_spacing_m,
    )
    return LatestCoveragePath(
        config=config,
        frame_id=row.frame_id,
        pose_count=row.pose_count,
        poses=poses,
        generated_at=row.generated_at,
    )
