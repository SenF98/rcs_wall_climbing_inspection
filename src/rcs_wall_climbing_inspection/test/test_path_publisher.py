from geometry_msgs.msg import PoseStamped
from nav_msgs.msg import Path
from rclpy.qos import (
    DurabilityPolicy,
    HistoryPolicy,
    QoSProfile,
    ReliabilityPolicy,
)

from rcs_wall_climbing_inspection.models import (
    LatestCoveragePath,
    PathPose,
    PlannerConfigInput,
)
from rcs_wall_climbing_inspection.path_publisher import (
    LATEST_PATH_QOS,
    LATEST_PATH_TOPIC,
    LatestPathPublisher,
)


class FakeROSPublisher:
    def __init__(self) -> None:
        self.messages: list[Path] = []

    def publish(self, message: Path) -> None:
        self.messages.append(message)


class FakeNode:
    def __init__(self) -> None:
        self.publisher = FakeROSPublisher()
        self.created: tuple[type[Path], str, QoSProfile] | None = None
        self.destroyed: object | None = None

    def create_publisher(
        self, message_type: type[Path], topic: str, qos: QoSProfile
    ) -> FakeROSPublisher:
        self.created = (message_type, topic, qos)
        return self.publisher

    def destroy_publisher(self, publisher: object) -> None:
        self.destroyed = publisher


def _latest_path() -> LatestCoveragePath:
    return LatestCoveragePath(
        config=PlannerConfigInput(
            scan_length_m=10.0,
            scan_width_m=5.0,
            sweep_spacing_m=0.4,
        ),
        frame_id="wall",
        pose_count=1,
        poses=[
            PathPose(
                x=1.0,
                y=2.0,
                z=3.0,
                qx=0.1,
                qy=0.2,
                qz=0.3,
                qw=0.9,
            )
        ],
        generated_at="2026-08-10T12:34:56.123456+00:00",
    )


def test_publisher_uses_latched_latest_path_qos() -> None:
    node = FakeNode()

    LatestPathPublisher(node)  # type: ignore[arg-type]

    assert node.created is not None
    message_type, topic, qos = node.created
    assert message_type is Path
    assert topic == LATEST_PATH_TOPIC
    assert qos is LATEST_PATH_QOS
    assert qos.history == HistoryPolicy.KEEP_LAST
    assert qos.depth == 1
    assert qos.reliability == ReliabilityPolicy.RELIABLE
    assert qos.durability == DurabilityPolicy.TRANSIENT_LOCAL


def test_publish_converts_latest_path_to_standard_ros_message() -> None:
    node = FakeNode()
    publisher = LatestPathPublisher(node)  # type: ignore[arg-type]

    publisher.publish(_latest_path())

    assert len(node.publisher.messages) == 1
    message = node.publisher.messages[0]
    assert message.header.frame_id == "wall"
    assert message.header.stamp.sec == 1786365296
    assert message.header.stamp.nanosec == 123456000
    assert len(message.poses) == 1
    pose: PoseStamped = next(iter(message.poses))
    assert pose.header.frame_id == "wall"
    assert pose.header.stamp == message.header.stamp
    assert pose.pose.position.x == 1.0
    assert pose.pose.position.y == 2.0
    assert pose.pose.position.z == 3.0
    assert pose.pose.orientation.x == 0.1
    assert pose.pose.orientation.y == 0.2
    assert pose.pose.orientation.z == 0.3
    assert pose.pose.orientation.w == 0.9


def test_close_destroys_ros_publisher() -> None:
    node = FakeNode()
    publisher = LatestPathPublisher(node)  # type: ignore[arg-type]

    publisher.close()

    assert node.destroyed is node.publisher
