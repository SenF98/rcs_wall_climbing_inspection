import math

import pytest
from builtin_interfaces.msg import Time
from geometry_msgs.msg import PoseWithCovarianceStamped
from rclpy.qos import (
    DurabilityPolicy,
    HistoryPolicy,
    QoSProfile,
    ReliabilityPolicy,
)

from rcs_core_service.extensions.localization import DependencyError
from rcs_wall_climbing_inspection.initial_pose_publisher import (
    COVARIANCE_SIZE,
    INITIAL_POSE_QOS,
    INITIAL_POSE_TOPIC,
    POSITION_VARIANCE_M2,
    YAW_VARIANCE_RAD2,
    InitialPosePublisher,
    build_initial_pose,
)
from rcs_wall_climbing_inspection.models import InitialPoseInput


class FakeROSPublisher:
    def __init__(self) -> None:
        self.messages: list[PoseWithCovarianceStamped] = []
        self.subscription_count = 1

    def get_subscription_count(self) -> int:
        return self.subscription_count

    def publish(self, message: PoseWithCovarianceStamped) -> None:
        self.messages.append(message)


class FakeClock:
    def __init__(self) -> None:
        # ROS 2 validates that header.stamp is a real builtin_interfaces/Time.
        self.stamp = Time(sec=1_700_000_001, nanosec=250_000_000)

    def now(self) -> "FakeClock":
        return self

    def to_msg(self) -> Time:
        return self.stamp


class FakeNode:
    def __init__(self) -> None:
        self.publisher = FakeROSPublisher()
        self.clock = FakeClock()
        self.created: tuple[type[PoseWithCovarianceStamped], str, QoSProfile] | None = None
        self.destroyed: object | None = None

    def create_publisher(
        self,
        message_type: type[PoseWithCovarianceStamped],
        topic: str,
        qos: QoSProfile,
    ) -> FakeROSPublisher:
        self.created = (message_type, topic, qos)
        return self.publisher

    def get_clock(self) -> FakeClock:
        return self.clock

    def destroy_publisher(self, publisher: object) -> None:
        self.destroyed = publisher


def test_publisher_targets_the_rviz_standard_topic() -> None:
    node = FakeNode()

    InitialPosePublisher(node)  # type: ignore[arg-type]

    assert node.created is not None
    message_type, topic, qos = node.created
    assert message_type is PoseWithCovarianceStamped
    assert topic == INITIAL_POSE_TOPIC == "/initialpose"
    assert qos.history is HistoryPolicy.KEEP_LAST
    assert qos.depth == 10
    assert qos.reliability is ReliabilityPolicy.RELIABLE
    assert qos.durability is DurabilityPolicy.VOLATILE
    assert qos is INITIAL_POSE_QOS


def test_publish_writes_a_full_pose_with_rviz_covariance() -> None:
    node = FakeNode()
    publisher = InitialPosePublisher(node)  # type: ignore[arg-type]

    publisher.publish(InitialPoseInput(x=1.25, y=-2.5, theta=math.pi / 2))

    assert len(node.publisher.messages) == 1
    message = node.publisher.messages[0]
    assert message.header.stamp is node.clock.stamp
    assert message.header.frame_id == "map"
    assert message.pose.pose.position.x == 1.25
    assert message.pose.pose.position.y == -2.5
    assert message.pose.pose.position.z == 0.0
    assert message.pose.pose.orientation.x == 0.0
    assert message.pose.pose.orientation.y == 0.0
    assert message.pose.pose.orientation.z == pytest.approx(math.sin(math.pi / 4))
    assert message.pose.pose.orientation.w == pytest.approx(math.cos(math.pi / 4))
    assert len(message.pose.covariance) == COVARIANCE_SIZE
    assert message.pose.covariance[0] == POSITION_VARIANCE_M2
    assert message.pose.covariance[7] == POSITION_VARIANCE_M2
    assert message.pose.covariance[35] == YAW_VARIANCE_RAD2
    assert [value for value in message.pose.covariance if value != 0.0] == [
        POSITION_VARIANCE_M2,
        POSITION_VARIANCE_M2,
        YAW_VARIANCE_RAD2,
    ]


def test_zero_heading_maps_to_the_identity_quaternion() -> None:
    message = build_initial_pose(
        InitialPoseInput(x=10.0, y=20.0, theta=0.0),
        stamp=Time(),
    )

    assert message.pose.pose.orientation.z == 0.0
    assert message.pose.pose.orientation.w == 1.0


def test_frame_id_override_reaches_the_header() -> None:
    message = build_initial_pose(
        InitialPoseInput(x=0.0, y=0.0, theta=0.0, frame_id="wall"),
        stamp=Time(),
    )

    assert message.header.frame_id == "wall"


def test_close_destroys_the_publisher() -> None:
    node = FakeNode()
    publisher = InitialPosePublisher(node)  # type: ignore[arg-type]

    publisher.close()

    assert node.destroyed is node.publisher


def test_missing_subscriber_does_not_publish() -> None:
    node = FakeNode()
    node.publisher.subscription_count = 0
    publisher = InitialPosePublisher(node)  # type: ignore[arg-type]

    with pytest.raises(DependencyError) as caught:
        publisher.publish(InitialPoseInput(x=1.0, y=2.0, theta=0.0))

    assert caught.value.code == "dependency_unavailable"
    assert caught.value.details == {"topic": "/initialpose"}
    assert node.publisher.messages == []
