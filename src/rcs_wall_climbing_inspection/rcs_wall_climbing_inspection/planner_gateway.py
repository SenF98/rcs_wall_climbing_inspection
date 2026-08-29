"""ROS service adapter for the external coverage planner."""

from __future__ import annotations

import threading
from typing import Any, NoReturn

from hit_nav_interfaces.msg import PlannerConfig
from hit_nav_interfaces.srv import ApplyPlannerConfig, GenerateCoveragePath
from rclpy.node import Node

from rcs_core_service.extensions.ros import (
    ROSServiceResult,
    ensure_service_success,
)
from rcs_wall_climbing_inspection.models import (
    GeneratedCoveragePath,
    PathPose,
    PlannerConfigInput,
)

APPLY_CONFIG_SERVICE = "/applyPlannerConfig_srv"
GENERATE_PATH_SERVICE = "/generateCoveragePath_srv"


class PlannerGateway:
    def __init__(self, node: Node) -> None:
        self._node = node
        self._apply_client = node.create_client(
            ApplyPlannerConfig, APPLY_CONFIG_SERVICE
        )
        self._generate_client = node.create_client(
            GenerateCoveragePath, GENERATE_PATH_SERVICE
        )

    def generate(
        self,
        config: PlannerConfigInput,
        *,
        wait_timeout_seconds: float = 0.2,
        result_timeout_seconds: float = 10.0,
    ) -> GeneratedCoveragePath:
        apply_request = ApplyPlannerConfig.Request()
        apply_request.config = _to_ros_config(config)
        apply_response = self._call(
            self._apply_client,
            apply_request,
            wait_timeout_seconds=wait_timeout_seconds,
            result_timeout_seconds=result_timeout_seconds,
        )
        if not bool(apply_response.success):
            _raise_service_error(
                service=APPLY_CONFIG_SERVICE,
                code="invalid_input",
                message=str(
                    apply_response.message
                    or "coverage planner rejected configuration"
                ),
            )

        generate_response = self._call(
            self._generate_client,
            GenerateCoveragePath.Request(),
            wait_timeout_seconds=wait_timeout_seconds,
            result_timeout_seconds=result_timeout_seconds,
        )
        if not bool(generate_response.success):
            _raise_service_error(
                service=GENERATE_PATH_SERVICE,
                code="dependency_failed",
                message=str(
                    generate_response.message or "coverage path generation failed"
                ),
            )

        path = generate_response.path
        return GeneratedCoveragePath(
            frame_id=str(path.header.frame_id),
            poses=[
                PathPose(
                    x=pose.pose.position.x,
                    y=pose.pose.position.y,
                    z=pose.pose.position.z,
                    qx=pose.pose.orientation.x,
                    qy=pose.pose.orientation.y,
                    qz=pose.pose.orientation.z,
                    qw=pose.pose.orientation.w,
                )
                for pose in path.poses
            ],
        )

    def _call(
        self,
        client: Any,
        request: Any,
        *,
        wait_timeout_seconds: float,
        result_timeout_seconds: float,
    ) -> Any:
        service = str(client.srv_name)
        if not client.wait_for_service(timeout_sec=wait_timeout_seconds):
            _raise_service_error(
                service=service,
                code="dependency_unavailable",
                message=f"dependency unavailable: {service}",
            )
        try:
            future = client.call_async(request)
        except Exception as error:  # noqa: BLE001 - ROS client transport boundary
            _raise_service_error(
                service=service,
                code="dependency_failed",
                message=f"dependency failed: {service}",
                cause=error,
            )

        completed = threading.Event()
        future.add_done_callback(lambda _future: completed.set())
        if not future.done() and not completed.wait(result_timeout_seconds):
            future.cancel()
            _raise_service_error(
                service=service,
                code="dependency_timeout",
                message=f"dependency timeout: {service}",
            )
        try:
            return future.result()
        except Exception as error:  # noqa: BLE001 - ROS future transport boundary
            _raise_service_error(
                service=service,
                code="dependency_failed",
                message=f"dependency failed: {service}",
                cause=error,
            )

    def close(self) -> None:
        self._node.destroy_client(self._apply_client)
        self._node.destroy_client(self._generate_client)


def _to_ros_config(config: PlannerConfigInput) -> PlannerConfig:
    message = PlannerConfig()
    message.use_start_pose = config.use_start_pose
    message.start_x_m = config.start_x_m
    message.start_y_m = config.start_y_m
    message.scan_length_m = config.scan_length_m
    message.scan_width_m = config.scan_width_m
    message.sweep_spacing_m = config.sweep_spacing_m
    return message


def _raise_service_error(
    *,
    service: str,
    code: str,
    message: str,
    cause: Exception | None = None,
) -> NoReturn:
    result = ROSServiceResult(
        success=False,
        service=service,
        error=code,
        message=message,
    )
    try:
        ensure_service_success(result)
    except Exception as error:
        if cause is not None:
            raise error from cause
        raise
    raise RuntimeError("service error normalization unexpectedly succeeded")
