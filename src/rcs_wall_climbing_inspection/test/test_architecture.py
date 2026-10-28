import ast
from pathlib import Path

PACKAGE_ROOT = Path(__file__).parents[1] / "rcs_wall_climbing_inspection"
PUBLIC_CORE_MODULES = {
    "rcs_core_service.project",
    "rcs_core_service.main",
    "rcs_core_service.extensions.database",
    "rcs_core_service.extensions.http",
    "rcs_core_service.extensions.ros",
    "rcs_core_service.extensions.parameter_references",
    "rcs_core_service.extensions.localization",
}
ROS_BOUNDARY_FILES = {
    PACKAGE_ROOT / "application.py",
    PACKAGE_ROOT / "initial_pose_publisher.py",
    PACKAGE_ROOT / "path_publisher.py",
    PACKAGE_ROOT / "planner_gateway.py",
    PACKAGE_ROOT / "operation_catalog.py",
}


def test_project_only_imports_public_core_api() -> None:
    violations: list[str] = []
    for path in PACKAGE_ROOT.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, (ast.Import, ast.ImportFrom)):
                continue
            module = _imported_module(node)
            if module is None or not module.startswith("rcs_core_service"):
                continue
            if module not in PUBLIC_CORE_MODULES:
                violations.append(f"{path.name}:{node.lineno}:{module}")
    assert violations == []


def test_ros_imports_stay_in_adapter_boundary() -> None:
    violations: list[str] = []
    for path in PACKAGE_ROOT.rglob("*.py"):
        if path in ROS_BOUNDARY_FILES:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, (ast.Import, ast.ImportFrom)):
                continue
            module = _imported_module(node)
            if module and module.startswith(
                ("rclpy", "hit_nav_interfaces", "nav_msgs", "geometry_msgs", "std_msgs")
            ):
                violations.append(f"{path.name}:{node.lineno}:{module}")
    assert violations == []


def _imported_module(node: ast.Import | ast.ImportFrom) -> str | None:
    if isinstance(node, ast.ImportFrom):
        return node.module
    if node.names:
        return node.names[0].name
    return None
