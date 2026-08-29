# pyright: basic
import re
import subprocess
from pathlib import Path
from xml.etree import ElementTree

import yaml

from rcs_core_service.project import PROJECT_API_VERSION
from rcs_wall_climbing_inspection.application import WallClimbingApplication
from rcs_wall_climbing_inspection.version import __version__

REPOSITORY_ROOT = Path(__file__).parents[3]
RELEASE_ROOT = REPOSITORY_ROOT / "releases" / "project"
FULL_SHA = re.compile(r"[0-9a-f]{40}")
SEMVER = re.compile(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)")


def _load_yaml(path: Path) -> dict[str, object]:
    document = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(document, dict)
    return document


def _package_version(package_xml: Path) -> str:
    version = ElementTree.parse(package_xml).getroot().findtext("version")
    assert version is not None
    return version


def _submodule_pins() -> dict[str, str]:
    """Map submodule path -> checked-out SHA, recursively."""
    output = subprocess.run(
        ["git", "submodule", "status", "--recursive"],
        cwd=REPOSITORY_ROOT,
        text=True,
        stdout=subprocess.PIPE,
        check=True,
    ).stdout
    pins: dict[str, str] = {}
    for line in output.splitlines():
        if not line.strip():
            continue
        fields = line.strip().split(maxsplit=2)
        pins[fields[1]] = fields[0].lstrip("+-U")
    return pins


def test_project_package_and_declared_versions_match() -> None:
    """The four declarations must agree on one version.

    Deliberately no hard-coded literal here: they check each other, so a
    release bump touches only the files that really declare the version. The
    Git tag is matched against them by scripts/check-release-version.sh at
    packaging time.
    """
    package_xml = Path(__file__).parents[1] / "package.xml"
    compatibility = _load_yaml(RELEASE_ROOT / "compatibility.yaml")

    assert _package_version(package_xml) == __version__
    assert WallClimbingApplication.metadata.version == __version__
    assert compatibility["project_version"] == __version__
    assert SEMVER.fullmatch(__version__), f"{__version__!r} is not SemVer"


def test_platform_submodule_is_pinned_to_a_full_commit() -> None:
    """The gitlink is the only Platform pin; no manifest duplicates it."""
    pins = _submodule_pins()

    platform_sha = pins.get("src/_deps/rcs_platform")
    assert platform_sha is not None, (
        "Platform submodule is not initialised; "
        "run: git submodule update --init --recursive"
    )
    assert FULL_SHA.fullmatch(platform_sha)

    # Interfaces arrive recursively through Platform, so they cannot drift
    # away from the revisions Platform itself was built against.
    for name in ("hit_nav_interfaces", "vcu_interfaces"):
        nested = f"src/_deps/rcs_platform/src/{name}"
        assert nested in pins, f"{name} missing; re-run recursive submodule update"
        assert FULL_SHA.fullmatch(pins[nested])


def test_core_version_satisfies_declared_compatibility_range() -> None:
    compatibility = _load_yaml(RELEASE_ROOT / "compatibility.yaml")
    components = compatibility["components"]
    assert isinstance(components, dict)

    core_package = (
        REPOSITORY_ROOT
        / "src"
        / "_deps"
        / "rcs_platform"
        / "src"
        / "rcs_core_service"
        / "package.xml"
    )
    assert core_package.is_file(), (
        "Platform submodule is not checked out; "
        "run: git submodule update --init --recursive"
    )
    core_version = _package_version(core_package)
    lower, upper = str(components["rcs_core_service"]).split(",")
    assert lower == ">=0.9.0" and upper == "<1.0.0"

    major, minor, _ = (int(part) for part in core_version.split("."))
    assert (major, minor) >= (0, 9) and major < 1, (
        f"checked-out Core {core_version} is outside {components['rcs_core_service']}"
    )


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
