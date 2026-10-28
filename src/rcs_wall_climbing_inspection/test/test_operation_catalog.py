import json
from pathlib import Path
from typing import cast

import pytest
from rclpy.node import Node
from rclpy.qos import (
    DurabilityPolicy,
    HistoryPolicy,
    QoSProfile,
    ReliabilityPolicy,
)
from std_msgs.msg import String

from rcs_wall_climbing_inspection.operation_catalog import (
    OPCODE_SCHEMA_QOS,
    OPCODE_SCHEMA_TOPIC,
    OPERATION_CATALOG_PATH_ENV,
    OperationCatalogError,
    OperationCatalogPublisher,
    load_operation_catalog,
    load_operation_catalog_from_environment,
    validate_operation_catalog,
)


class FakeROSPublisher:
    def __init__(self, *, fail_publish: bool = False) -> None:
        self.fail_publish = fail_publish
        self.messages: list[String] = []

    def publish(self, message: String) -> None:
        if self.fail_publish:
            raise RuntimeError("publish failed")
        self.messages.append(message)


class FakeNode:
    def __init__(self, *, fail_publish: bool = False) -> None:
        self.publisher = FakeROSPublisher(fail_publish=fail_publish)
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


def _operation(**overrides: object) -> dict[str, object]:
    operation: dict[str, object] = {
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
    operation.update(overrides)
    return operation


def _catalog(*operations: dict[str, object]) -> dict[str, object]:
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "title": "Wall operation catalog",
        "operations": list(operations),
    }


def _write_catalog(
    tmp_path: Path,
    document: object,
    *,
    name: str = "operations.json",
) -> Path:
    path = tmp_path / name
    path.write_text(
        json.dumps(document, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return path


def test_load_preserves_complete_utf8_document_and_operations(tmp_path: Path) -> None:
    document = _catalog(_operation())
    path = tmp_path / "operations.json"
    payload = json.dumps(document, ensure_ascii=False, indent=2) + "\n"
    path.write_text(payload, encoding="utf-8")

    catalog = load_operation_catalog(path)

    assert catalog.payload == payload
    assert catalog.operations[0].operation_code == 80
    assert catalog.operations[0].operation_name == "Wall inspection"


def test_missing_file_reports_the_configured_path(tmp_path: Path) -> None:
    path = tmp_path / "missing.json"

    with pytest.raises(OperationCatalogError, match=str(path)):
        load_operation_catalog(path)


@pytest.mark.parametrize(
    "payload",
    [
        "{",
        "[]",
        '{"title": "missing operations"}',
        '{"operations": {}}',
        '{"operations": []}',
    ],
)
def test_invalid_catalog_document_is_rejected(payload: str) -> None:
    with pytest.raises(OperationCatalogError):
        validate_operation_catalog(payload)


@pytest.mark.parametrize("field", ["id", "operation_code", "operation_enum"])
def test_duplicate_operation_identity_is_rejected(field: str) -> None:
    first = _operation()
    second = _operation(
        id=2,
        operation_code=81,
        operation_enum="SECOND_OPERATION",
    )
    second[field] = first[field]
    payload = json.dumps(_catalog(first, second), ensure_ascii=False)

    with pytest.raises(OperationCatalogError, match=f"duplicate {field}"):
        validate_operation_catalog(payload)


@pytest.mark.parametrize(
    "schema",
    [
        {"type": "array", "items": {}, "additionalProperties": False},
        {"type": "object", "properties": {}},
        {
            "type": "object",
            "properties": {"target": {"$ref": "#/definitions/target"}},
            "additionalProperties": False,
            "definitions": {"target": {"type": "integer"}},
        },
        {
            "type": "object",
            "properties": {},
            "additionalProperties": False,
            "required": "not-an-array",
        },
        {
            "type": "object",
            "properties": {
                "point": {
                    "type": "integer",
                    "x-rcs-reference": {
                        "resource": "core.path_point",
                        "extra": 1,
                    },
                }
            },
            "additionalProperties": False,
        },
    ],
)
def test_invalid_operation_schema_is_rejected(schema: object) -> None:
    payload = json.dumps(_catalog(_operation(params_schema=schema)))

    with pytest.raises(OperationCatalogError, match="params_schema"):
        validate_operation_catalog(payload)


def test_absent_environment_variable_selects_external_mode() -> None:
    assert load_operation_catalog_from_environment({}) is None


def test_environment_variable_loads_configured_file(tmp_path: Path) -> None:
    path = _write_catalog(tmp_path, _catalog(_operation()))

    catalog = load_operation_catalog_from_environment(
        {OPERATION_CATALOG_PATH_ENV: str(path)}
    )

    assert catalog is not None
    assert catalog.operations[0].operation_enum == "WALL_INSPECTION"


def test_empty_environment_path_is_rejected() -> None:
    with pytest.raises(OperationCatalogError, match=OPERATION_CATALOG_PATH_ENV):
        load_operation_catalog_from_environment(
            {OPERATION_CATALOG_PATH_ENV: " "}
        )


def test_publisher_uses_latched_qos_and_publishes_complete_payload_once() -> None:
    catalog = validate_operation_catalog(
        json.dumps(_catalog(_operation()), ensure_ascii=False)
    )
    node = FakeNode()

    publisher = OperationCatalogPublisher(node, catalog)  # type: ignore[arg-type]

    assert node.created == [(String, OPCODE_SCHEMA_TOPIC, OPCODE_SCHEMA_QOS)]
    qos = node.created[0][2]
    assert qos.history == HistoryPolicy.KEEP_LAST
    assert qos.depth == 1
    assert qos.reliability == ReliabilityPolicy.RELIABLE
    assert qos.durability == DurabilityPolicy.TRANSIENT_LOCAL
    assert [message.data for message in node.publisher.messages] == [catalog.payload]

    publisher.close()
    publisher.close()
    assert node.destroyed == [node.publisher]


def test_publisher_validates_before_creating_a_topic_publisher() -> None:
    node = FakeNode()

    with pytest.raises(OperationCatalogError, match="at least one operation"):
        OperationCatalogPublisher(
            cast(Node, node),
            json.dumps(_catalog()),
        )

    assert node.created == []
    assert node.publisher.messages == []


def test_publisher_cleans_up_when_the_single_publish_fails() -> None:
    node = FakeNode(fail_publish=True)
    catalog = validate_operation_catalog(json.dumps(_catalog(_operation())))

    with pytest.raises(RuntimeError, match="publish failed"):
        OperationCatalogPublisher(node, catalog)  # type: ignore[arg-type]

    assert node.destroyed == [node.publisher]


def test_valid_catalog_must_use_strict_operation_field_types() -> None:
    operation = _operation(id=True)
    payload = json.dumps(_catalog(operation))

    with pytest.raises(OperationCatalogError, match="id must be an integer"):
        validate_operation_catalog(payload)


def test_unknown_operation_fields_are_ignored_like_core_contract() -> None:
    operation = _operation(extension_metadata={"source": "deployment"})

    catalog = validate_operation_catalog(json.dumps(_catalog(operation)))

    assert catalog.operations[0].operation_code == 80
