"""Project-owned SQLAlchemy schema for the latest coverage path."""

from sqlalchemy import Boolean, CheckConstraint, Float, Integer, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class WallClimbingBase(DeclarativeBase):
    pass


class LatestPathRow(WallClimbingBase):
    __tablename__ = "wall_climbing_latest_path"
    __table_args__ = (
        CheckConstraint("id = 1", name="ck_wall_climbing_latest_path_singleton"),
        CheckConstraint("scan_length_m > 0"),
        CheckConstraint("scan_width_m > 0"),
        CheckConstraint("sweep_spacing_m > 0"),
        CheckConstraint("pose_count > 0"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    use_start_pose: Mapped[bool] = mapped_column(Boolean, nullable=False)
    start_x_m: Mapped[float] = mapped_column(Float, nullable=False)
    start_y_m: Mapped[float] = mapped_column(Float, nullable=False)
    scan_length_m: Mapped[float] = mapped_column(Float, nullable=False)
    scan_width_m: Mapped[float] = mapped_column(Float, nullable=False)
    sweep_spacing_m: Mapped[float] = mapped_column(Float, nullable=False)
    frame_id: Mapped[str] = mapped_column(Text, nullable=False)
    pose_count: Mapped[int] = mapped_column(Integer, nullable=False)
    poses_json: Mapped[str] = mapped_column(Text, nullable=False)
    generated_at: Mapped[str] = mapped_column(Text, nullable=False)
