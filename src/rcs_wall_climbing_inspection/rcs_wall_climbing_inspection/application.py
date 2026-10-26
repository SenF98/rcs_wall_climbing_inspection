"""Explicit wall-climbing project composition."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from typing import cast

from fastapi import APIRouter
from rclpy.node import Node

from rcs_core_service.project import (
    PROJECT_API_VERSION,
    EnumDefinition,
    ProjectMetadata,
    ProjectRuntime,
)
from rcs_wall_climbing_inspection.initial_pose_publisher import InitialPosePublisher
from rcs_wall_climbing_inspection.localization import LocalizationService
from rcs_wall_climbing_inspection.path_publisher import LatestPathPublisher
from rcs_wall_climbing_inspection.planner_gateway import PlannerGateway
from rcs_wall_climbing_inspection.router import create_wall_climbing_router
from rcs_wall_climbing_inspection.schema import create_wall_climbing_schema
from rcs_wall_climbing_inspection.service import CoveragePathService
from rcs_wall_climbing_inspection.version import __version__

logger = logging.getLogger(__name__)


class WallClimbingApplication:
    metadata = ProjectMetadata(
        name="wall_climbing_inspection",
        version=__version__,
        api_version=PROJECT_API_VERSION,
    )

    def __init__(self) -> None:
        self._gateway: PlannerGateway | None = None
        self._publisher: LatestPathPublisher | None = None
        self._initial_pose_publisher: InitialPosePublisher | None = None
        self._localization: LocalizationService | None = None
        self._service: CoveragePathService | None = None

    def enum_definitions(self) -> tuple[EnumDefinition, ...]:
        return ()

    def start(self, runtime: ProjectRuntime) -> None:
        create_wall_climbing_schema(runtime.database)
        node = cast(Node, runtime.node)
        self._gateway = PlannerGateway(node)
        self._publisher = LatestPathPublisher(node)
        self._initial_pose_publisher = InitialPosePublisher(node)
        self._localization = LocalizationService(self._initial_pose_publisher)
        self._service = CoveragePathService(
            runtime.database,
            self._gateway,
            self._publisher,
        )
        latest = self._service.latest()
        if latest is not None:
            self._publisher.publish(latest)
        logger.info(
            "event=project_started project=wall_climbing_inspection version=%s",
            __version__,
        )

    def http_routers(self, runtime: ProjectRuntime) -> Sequence[APIRouter]:
        del runtime
        if self._service is None or self._localization is None:
            raise RuntimeError("wall-climbing application has not started")
        return (create_wall_climbing_router(self._service, self._localization),)

    def stop(self, runtime: ProjectRuntime) -> None:
        del runtime
        if self._gateway is not None:
            self._gateway.close()
            self._gateway = None
        if self._publisher is not None:
            self._publisher.close()
            self._publisher = None
        if self._initial_pose_publisher is not None:
            self._initial_pose_publisher.close()
            self._initial_pose_publisher = None
        self._localization = None
        self._service = None
        logger.info("event=project_stopped project=wall_climbing_inspection")
