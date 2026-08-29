#!/usr/bin/env bash
# Assert that a release tag agrees with the version declared in the source.
#
# The source is authoritative: package.xml and version.py declare the release
# version and check each other in test_version.py. This script only refuses a
# tag that disagrees with them, so a mistyped or forgotten bump fails before
# anything is built rather than producing a mislabelled artifact.
#
# Usage: check-release-version.sh <tag>
#   e.g. check-release-version.sh platform/v0.10.0
#
# Prints the bare version (0.10.0) on success so callers can capture it.
set -euo pipefail

TAG="${1:-${GITHUB_REF_NAME:-}}"
TAG_PREFIX="wall/v"
PACKAGE_XML="src/rcs_wall_climbing_inspection/package.xml"
VERSION_PY="src/rcs_wall_climbing_inspection/rcs_wall_climbing_inspection/version.py"

if [ -z "$TAG" ]; then
    echo "[err] no tag given (pass an argument or set GITHUB_REF_NAME)" >&2
    exit 2
fi

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

case "$TAG" in
    "${TAG_PREFIX}"*) ;;
    *)
        echo "[err] tag '${TAG}' does not start with '${TAG_PREFIX}'" >&2
        exit 1
        ;;
esac

# Strip the whole prefix, not just a leading "v": these tags contain a slash,
# so ${TAG#v} would leave "platform/v0.10.0" untouched and every downstream
# artifact name would silently carry a slash.
TAG_VERSION="${TAG#"$TAG_PREFIX"}"

if [[ ! "$TAG_VERSION" =~ ^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$ ]]; then
    echo "[err] tag version '${TAG_VERSION}' is not SemVer X.Y.Z" >&2
    exit 1
fi

XML_VERSION="$(python3 - "$PACKAGE_XML" <<'PY'
import sys
from xml.etree import ElementTree

version = ElementTree.parse(sys.argv[1]).getroot().findtext("version")
if not version:
    raise SystemExit(f"[err] no <version> in {sys.argv[1]}")
print(version.strip())
PY
)"

PY_VERSION="$(python3 - "$VERSION_PY" <<'PY'
import pathlib
import re
import sys

text = pathlib.Path(sys.argv[1]).read_text(encoding="utf-8")
match = re.search(r'__version__\s*=\s*"([^"]+)"', text)
if match is None:
    raise SystemExit(f"[err] no __version__ in {sys.argv[1]}")
print(match.group(1))
PY
)"

if [ "$XML_VERSION" != "$PY_VERSION" ]; then
    echo "[err] source disagrees with itself:" >&2
    echo "        ${PACKAGE_XML}: ${XML_VERSION}" >&2
    echo "        ${VERSION_PY}: ${PY_VERSION}" >&2
    exit 1
fi

if [ "$TAG_VERSION" != "$XML_VERSION" ]; then
    echo "[err] tag '${TAG}' declares ${TAG_VERSION}, but the source declares ${XML_VERSION}." >&2
    echo "       Bump ${PACKAGE_XML} and ${VERSION_PY} together, or retag." >&2
    exit 1
fi

echo "$TAG_VERSION"
