"""Validate and publish the deployment-provided operation catalog."""

# ROS Humble generated message types and rclpy APIs lack complete type data.
# pyright: reportUnknownMemberType=false, reportUnknownArgumentType=false
from __future__ import annotations

import json
import logging
import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from jsonschema import Draft7Validator
from jsonschema.exceptions import SchemaError
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, HistoryPolicy, QoSProfile, ReliabilityPolicy
from std_msgs.msg import String

OPERATION_CATALOG_PATH_ENV = "WALL_OPERATION_CATALOG_PATH"
OPCODE_SCHEMA_TOPIC = "/common/opcode_schema_json"
OPCODE_SCHEMA_QOS = QoSProfile(
    history=HistoryPolicy.KEEP_LAST,
    depth=1,
    reliability=ReliabilityPolicy.RELIABLE,
    durability=DurabilityPolicy.TRANSIENT_LOCAL,
)
OPERATION_SCHEMA_TOPIC = OPCODE_SCHEMA_TOPIC
OPERATION_SCHEMA_QOS = OPCODE_SCHEMA_QOS

logger = logging.getLogger(__name__)


class OperationCatalogError(ValueError):
    """The configured operation catalog cannot be published safely."""


@dataclass(frozen=True)
class OperationDefinition:
    """The operation fields consumed by Core's topic catalog."""

    id: int
    operation_code: int
    operation_name: str
    operation_enum: str
    description: str | None
    params_schema: dict[str, object]


@dataclass(frozen=True)
class ValidatedOperationCatalog:
    """A complete, validated JSON document and its operation snapshot."""

    payload: str
    operations: tuple[OperationDefinition, ...]


def load_operation_catalog_from_environment(
    environ: Mapping[str, str] | None = None,
) -> ValidatedOperationCatalog | None:
    """Load the optional catalog file, or return None for external publication."""
    values = os.environ if environ is None else environ
    configured_path = values.get(OPERATION_CATALOG_PATH_ENV)
    if configured_path is None:
        return None

    path = configured_path.strip()
    if not path:
        raise OperationCatalogError(
            f"{OPERATION_CATALOG_PATH_ENV} must name a readable JSON file"
        )
    try:
        return load_operation_catalog(path)
    except OperationCatalogError as error:
        raise OperationCatalogError(
            f"{OPERATION_CATALOG_PATH_ENV} cannot load {path!r}: {error}"
        ) from error


def load_operation_catalog(path: str | Path) -> ValidatedOperationCatalog:
    """Read and validate one complete catalog before any ROS publisher exists."""
    catalog_path = Path(path).expanduser()
    try:
        payload = catalog_path.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise OperationCatalogError(
            f"cannot read operation catalog {catalog_path}: {error}"
        ) from error
    return validate_operation_catalog(payload, source=str(catalog_path))


def validate_operation_catalog(
    payload: str,
    *,
    source: str = "<memory>",
) -> ValidatedOperationCatalog:
    """Validate a complete topic document using Core's operation contract."""
    try:
        document = json.loads(payload)
    except (json.JSONDecodeError, TypeError) as error:
        raise OperationCatalogError(
            f"operation catalog {source} is not valid JSON: {error}"
        ) from error

    if not isinstance(document, dict):
        raise OperationCatalogError(
            f"operation catalog {source} must be a JSON object"
        )
    operations_value = document.get("operations")
    if not isinstance(operations_value, list):
        raise OperationCatalogError(
            f"operation catalog {source} must contain an operations array"
        )
    if not operations_value:
        raise OperationCatalogError(
            f"operation catalog {source} must contain at least one operation"
        )

    operations = tuple(
        _validate_operation(item, source=source, index=index)
        for index, item in enumerate(operations_value)
    )
    for field in ("id", "operation_code", "operation_enum"):
        values = [getattr(operation, field) for operation in operations]
        if len(values) != len(set(values)):
            raise OperationCatalogError(
                f"operation catalog {source} contains duplicate {field}"
            )
    return ValidatedOperationCatalog(payload=payload, operations=operations)


class OperationCatalogPublisher:
    """Publish one validated catalog and retain the ROS publisher until stop."""

    def __init__(
        self,
        node: Node,
        catalog: ValidatedOperationCatalog | str,
    ) -> None:
        if isinstance(catalog, str):
            catalog = validate_operation_catalog(catalog)

        self._node = node
        self._closed = False
        self._publisher: Any = node.create_publisher(
            String,
            OPCODE_SCHEMA_TOPIC,
            OPCODE_SCHEMA_QOS,
        )
        try:
            self._publisher.publish(String(data=catalog.payload))
        except Exception:
            self._closed = True
            try:
                node.destroy_publisher(self._publisher)
            except Exception:
                logger.exception(
                    "event=operation_catalog_publish_cleanup_failed topic=%s",
                    OPCODE_SCHEMA_TOPIC,
                )
            raise

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._node.destroy_publisher(self._publisher)


def _validate_operation(
    value: object,
    *,
    source: str,
    index: int,
) -> OperationDefinition:
    if not isinstance(value, dict):
        raise _operation_error(source, index, "must be a JSON object")

    operation_id = _strict_int(value, "id", source=source, index=index)
    operation_code = _strict_int(value, "operation_code", source=source, index=index)
    operation_name = _strict_str(
        value, "operation_name", source=source, index=index
    )
    operation_enum = _strict_str(
        value, "operation_enum", source=source, index=index
    )

    description = value.get("description")
    if description is not None and not isinstance(description, str):
        raise _operation_error(
            source, index, "description must be a string or null"
        )

    params_schema = value.get("params_schema")
    if not isinstance(params_schema, dict):
        raise _operation_error(
            source, index, "params_schema must be a JSON object"
        )
    _validate_params_schema(params_schema, source=source, index=index)

    return OperationDefinition(
        id=operation_id,
        operation_code=operation_code,
        operation_name=operation_name,
        operation_enum=operation_enum,
        description=description,
        params_schema=params_schema,
    )


def _strict_int(
    operation: dict[str, object],
    field: str,
    *,
    source: str,
    index: int,
) -> int:
    value = operation.get(field)
    if not isinstance(value, int) or isinstance(value, bool):
        raise _operation_error(source, index, f"{field} must be an integer")
    return value


def _strict_str(
    operation: dict[str, object],
    field: str,
    *,
    source: str,
    index: int,
) -> str:
    value = operation.get(field)
    if not isinstance(value, str):
        raise _operation_error(source, index, f"{field} must be a string")
    return value


def _validate_params_schema(
    schema: dict[str, object],
    *,
    source: str,
    index: int,
) -> None:
    if _contains_ref(schema):
        raise _operation_error(
            source, index, "params_schema must not contain $ref"
        )
    if schema.get("type") != "object":
        raise _operation_error(
            source, index, "params_schema root type must be object"
        )
    if schema.get("additionalProperties") is not False:
        raise _operation_error(
            source,
            index,
            "params_schema root additionalProperties must be false",
        )
    try:
        cast(Any, Draft7Validator).check_schema(schema)
    except SchemaError as error:
        raise _operation_error(
            source,
            index,
            f"params_schema is not a valid Draft 7 schema: {error.message}",
        ) from error
    try:
        _validate_reference_schema(schema)
    except OperationCatalogError as error:
        raise _operation_error(
            source, index, f"params_schema {error}"
        ) from error


def _contains_ref(value: object) -> bool:
    if isinstance(value, dict):
        return "$ref" in value or any(_contains_ref(item) for item in value.values())
    if isinstance(value, list):
        return any(_contains_ref(item) for item in value)
    return False


def _validate_reference_schema(schema: Mapping[str, object]) -> None:
    """Mirror Core's supported x-rcs-reference declaration positions."""

    def reject(pointer: str, reason: str) -> None:
        location = pointer or "/"
        raise OperationCatalogError(f"reference error at {location}: {reason}")

    def walk(node: object, pointer: str, supported: bool) -> None:
        if not isinstance(node, dict):
            return
        for keyword in node:
            if keyword.startswith("x-rcs-") and keyword != "x-rcs-reference":
                reject(pointer, f"unknown reference keyword: {keyword}")

        if "x-rcs-reference" in node:
            reference = node["x-rcs-reference"]
            if not supported:
                reject(
                    pointer,
                    "reference declaration is not supported at this schema position",
                )
            if (
                not isinstance(reference, dict)
                or set(reference) != {"resource"}
                or not isinstance(reference.get("resource"), str)
                or not reference["resource"]
            ):
                reject(
                    pointer,
                    "reference declaration must contain only a non-empty resource name",
                )
            if node.get("type") not in ("integer", "string"):
                reject(pointer, "reference type must be integer or string")

        for keyword in (
            "properties",
            "patternProperties",
            "definitions",
            "$defs",
            "dependencies",
        ):
            children = node.get(keyword)
            if isinstance(children, dict):
                for name, child in children.items():
                    escaped = name.replace("~", "~0").replace("/", "~1")
                    walk(
                        child,
                        f"{pointer}/{keyword}/{escaped}",
                        supported
                        and keyword == "properties"
                        and node.get("type") == "object",
                    )

        items = node.get("items")
        if isinstance(items, dict):
            walk(
                items,
                f"{pointer}/items",
                supported and node.get("type") == "array",
            )
        elif isinstance(items, list):
            for item_index, child in enumerate(items):
                walk(child, f"{pointer}/items/{item_index}", False)

        for keyword in ("oneOf", "anyOf", "allOf"):
            children = node.get(keyword)
            if isinstance(children, list):
                for child_index, child in enumerate(children):
                    walk(child, f"{pointer}/{keyword}/{child_index}", False)

        for keyword in (
            "not",
            "if",
            "then",
            "else",
            "contains",
            "additionalProperties",
            "additionalItems",
            "propertyNames",
        ):
            walk(node.get(keyword), f"{pointer}/{keyword}", False)

    walk(schema, "", True)


def _operation_error(source: str, index: int, reason: str) -> OperationCatalogError:
    return OperationCatalogError(
        f"operation catalog {source} operation {index} is invalid: {reason}"
    )
