"""HTTP routes for generating and reading the latest coverage path."""

# pyright: reportUnusedFunction=false

from fastapi import APIRouter

from rcs_core_service.extensions.http import ResponseModel, success
from rcs_wall_climbing_inspection.localization import LocalizationService
from rcs_wall_climbing_inspection.models import (
    InitialPoseInput,
    LatestCoveragePath,
    PlannerConfigInput,
)
from rcs_wall_climbing_inspection.service import CoveragePathService


def create_wall_climbing_router(
    service: CoveragePathService,
    localization: LocalizationService,
) -> APIRouter:
    router = APIRouter(prefix="/wall-climbing", tags=["wall-climbing"])

    @router.post(
        "/coverage-path/generate",
        response_model=ResponseModel[LatestCoveragePath],
    )
    def generate_coverage_path(
        request: PlannerConfigInput,
    ) -> ResponseModel[LatestCoveragePath]:
        return success(service.generate(request), message="coverage path generated")

    @router.get(
        "/coverage-path/latest",
        response_model=ResponseModel[LatestCoveragePath],
    )
    def latest_coverage_path() -> ResponseModel[LatestCoveragePath]:
        latest = service.latest()
        if latest is None:
            return success(None, message="coverage path has not been generated")
        return success(latest)

    @router.post(
        "/localization/initial-pose",
        response_model=ResponseModel[InitialPoseInput],
    )
    def publish_initial_pose(request: InitialPoseInput) -> ResponseModel[InitialPoseInput]:
        return success(
            localization.relocalize(request),
            message="initial pose published",
        )

    return router
