"""Transport-neutral models for coverage-path generation and storage."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class PlannerConfigInput(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)

    use_start_pose: bool = True
    start_x_m: float = 0.0
    start_y_m: float = 0.0
    scan_length_m: float = Field(..., gt=0)
    scan_width_m: float = Field(..., gt=0)
    sweep_spacing_m: float = Field(..., gt=0)


class PathPose(BaseModel):
    model_config = ConfigDict(allow_inf_nan=False)

    x: float
    y: float
    z: float
    qx: float
    qy: float
    qz: float
    qw: float


class GeneratedCoveragePath(BaseModel):
    frame_id: str
    poses: list[PathPose]


class LatestCoveragePath(BaseModel):
    config: PlannerConfigInput
    frame_id: str
    pose_count: int
    poses: list[PathPose]
    generated_at: str


class InitialPoseInput(BaseModel):
    """Map-frame pose handed to the localization stack for relocalization."""

    model_config = ConfigDict(allow_inf_nan=False)

    x: float
    y: float
    theta: float
    frame_id: str = "map"
