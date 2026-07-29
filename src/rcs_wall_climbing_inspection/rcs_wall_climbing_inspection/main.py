"""Executable entry point for the wall-climbing application."""

from rcs_core_service.main import run_core_service
from rcs_wall_climbing_inspection.application import WallClimbingApplication


def main(args: list[str] | None = None) -> None:
    run_core_service(project=WallClimbingApplication(), args=args)


if __name__ == "__main__":
    main()
