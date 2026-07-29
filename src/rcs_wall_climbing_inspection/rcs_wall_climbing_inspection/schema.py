"""Create the project-owned latest-path table."""

from typing import cast

from sqlalchemy import Table

from rcs_core_service.extensions.database import DatabaseManager
from rcs_wall_climbing_inspection.orm import LatestPathRow, WallClimbingBase

WALL_CLIMBING_TABLES: tuple[Table, ...] = (
    cast(Table, LatestPathRow.__table__),
)


def create_wall_climbing_schema(database: DatabaseManager) -> None:
    database.create_tables(WallClimbingBase.metadata, WALL_CLIMBING_TABLES)
