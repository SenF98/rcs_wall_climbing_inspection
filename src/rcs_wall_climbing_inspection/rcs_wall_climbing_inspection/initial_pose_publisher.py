"""ROS publisher for operator-driven relocalization.

The console picks a map pose in its 3D scene and hands it to this project layer;
here it becomes the same message RViz's "2D Pose Estimate" tool publishes, so any
node subscribed to the standard `/initialpose` entry point can react without the
operator driving RViz by hand.
"""

# pyright: reportUnknownMemberType=false, reportUnknownArgumentType=false
from __future__ import annotations

import math

from geometry_msgs.msg import PoseWithCovarianceStamped
from rclpy.node import Node
from rclpy.qos import (
    DurabilityPolicy,
    HistoryPolicy,
    QoSProfile,
    ReliabilityPolicy,
)

from rcs_core_service.extensions.localization import DependencyError
from rcs_wall_climbing_inspection.models import InitialPoseInput

INITIAL_POSE_TOPIC = "/initialpose"
# Localization nodes subscribe reliably; keep a small depth because only the last
# operator pick matters and a queued stale pose would fight the newest one.
INITIAL_POSE_QOS = QoSProfile(
    history=HistoryPolicy.KEEP_LAST,
    depth=10,
    reliability=ReliabilityPolicy.RELIABLE,
    durability=DurabilityPolicy.VOLATILE,
)

# Same values RViz fills in for "2D Pose Estimate": 0.25 m variance for x/y and
# (10 deg)^2 expressed in radians for the heading.
POSITION_VARIANCE_M2 = 0.25
YAW_VARIANCE_RAD2 = 0.06853891945200942
COVARIANCE_SIZE = 36


def build_initial_pose(pose: InitialPoseInput, stamp: object) -> PoseWithCovarianceStamped:
    """Turn a map-frame (x, y, theta) into a standard pose-with-covariance message."""
    message = PoseWithCovarianceStamped()
    message.header.stamp = stamp
    message.header.frame_id = pose.frame_id
    message.pose.pose.position.x = pose.x
    message.pose.pose.position.y = pose.y
    message.pose.pose.position.z = 0.0
    # Pure yaw rotation: roll and pitch stay zero, so the quaternion collapses
    # to (0, 0, sin(theta/2), cos(theta/2)).
    half_yaw = pose.theta / 2.0
    message.pose.pose.orientation.z = math.sin(half_yaw)
    message.pose.pose.orientation.w = math.cos(half_yaw)
    covariance = [0.0] * COVARIANCE_SIZE
    covariance[0] = POSITION_VARIANCE_M2
    covariance[7] = POSITION_VARIANCE_M2
    covariance[35] = YAW_VARIANCE_RAD2
    message.pose.covariance = covariance
    return message


class InitialPosePublisher:
    def __init__(self, node: Node) -> None:
        self._node = node
        self._publisher = node.create_publisher(
            PoseWithCovarianceStamped,
            INITIAL_POSE_TOPIC,
            INITIAL_POSE_QOS,
        )

    def publish(self, pose: InitialPoseInput) -> None:
        if self._publisher.get_subscription_count() == 0:
            raise DependencyError(
                "no localization subscriber is available on /initialpose",
                code="dependency_unavailable",
                details={"topic": INITIAL_POSE_TOPIC},
            )
        stamp = self._node.get_clock().now().to_msg()
        self._publisher.publish(build_initial_pose(pose, stamp))

    def close(self) -> None:
        self._node.destroy_publisher(self._publisher)
