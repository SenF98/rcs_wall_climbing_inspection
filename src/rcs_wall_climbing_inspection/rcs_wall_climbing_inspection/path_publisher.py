"""ROS publisher for the latest persisted coverage path."""
# pyright: reportUnknownMemberType=false, reportUnknownArgumentType=false
from __future__ import annotations

from datetime import datetime

from geometry_msgs.msg import PoseStamped
from nav_msgs.msg import Path
from rclpy.node import Node
from rclpy.qos import (
    DurabilityPolicy,
    HistoryPolicy,
    QoSProfile,
    ReliabilityPolicy,
)

from rcs_wall_climbing_inspection.models import LatestCoveragePath

LATEST_PATH_TOPIC = "/wall_climbing/coverage_path/latest"
LATEST_PATH_QOS = QoSProfile(
    history=HistoryPolicy.KEEP_LAST,
    depth=1,
    reliability=ReliabilityPolicy.RELIABLE,
    durability=DurabilityPolicy.TRANSIENT_LOCAL,
)


class LatestPathPublisher:
    def __init__(self, node: Node) -> None:
        self._node = node
        self._publisher = node.create_publisher(
            Path,
            LATEST_PATH_TOPIC,
            LATEST_PATH_QOS,
        )

    def publish(self, path: LatestCoveragePath) -> None:
        message = Path()
        message.header.frame_id = path.frame_id
        generated_at = datetime.fromisoformat(path.generated_at)
        timestamp = generated_at.timestamp()
        seconds = int(timestamp)
        nanoseconds = generated_at.microsecond * 1_000
        message.header.stamp.sec = seconds
        message.header.stamp.nanosec = nanoseconds

        poses: list[PoseStamped] = []
        for source in path.poses:
            pose = PoseStamped()
            pose.header.frame_id = path.frame_id
            pose.header.stamp.sec = seconds
            pose.header.stamp.nanosec = nanoseconds
            pose.pose.position.x = source.x
            pose.pose.position.y = source.y
            pose.pose.position.z = source.z
            pose.pose.orientation.x = source.qx
            pose.pose.orientation.y = source.qy
            pose.pose.orientation.z = source.qz
            pose.pose.orientation.w = source.qw
            poses.append(pose)
        message.poses = poses

        self._publisher.publish(message)

    def close(self) -> None:
        self._node.destroy_publisher(self._publisher)
