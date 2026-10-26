"""Relocalization operation: hand one operator pose to the ROS side."""

from __future__ import annotations

from typing import Protocol

from rcs_wall_climbing_inspection.models import InitialPoseInput


class InitialPosePublisherPort(Protocol):
    def publish(self, pose: InitialPoseInput) -> None: ...


class LocalizationService:
    """Thin operation object so the HTTP layer never touches ROS directly."""

    def __init__(self, publisher: InitialPosePublisherPort) -> None:
        self._publisher = publisher

    def relocalize(self, pose: InitialPoseInput) -> InitialPoseInput:
        """Publish the pose and echo it back as the accepted relocation request."""
        self._publisher.publish(pose)
        return pose
