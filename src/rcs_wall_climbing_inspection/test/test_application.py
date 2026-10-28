from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, ClassVar, cast

import pytest
from rclpy.qos import (
    DurabilityPolicy,
    HistoryPolicy,
    QoSProfile,
    ReliabilityPolicy,
)
from std_msgs.msg import String

import rcs_wall_climbing_inspection.application as application_module
from rcs_core_service.project import (
    PROJECT_API_VERSION,
    ProjectComposition,
    ProjectCompositionError,
    ProjectRuntime,
)
from rcs_wall_climbing_inspection.application import WallClimbingApplication
from rcs_wall_climbing_inspection.operation_catalog import (
    OPCODE_SCHEMA_TOPIC,
    OPERATION_CATALOG_PATH_ENV,
    OperationCatalogError,
)


class FakeROSPublisher:
    def __init__(self) -> None:
        self.messages: list[String] = []

    def publish(self, message: String) -> None:
        self.messages.append(message)


class FakeNode:
    def __init__(self) -> None:
        self.publisher = FakeROSPublisher()
        self.created: list[tuple[type[String], str, QoSProfile]] = []
        self.destroyed: list[object] = []

    def create_publisher(
        self,
        message_type: type[String],
        topic: str,
        qos: QoSProfile,
    ) -> FakeROSPublisher:
        self.created.append((message_type, topic, qos))
        return self.publisher

    def destroy_publisher(self, publisher: object) -> None:
        self.destroyed.append(publisher)


class FakeGateway:
    instances: ClassVar[list[FakeGateway]] = []

    def __init__(self, node: object) -> None:
        del node
        self.closed = False
        self.__class__.instances.append(self)

    def close(self) -> None:
        self.closed = True


class FakeLatestPathPublisher:
    instances: ClassVar[list[FakeLatestPathPublisher]] = []

    def __init__(self, node: object) -> None:
        del node
        self.closed = False
        self.published: list[object] = []
        self.__class__.instances.append(self)

    def publish(self, path: object) -> None:
        self.published.append(path)

    def close(self) -> None:
        self.closed = True


class FakeInitialPosePublisher:
    def __init__(self, node: object) -> None:
        del node
        self.closed = False

    def close(self) -> None:
        self.closed = True


class FakeLocalizationService:
    def __init__(self, publisher: object) -> None:
        self.publisher = publisher


class FakeCoveragePathService:
    def __init__(self, database: object, gateway: object, publisher: object) -> None:
        del database, gateway, publisher

    def latest(self) -> None:
        return None


def _operation() -> dict[str, object]:
    return {
        "id": 1,
        "operation_code": 80,
        "operation_name": "Wall inspection",
        "operation_enum": "WALL_INSPECTION",
        "description": "Inspect the wall",
        "params_schema": {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    }


def _write_catalog(tmp_path: Path) -> Path:
    path = tmp_path / "operations.json"
    path.write_text(
        json.dumps(
            {
                "$schema": "https://json-schema.org/draft/2020-12/schema",
                "operations": [_operation()],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return path


def _runtime() -> tuple[ProjectRuntime, FakeNode]:
    node = FakeNode()
    runtime = ProjectRuntime(
        node=cast(Any, node),
        database=cast(Any, object()),
    )
    return runtime, node


def _install_start_fakes(monkeypatch: pytest.MonkeyPatch) -> None:
    FakeGateway.instances.clear()
    FakeLatestPathPublisher.instances.clear()
    monkeypatch.setattr(
        application_module,
        "create_wall_climbing_schema",
        lambda database: None,
    )
    monkeypatch.setattr(application_module, "PlannerGateway", FakeGateway)
    monkeypatch.setattr(
        application_module,
        "LatestPathPublisher",
        FakeLatestPathPublisher,
    )
    monkeypatch.setattr(
        application_module,
        "InitialPosePublisher",
        FakeInitialPosePublisher,
    )
    monkeypatch.setattr(
        application_module,
        "LocalizationService",
        FakeLocalizationService,
    )
    monkeypatch.setattr(
        application_module,
        "CoveragePathService",
        FakeCoveragePathService,
    )


def test_api5_composition_and_empty_parameter_references() -> None:
    runtime, _ = _runtime()
    application = WallClimbingApplication()

    composition = ProjectComposition(runtime, application)

    assert PROJECT_API_VERSION == 5
    assert application.metadata.api_version == PROJECT_API_VERSION
    assert application.parameter_reference_definitions() == ()
    assert application.parameter_reference_providers() == {}
    assert [item.key for item in composition.reference_resources.definitions] == [
        "core.floor",
        "core.path_point",
        "core.path_route",
    ]
    assert composition.reference_providers.keys() == {
        "core.floor",
        "core.path_point",
        "core.path_route",
    }


def test_external_catalog_mode_does_not_create_a_topic_publisher(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    monkeypatch.delenv(OPERATION_CATALOG_PATH_ENV, raising=False)
    _install_start_fakes(monkeypatch)
    runtime, node = _runtime()
    application = WallClimbingApplication()
    monkeypatch.setattr(
        application_module.logger,
        "handlers",
        [*application_module.logger.handlers, caplog.handler],
    )
    caplog.set_level(logging.WARNING, logger=application_module.__name__)

    application.start(runtime)

    assert node.created == []
    assert application._operation_catalog_publisher is None
    assert f"topic={OPCODE_SCHEMA_TOPIC}" in caplog.text
    assert f"env={OPERATION_CATALOG_PATH_ENV}" in caplog.text
    assert "external_publisher_required" in caplog.text
    application.stop(runtime)


def test_configured_catalog_is_published_once_and_stop_closes_it(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = _write_catalog(tmp_path)
    monkeypatch.setenv(OPERATION_CATALOG_PATH_ENV, str(path))
    _install_start_fakes(monkeypatch)
    runtime, node = _runtime()
    application = WallClimbingApplication()

    application.start(runtime)

    assert len(node.created) == 1
    message_type, topic, qos = node.created[0]
    assert message_type is String
    assert topic == OPCODE_SCHEMA_TOPIC
    assert qos.history == HistoryPolicy.KEEP_LAST
    assert qos.depth == 1
    assert qos.reliability == ReliabilityPolicy.RELIABLE
    assert qos.durability == DurabilityPolicy.TRANSIENT_LOCAL
    assert len(node.publisher.messages) == 1
    assert json.loads(node.publisher.messages[0].data)["operations"][0][
        "operation_code"
    ] == 80
    assert node.destroyed == []

    application.stop(runtime)

    assert node.destroyed == [node.publisher]
    assert application._operation_catalog_publisher is None


@pytest.mark.parametrize("obsolete_layer_setting", [None, "0", "invalid"])
def test_composition_registers_localization_and_clears_it_on_stop(
    monkeypatch: pytest.MonkeyPatch,
    obsolete_layer_setting: str | None,
) -> None:
    _install_start_fakes(monkeypatch)
    monkeypatch.delenv(OPERATION_CATALOG_PATH_ENV, raising=False)
    if obsolete_layer_setting is None:
        monkeypatch.delenv("WALL_LOCALIZATION_LAYER_ID", raising=False)
    else:
        monkeypatch.setenv("WALL_LOCALIZATION_LAYER_ID", obsolete_layer_setting)
    runtime, _ = _runtime()
    application = WallClimbingApplication()
    composition = ProjectComposition(runtime, application)

    composition.start()

    assert runtime.localization.backend is application._localization
    assert application._localization is not None

    composition.stop()

    assert runtime.localization.backend is None


def test_invalid_catalog_blocks_start_before_publisher_creation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = tmp_path / "invalid.json"
    path.write_text('{"operations": [', encoding="utf-8")
    monkeypatch.setenv(OPERATION_CATALOG_PATH_ENV, str(path))
    _install_start_fakes(monkeypatch)
    runtime, node = _runtime()
    application = WallClimbingApplication()
    composition = ProjectComposition(runtime, application)

    with pytest.raises(ProjectCompositionError, match="failed during start") as caught:
        composition.start()

    assert isinstance(caught.value.__cause__, OperationCatalogError)
    assert str(path) in str(caught.value.__cause__)
    assert node.created == []
    assert node.publisher.messages == []
    assert application._operation_catalog_publisher is None


def test_start_failure_after_publish_is_cleaned_up_by_core_stop(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = _write_catalog(tmp_path)
    monkeypatch.setenv(OPERATION_CATALOG_PATH_ENV, str(path))
    monkeypatch.setattr(
        application_module,
        "create_wall_climbing_schema",
        lambda database: None,
    )

    class FailingGateway:
        def __init__(self, node: object) -> None:
            del node
            raise RuntimeError("gateway failed")

    monkeypatch.setattr(application_module, "PlannerGateway", FailingGateway)
    runtime, node = _runtime()
    application = WallClimbingApplication()
    composition = ProjectComposition(runtime, application)

    with pytest.raises(ProjectCompositionError, match="failed during start"):
        composition.start()

    assert len(node.publisher.messages) == 1
    assert node.destroyed == [node.publisher]
    assert application._operation_catalog_publisher is None
