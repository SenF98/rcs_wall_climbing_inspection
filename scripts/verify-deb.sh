#!/usr/bin/env bash
# Verify a built deb's metadata and contents before it reaches a Release.
#
# Usage: verify-deb.sh <path-to-deb> <expected-version> <expected-arch>
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

DEB_PATH="${1:?usage: verify-deb.sh DEB VERSION ARCH}"
EXPECTED_VERSION="${2:?usage: verify-deb.sh DEB VERSION ARCH}"
EXPECTED_ARCH="${3:?usage: verify-deb.sh DEB VERSION ARCH}"

# shellcheck disable=SC1091
source packaging/package.env

[[ -f "$DEB_PATH" ]] || { echo "[err] package not found: $DEB_PATH" >&2; exit 1; }

field() { dpkg-deb --field "$DEB_PATH" "$1"; }

actual_package="$(field Package)"
actual_version="$(field Version)"
actual_arch="$(field Architecture)"
actual_depends="$(field Depends)"

[[ "$actual_package" == "$PACKAGE_NAME" ]] || {
    echo "[err] package name: expected ${PACKAGE_NAME}, got ${actual_package}" >&2; exit 1; }
[[ "$actual_version" == "$EXPECTED_VERSION" ]] || {
    echo "[err] version: expected ${EXPECTED_VERSION}, got ${actual_version}" >&2; exit 1; }
[[ "$actual_arch" == "$EXPECTED_ARCH" ]] || {
    echo "[err] architecture: expected ${EXPECTED_ARCH}, got ${actual_arch}" >&2; exit 1; }
[[ -n "$actual_depends" ]] || { echo "[err] no Depends metadata" >&2; exit 1; }

# pip runs in postinst, so it must be a hard dependency.
grep -q "python3-pip" <<< "$actual_depends" || {
    echo "[err] Depends is missing python3-pip, which postinst requires" >&2; exit 1; }

# Python packages must never be apt dependencies: they come from the bundled
# wheelhouse at pinned versions. An apt name here means resolve-deb-deps.py
# stopped filtering and the target would get Ubuntu's versions instead.
if grep -oE 'python3-[a-z0-9.+-]+' <<< "$actual_depends" | grep -v '^python3-pip$'; then
    echo "[err] unexpected python3-* apt dependency (see above); these belong in the wheelhouse" >&2
    exit 1
fi

contents="$(dpkg-deb --contents "$DEB_PATH")"
require_path() {
    grep -Fq "$1" <<< "$contents" || { echo "[err] missing from package: $1" >&2; exit 1; }
}

require_path ".${INSTALL_PREFIX}/setup.bash"
require_path ".${INSTALL_PREFIX}/local_setup.bash"
require_path ".${INSTALL_PREFIX}/requirements-runtime.txt"

# colcon's isolated layout puts each package under its own directory
# (<prefix>/<pkg>/share/<pkg>/...) rather than a merged <prefix>/share. Assert
# the isolated path so a layout change is caught here instead of at runtime.
require_path ".${INSTALL_PREFIX}/${PRIMARY_ROS_PACKAGE}/share/${PRIMARY_ROS_PACKAGE}/package.xml"
if [[ -n "${LAUNCH_FILE:-}" ]]; then
    require_path ".${INSTALL_PREFIX}/${PRIMARY_ROS_PACKAGE}/share/${PRIMARY_ROS_PACKAGE}/launch/${LAUNCH_FILE}"
fi

# Every configured colcon package must be present, so a package silently
# dropped from the build is caught before the deb ships.
for package in $COLCON_PACKAGES; do
    require_path ".${INSTALL_PREFIX}/${package}/share/${package}/package.xml"
done

# The wheelhouse is what makes the install work offline. Assert it is populated
# and contains only wheels: an sdist would need a compiler on the robot.
wheel_count="$(grep -c "\.${INSTALL_PREFIX}/wheelhouse/.*\.whl$" <<< "$contents" || true)"
[[ "$wheel_count" -gt 0 ]] || { echo "[err] wheelhouse contains no wheels" >&2; exit 1; }

if grep -E "\.${INSTALL_PREFIX}/wheelhouse/[^/]+$" <<< "$contents" \
        | grep -vE "\.whl$|/$" ; then
    echo "[err] wheelhouse has a non-wheel artifact (see above)" >&2
    exit 1
fi

# Every runtime requirement must actually be present in the wheelhouse, or
# `pip install --no-index` fails on the robot after the deb is installed.
# Wheel filenames normalise the distribution name (PyYAML -> pyyaml,
# pytest-asyncio -> pytest_asyncio), so the comparison is delegated rather than
# done with a substring match here.
wheel_list="$(mktemp)"
trap 'rm -f "$wheel_list"' EXIT
grep -oE "\.${INSTALL_PREFIX}/wheelhouse/[^[:space:]]+\.whl" <<< "$contents" > "$wheel_list"
./scripts/check-wheelhouse.py requirements-runtime.txt --wheel-list "$wheel_list"

echo "[verify] OK: ${actual_package}_${actual_version}_${actual_arch} (${wheel_count} wheels)"
