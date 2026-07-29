from rcs_wall_climbing_inspection.application import WallClimbingApplication
from rcs_wall_climbing_inspection.version import __version__


def test_project_metadata_uses_package_version() -> None:
    assert WallClimbingApplication.metadata.name == "wall_climbing_inspection"
    assert WallClimbingApplication.metadata.version == __version__ == "0.1.0"
