#!/usr/bin/env python3
"""Assert every runtime requirement has a wheel in the package's wheelhouse.

Without this, `pip install --no-index` would fail on the robot after the deb is
already installed. Wheel filenames normalise the distribution name (PEP 503/427:
lowercased, runs of -_. collapsed to _), so a plain substring match on the
requirement name gives both false negatives and false positives.
"""

from __future__ import annotations

import argparse
import pathlib
import re
import sys


def normalise(name: str) -> str:
    return re.sub(r"[-_.]+", "_", name).lower()


def requirement_names(path: pathlib.Path) -> list[str]:
    names: list[str] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith("-"):
            continue
        # Strip the version specifier and any extras: "uvicorn[standard]==0.46.0".
        name = re.split(r"[<>=!~\[;]", line, maxsplit=1)[0].strip()
        if name:
            names.append(name)
    return names


def wheel_names(paths: list[str]) -> set[str]:
    found: set[str] = set()
    for path in paths:
        filename = path.rsplit("/", 1)[-1]
        if not filename.endswith(".whl"):
            continue
        # <name>-<version>-<python tag>-...
        found.add(normalise(filename.split("-", 1)[0]))
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("requirements", type=pathlib.Path)
    parser.add_argument(
        "--wheel-list",
        type=pathlib.Path,
        required=True,
        help="file holding one wheelhouse path per line (from dpkg-deb --contents)",
    )
    args = parser.parse_args()

    available = wheel_names(
        args.wheel_list.read_text(encoding="utf-8").splitlines()
    )
    missing = [
        name
        for name in requirement_names(args.requirements)
        if normalise(name) not in available
    ]

    if missing:
        print(
            "[err] runtime requirements absent from the wheelhouse: "
            + " ".join(missing),
            file=sys.stderr,
        )
        print(f"       wheelhouse holds: {' '.join(sorted(available))}", file=sys.stderr)
        return 1

    print(f"[wheelhouse] OK: {len(available)} distributions")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
