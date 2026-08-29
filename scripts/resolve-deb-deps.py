#!/usr/bin/env python3
"""Resolve the ROS runtime dependencies of local packages to apt package names.

Python dependencies are deliberately excluded: they ship as prebuilt wheels in
the package's own wheelhouse, pinned to the versions this code is tested
against. Resolving them through apt would install whatever Ubuntu 22.04
happens to carry, which crosses breaking major boundaries (apt pydantic 1.8.2
against the v2 API used here, apt sqlalchemy 1.4 against the 2.0 API).
"""

from __future__ import annotations

import argparse
import pathlib
import subprocess
import sys
import xml.etree.ElementTree as ET

RUNTIME_TAGS = {"depend", "exec_depend"}
IGNORED_PATH_PARTS = {"build", "install", ".git"}
# Always required regardless of what the manifests declare: the wheelhouse is
# installed with pip in postinst.
BASE_DEPENDS = {"python3-pip"}


def package_metadata(source_root: pathlib.Path) -> tuple[set[str], set[str]]:
    local_names: set[str] = set()
    runtime_keys: set[str] = set()

    package_files = [
        path
        for path in sorted(source_root.glob("**/package.xml"))
        if IGNORED_PATH_PARTS.isdisjoint(path.parts)
    ]
    if not package_files:
        raise RuntimeError(f"no package.xml found below {source_root}")

    roots = []
    for package_file in package_files:
        root = ET.parse(package_file).getroot()
        name = root.findtext("name")
        if not name:
            raise RuntimeError(f"missing package name in {package_file}")
        local_names.add(name.strip())
        roots.append(root)

    for root in roots:
        for child in root:
            if child.tag in RUNTIME_TAGS and child.text:
                dependency = child.text.strip()
                if dependency in local_names:
                    continue
                # python3-* keys are satisfied by the wheelhouse.
                if dependency.startswith("python3-"):
                    continue
                runtime_keys.add(dependency)

    return local_names, runtime_keys


def resolve_key(key: str, ros_distro: str) -> list[str]:
    result = subprocess.run(
        ["rosdep", "resolve", "--rosdistro", ros_distro, key],
        check=True,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    packages = [
        line.strip()
        for line in result.stdout.splitlines()
        if line.strip() and not line.startswith("#")
    ]
    if not packages:
        raise RuntimeError(f"rosdep key {key!r} did not resolve to an apt package")
    return packages


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_root", type=pathlib.Path)
    parser.add_argument("--rosdistro", default="humble")
    args = parser.parse_args()

    _, keys = package_metadata(args.source_root)
    apt_packages: set[str] = set(BASE_DEPENDS)
    for key in sorted(keys):
        apt_packages.update(resolve_key(key, args.rosdistro))

    print(", ".join(sorted(apt_packages)))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (RuntimeError, subprocess.CalledProcessError) as exc:
        print(f"[err] {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
