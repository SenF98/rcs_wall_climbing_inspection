"""Single-map topic backend for the common localization API."""

from __future__ import annotations

import os
from typing import Protocol

from rcs_core_service.extensions.localization import (
    InvalidInputError,
    LocalizationRequest,
    LocalizationResult,
)
from rcs_wall_climbing_inspection.models import InitialPoseInput

LOCALIZATION_LAYER_ID_ENV = "WALL_LOCALIZATION_LAYER_ID"


def load_localization_layer_id() -> int:
    """The initialpose protocol uses one deployed map, not a layer selector."""
    raw = os.environ.get(LOCALIZATION_LAYER_ID_ENV, "0")
    try:
        layer_id = int(raw)
    except ValueError as error:
        raise ValueError(f"{LOCALIZATION_LAYER_ID_ENV} must be an int32") from error
    if not -2147483648 <= layer_id <= 2147483647:
        raise ValueError(f"{LOCALIZATION_LAYER_ID_ENV} must be an int32")
    return layer_id


class InitialPosePublisherPort(Protocol):
    def publish(self, pose: InitialPoseInput) -> None: ...


class LocalizationService:
    """Thin operation object so the HTTP layer never touches ROS directly."""

    def __init__(
        self, publisher: InitialPosePublisherPort, *, layer_id: int = 0
    ) -> None:
        self._publisher = publisher
        self._layer_id = layer_id

    def localize(self, request: LocalizationRequest) -> LocalizationResult:
        """Validate options before submitting to the deployed single-map stack."""
        if request.use_global_localization is True:
            raise InvalidInputError(
                "wall localization supports local initial poses only; "
                "select local relocalization",
                details={"field": "use_global_localization", "supported": False},
            )
        if request.layer_id != self._layer_id:
            raise InvalidInputError(
                "the selected layer does not match the deployed wall localization map",
                details={
                    "field": "layer_id",
                    "requested_layer_id": request.layer_id,
                    "supported_layer_id": self._layer_id,
                    "configuration": LOCALIZATION_LAYER_ID_ENV,
                },
            )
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
