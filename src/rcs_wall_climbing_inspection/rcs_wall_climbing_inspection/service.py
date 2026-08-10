"""Coverage-path business operation spanning ROS and database state."""

from __future__ import annotations

import threading
from typing import Protocol

from rcs_core_service.extensions.database import DatabaseManager
from rcs_core_service.extensions.ros import ROSServiceResult, ensure_service_success
from rcs_wall_climbing_inspection.models import (
    GeneratedCoveragePath,
    LatestCoveragePath,
    PlannerConfigInput,
)
from rcs_wall_climbing_inspection.queries import get_latest_path, replace_latest_path


class CoveragePathGateway(Protocol):
    def generate(
        self,
        config: PlannerConfigInput,
        *,
        wait_timeout_seconds: float = 0.2,
        result_timeout_seconds: float = 10.0,
    ) -> GeneratedCoveragePath: ...


class CoveragePathPublisher(Protocol):
    def publish(self, path: LatestCoveragePath) -> None: ...


class CoveragePathService:
    def __init__(
        self,
        database: DatabaseManager,
        gateway: CoveragePathGateway,
        publisher: CoveragePathPublisher,
    ) -> None:
        self._database = database
        self._gateway = gateway
        self._publisher = publisher
        self._generation_lock = threading.Lock()

    def generate(self, config: PlannerConfigInput) -> LatestCoveragePath:
        with self._generation_lock:
            generated = self._gateway.generate(
                config,
                wait_timeout_seconds=0.2,
                result_timeout_seconds=10.0,
            )
            if not generated.poses:
                ensure_service_success(
                    ROSServiceResult(
                        success=False,
                        service="/generateCoveragePath_srv",
                        error="dependency_failed",
                        message="coverage planner returned an empty path",
                    )
                )
            latest = replace_latest_path(self._database, config, generated)
            self._publisher.publish(latest)
            return latest

    def latest(self) -> LatestCoveragePath | None:
        return get_latest_path(self._database)
