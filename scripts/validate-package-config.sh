#!/usr/bin/env bash
# Validate the repository's packaging contract before anything is built.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
CONFIG_FILE="${1:-${REPO_ROOT}/packaging/package.env}"
[[ -f "$CONFIG_FILE" ]] || { echo "[err] config not found: $CONFIG_FILE" >&2; exit 1; }
# shellcheck disable=SC1090
source "$CONFIG_FILE"

cd "$REPO_ROOT"

for name in PACKAGE_NAME ROS_DISTRO UBUNTU_VERSION INSTALL_PREFIX \
            COLCON_PACKAGES PRIMARY_ROS_PACKAGE CONSOLE_SCRIPT \
            MAINTAINER_NAME MAINTAINER_EMAIL DESCRIPTION; do
    [[ -n "${!name:-}" ]] || { echo "[err] missing ${name} in ${CONFIG_FILE}" >&2; exit 1; }
done

[[ "$PACKAGE_NAME" =~ ^[a-z0-9][a-z0-9+.-]+$ ]] || {
    echo "[err] invalid PACKAGE_NAME: $PACKAGE_NAME" >&2; exit 1; }
[[ "$INSTALL_PREFIX" == /* && "$INSTALL_PREFIX" != */ ]] || {
    echo "[err] INSTALL_PREFIX must be absolute without a trailing slash" >&2; exit 1; }
[[ "$COLCON_PACKAGES" == *"$PRIMARY_ROS_PACKAGE"* ]] || {
    echo "[err] PRIMARY_ROS_PACKAGE is not in COLCON_PACKAGES" >&2; exit 1; }

# Every colcon package must exist somewhere under src/, including the ones that
# arrive through a submodule (src/_deps/rcs_platform/src/...). Searching rather
# than assuming a fixed depth keeps this working for both the standalone
# Platform layout and the application layout.
for package in $COLCON_PACKAGES; do
    found="$(find src -name package.xml -path "*/${package}/package.xml" \
        -not -path "*/build/*" -not -path "*/install/*" -print -quit 2>/dev/null)"
    [[ -n "$found" ]] || {
        echo "[err] package.xml not found for colcon package: ${package}" >&2
        echo "       (is the submodule checked out? git submodule update --init --recursive)" >&2
        exit 1
    }
done

# LAUNCH_FILE is optional: Wall ships only a console_script. When it is set the
# file must exist, so a typo cannot silently produce a package whose documented
# start command does not work.
primary_dir="$(dirname "$(find src -name package.xml \
    -path "*/${PRIMARY_ROS_PACKAGE}/package.xml" \
    -not -path "*/build/*" -not -path "*/install/*" -print -quit)")"
if [[ -n "${LAUNCH_FILE:-}" ]]; then
    [[ -f "${primary_dir}/launch/${LAUNCH_FILE}" ]] || {
        echo "[err] launch file missing: ${primary_dir}/launch/${LAUNCH_FILE}" >&2
        exit 1
    }
fi

grep -Fq "${CONSOLE_SCRIPT} = " "${primary_dir}/setup.py" || {
    echo "[err] CONSOLE_SCRIPT '${CONSOLE_SCRIPT}' is not an entry point in ${primary_dir}/setup.py" >&2
    exit 1
}

[[ -f requirements-runtime.txt ]] || {
    echo "[err] requirements-runtime.txt is required for the offline wheelhouse" >&2
    exit 1
}

echo "[config] OK: ${PACKAGE_NAME} (${ROS_DISTRO}, ${UBUNTU_VERSION}, ${INSTALL_PREFIX})"
