# pyright: basic
import re
from pathlib import Path
from xml.etree import ElementTree

import yaml

from rcs_core_service.project import PROJECT_API_VERSION
from rcs_wall_climbing_inspection.application import WallClimbingApplication
from rcs_wall_climbing_inspection.version import __version__

REPOSITORY_ROOT = Path(__file__).parents[3]
RELEASE_ROOT = REPOSITORY_ROOT / "releases" / "project"
FULL_SHA = re.compile(r"[0-9a-f]{40}")


def _load_yaml(path: Path) -> dict[str, object]:
    document = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(document, dict)
    return document


def test_project_package_and_bom_versions_match() -> None:
    package_xml = Path(__file__).parents[1] / "package.xml"
    root = ElementTree.parse(package_xml).getroot()
    bom = _load_yaml(RELEASE_ROOT / "bom.yaml")

    project = bom["project"]
    components = bom["components"]
    assert isinstance(project, dict)
    assert isinstance(components, dict)
    component = components["rcs_wall_climbing_inspection"]
    assert isinstance(component, dict)

    assert root.findtext("version") == __version__ == component["version"] == "0.1.0"
    assert WallClimbingApplication.metadata.version == __version__
    assert project["version"] == "0.1.0"
    assert project["release_status"] == "released"


def test_platform_pin_and_core_version_are_consistent() -> None:
    bom = _load_yaml(RELEASE_ROOT / "bom.yaml")
    compatibility = _load_yaml(RELEASE_ROOT / "compatibility.yaml")
    repos = _load_yaml(RELEASE_ROOT / "rcs-wall-climbing-inspection.repos")

    project = bom["project"]
    components = bom["components"]
    repositories = repos["repositories"]
    assert isinstance(project, dict)
    assert isinstance(components, dict)
    assert isinstance(repositories, dict)
    platform = components["rcs_platform"]
    platform_repo = repositories["rcs_platform"]
    assert isinstance(platform, dict)
    assert isinstance(platform_repo, dict)

    commit = platform["commit"]
    assert isinstance(commit, str) and FULL_SHA.fullmatch(commit)
    assert commit == platform_repo["version"]
    assert project["version"] == compatibility["project_version"] == "0.1.0"
    assert platform["version"] == project["platform_release"] == "0.5.0"
    assert platform["version"] == compatibility["platform_release"]
    compatibility_components = compatibility["components"]
    assert isinstance(compatibility_components, dict)
    assert platform["contains"] == ["rcs_core_service@0.9.0"]
    assert compatibility_components["rcs_core_service"] == ">=0.9.0,<1.0.0"


def test_project_api_version_matches_release_manifest() -> None:
    compatibility = _load_yaml(RELEASE_ROOT / "compatibility.yaml")

    assert (
        WallClimbingApplication.metadata.api_version
        == PROJECT_API_VERSION
        == compatibility["project_api_version"]
        == 3
    )


def test_core_0_9_upgrade_requires_reprovision() -> None:
    compatibility = _load_yaml(RELEASE_ROOT / "compatibility.yaml")
    database = compatibility["database"]
    assert isinstance(database, dict)

    assert database == {
        "schema_migration": "unsupported",
        "upgrade_from_core": "<0.9.0",
        "required_action": "reprovision",
    }
