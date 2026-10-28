"""Initial-pose topic backend for the common localization API."""

from __future__ import annotations

from typing import Protocol

from rcs_core_service.extensions.localization import (
    InvalidInputError,
    LocalizationRequest,
    LocalizationResult,
)
from rcs_wall_climbing_inspection.models import InitialPoseInput


class InitialPosePublisherPort(Protocol):
    def publish(self, pose: InitialPoseInput) -> None: ...


class LocalizationService:
    """Thin operation object so the HTTP layer never touches ROS directly."""

    def __init__(self, publisher: InitialPosePublisherPort) -> None:
        self._publisher = publisher

    def localize(self, request: LocalizationRequest) -> LocalizationResult:
        """Submit the pose using the topic's supported localization mode."""
        if request.use_global_localization is True:
            raise InvalidInputError(
                "wall localization supports local initial poses only; "
                "select local relocalization",
                details={"field": "use_global_localization", "supported": False},
            )
        # The shared HTTP contract includes layer_id; /initialpose has no
        # corresponding field or map-switch operation.
        self.relocalize(
            InitialPoseInput(x=request.x, y=request.y, theta=request.theta)
        )
        return LocalizationResult(
            success=True,
            status="published",
            transport="topic",
            target="/initialpose",
            message="initial pose published; localization completion is not confirmed",
        )

    def relocalize(self, pose: InitialPoseInput) -> InitialPoseInput:
        """Publish the pose and echo it back as the accepted relocation request."""
        self._publisher.publish(pose)
        return pose
