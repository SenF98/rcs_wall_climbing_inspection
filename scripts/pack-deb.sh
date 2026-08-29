#!/usr/bin/env bash
# Build the deb from an existing colcon install tree plus an offline wheelhouse.
#
# Inputs:  ./install/          (colcon build output, must already exist)
#          ./requirements-runtime.txt
#          ./packaging/package.env
# Output:  ./dist/<pkg>_<version>_<arch>.deb
#
# Usage: pack-deb.sh --version X.Y.Z [--deb-arch arm64]
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

VERSION=""
DEB_ARCH=""
while [[ $# -gt 0 ]]; do
    case "$1" in
        --version) shift; VERSION="${1:?--version requires a value}" ;;
        --deb-arch) shift; DEB_ARCH="${1:?--deb-arch requires a value}" ;;
        *) echo "[err] unknown argument: $1" >&2; exit 2 ;;
    esac
    shift
done

[[ -n "$VERSION" ]] || { echo "[err] --version is required" >&2; exit 2; }
DEB_ARCH="${DEB_ARCH:-$(dpkg --print-architecture)}"

# shellcheck disable=SC1091
source packaging/package.env
./scripts/validate-package-config.sh

[[ -d install ]] || { echo "[err] ./install missing; run colcon build first" >&2; exit 1; }

STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
mkdir -p "${STAGE}${INSTALL_PREFIX}" "${STAGE}/DEBIAN"

# -L dereferences every symlink. A --symlink-install tree points back into
# build/, which does not exist on the target machine, so copying the links
# verbatim would ship a package full of dangling paths.
cp -rL install/. "${STAGE}${INSTALL_PREFIX}/"

# Offline wheelhouse: the robot has no network, so every runtime dependency is
# resolved here as an arm64 wheel and installed from the package itself.
# --only-binary=:all: makes a missing prebuilt wheel a build failure rather than
# an sdist that the target machine cannot compile.
echo "[pack] resolving runtime wheels for ${DEB_ARCH}"
WHEELHOUSE="${STAGE}${INSTALL_PREFIX}/wheelhouse"
mkdir -p "$WHEELHOUSE"
case "$DEB_ARCH" in
    arm64) PIP_PLATFORM="manylinux2014_aarch64" ;;
    amd64) PIP_PLATFORM="manylinux2014_x86_64" ;;
    *) echo "[err] unsupported --deb-arch: ${DEB_ARCH}" >&2; exit 2 ;;
esac
python3 -m pip download \
    --requirement requirements-runtime.txt \
    --dest "$WHEELHOUSE" \
    --platform "$PIP_PLATFORM" \
    --python-version 310 \
    --implementation cp \
    --only-binary=:all:
cp requirements-runtime.txt "${STAGE}${INSTALL_PREFIX}/requirements-runtime.txt"

if find "$WHEELHOUSE" -maxdepth 1 -type f ! -name '*.whl' | grep -q .; then
    echo "[err] wheelhouse contains a non-wheel artifact; the target cannot build it" >&2
    find "$WHEELHOUSE" -maxdepth 1 -type f ! -name '*.whl' >&2
    exit 1
fi
echo "[pack] wheelhouse: $(find "$WHEELHOUSE" -name '*.whl' | wc -l) wheels"

cat > "${STAGE}${INSTALL_PREFIX}/setup.bash" <<EOF
#!/usr/bin/env bash
# Source this to use ${PACKAGE_NAME} from a shell.
if [ -f /opt/ros/${ROS_DISTRO}/setup.bash ]; then
    source /opt/ros/${ROS_DISTRO}/setup.bash
fi
source ${INSTALL_PREFIX}/local_setup.bash
EOF
chmod +x "${STAGE}${INSTALL_PREFIX}/setup.bash"

# ROS/apt dependencies come from the package manifests; the Python ones are in
# the wheelhouse and must not be resolved through apt (its versions cross
# breaking majors, e.g. pydantic 1.8 against the v2 API this code uses).
DEB_DEPENDS="$(./scripts/resolve-deb-deps.py src --rosdistro "$ROS_DISTRO")"
echo "[pack] Depends: ${DEB_DEPENDS}"

cat > "${STAGE}/DEBIAN/control" <<EOF
Package: ${PACKAGE_NAME}
Version: ${VERSION}
Architecture: ${DEB_ARCH}
Maintainer: ${MAINTAINER_NAME} <${MAINTAINER_EMAIL}>
Section: misc
Priority: optional
Depends: ${DEB_DEPENDS}
Description: ${DESCRIPTION}
 Installs the ROS 2 packages and an offline Python wheelhouse
 to ${INSTALL_PREFIX}.
EOF

cat > "${STAGE}/DEBIAN/postinst" <<EOF
#!/usr/bin/env bash
set -Eeuo pipefail

PREFIX="${INSTALL_PREFIX}"

# Install the pinned runtime dependencies from the bundled wheelhouse. No
# network access and no compiler are needed: every wheel is prebuilt for this
# architecture and CPython 3.10.
#
# --no-index is what makes this offline; without it pip would reach PyPI and
# could resolve different versions than the ones this package was tested with.
/usr/bin/python3 -m pip install \\
    --no-index \\
    --find-links="\${PREFIX}/wheelhouse" \\
    --disable-pip-version-check \\
    --requirement "\${PREFIX}/requirements-runtime.txt"

chmod +x "\${PREFIX}/setup.bash" 2>/dev/null || true

echo ""
echo "[${PACKAGE_NAME}] installed to \${PREFIX}"
echo "Usage:"
echo "    source \${PREFIX}/setup.bash"
EOF
if [[ -n "${LAUNCH_FILE:-}" ]]; then
    cat >> "${STAGE}/DEBIAN/postinst" <<EOF
echo "    ros2 launch ${PRIMARY_ROS_PACKAGE} ${LAUNCH_FILE}"
EOF
else
    cat >> "${STAGE}/DEBIAN/postinst" <<EOF
echo "    ros2 run ${PRIMARY_ROS_PACKAGE} ${CONSOLE_SCRIPT}"
EOF
fi
cat >> "${STAGE}/DEBIAN/postinst" <<'EOF'
echo ""
exit 0
EOF
chmod 755 "${STAGE}/DEBIAN/postinst"

# Only remove what this package created. Runtime data (databases, maps) lives
# outside the prefix and is never touched by package scripts.
cat > "${STAGE}/DEBIAN/postrm" <<EOF
#!/usr/bin/env bash
set -Eeuo pipefail

if [[ "\${1:-}" == purge ]]; then
    rm -rf "${INSTALL_PREFIX}/wheelhouse"
fi
exit 0
EOF
chmod 755 "${STAGE}/DEBIAN/postrm"

mkdir -p dist
DEB_PATH="dist/${PACKAGE_NAME}_${VERSION}_${DEB_ARCH}.deb"
dpkg-deb --root-owner-group --build "$STAGE" "$DEB_PATH"
( cd dist && sha256sum "$(basename "$DEB_PATH")" > "$(basename "$DEB_PATH").sha256" )
echo "[pack] built ${DEB_PATH}"
