#!/usr/bin/env bash
# Builds an offline .deb of NeuroFlow for Ubuntu: Python 3.14 (python-build-standalone), NeuroFlow
# with openNVE embedded and every dependency, installed under /opt/neuroflow. Nothing is downloaded
# when the package is installed.
#
#   tools/build_deb.sh <neuroflow-with-opennve wheel (cp314, Linux)> <out folder> [arch]
#
# arch: aarch64 (default) or x86_64, the architecture of the wheel and of this computer (the
# dependencies are installed by running the bundled Python). Needs write access to /opt/neuroflow
# (the programs refer to their interpreter by its absolute path), curl or gh, and dpkg-deb.
set -euo pipefail

WHEEL=$(realpath "$1")
OUT=$(realpath -m "$2")
ARCH=${3:-aarch64}
PREFIX=/opt/neuroflow
PYTHON_MINOR=3.14
case "$ARCH" in
  aarch64) DEB_ARCH=arm64 ;;
  x86_64) DEB_ARCH=amd64 ;;
  *) echo "unknown architecture $ARCH" >&2; exit 2 ;;
esac
[ "$(uname -m)" = "$ARCH" ] || { echo "build on $ARCH (this is $(uname -m))" >&2; exit 2; }

WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

# 1. Python from python-build-standalone (the newest release with 3.14 for this architecture)
# (GitHub writes the + of the file name as %2B in the download links)
ASSET_PATTERN="cpython-${PYTHON_MINOR}\.[0-9]+(\+|%2B)[0-9]+-${ARCH}-unknown-linux-gnu-install_only_stripped\.tar\.gz"
if [ -n "${PYTHON_TARBALL:-}" ]; then
  cp "$PYTHON_TARBALL" "$WORK/python.tar.gz"
else
  URL=$(curl -fsSL -H "Accept: application/vnd.github+json" ${GH_TOKEN:+-H "Authorization: Bearer $GH_TOKEN"} \
          "https://api.github.com/repos/astral-sh/python-build-standalone/releases?per_page=5" |
        { grep -oE "https://[^\"]*/${ASSET_PATTERN}" || true; } | sort -V | tail -1)
  [ -n "$URL" ] || { echo "no Python $PYTHON_MINOR for $ARCH in the latest python-build-standalone releases" >&2; exit 1; }
  echo "Python: $URL"
  curl -fsSL -o "$WORK/python.tar.gz" "$URL"
fi
rm -rf "$PREFIX"
mkdir -p "$PREFIX"
tar -xzf "$WORK/python.tar.gz" -C "$PREFIX"   # -> $PREFIX/python
PY="$PREFIX/python/bin/python3"
"$PY" --version

# 2. NeuroFlow with openNVE and every dependency
"$PY" -m pip install --no-cache-dir --disable-pip-version-check --prefer-binary "$WHEEL"
# OpenCV without its GUI: the full build needs libGL / GLib, which a server without internet may not
# have; openNVE and NeuroFlow only draw into images (the user interface is in the browser)
CV_VERSION=$("$PY" -c "import importlib.metadata as m; print(m.version('opencv-python'))")
"$PY" -m pip uninstall -y --disable-pip-version-check opencv-python
"$PY" -m pip install --no-cache-dir --disable-pip-version-check --no-deps "opencv-python-headless==$CV_VERSION"
"$PY" -m pip list --disable-pip-version-check
"$PY" -c "import neuroflow, opennve, cv2, numpy, h5py, neuromorphic_drivers; print('NeuroFlow', neuroflow.__version__, 'openNVE', opennve.__version__)"
NEUROFLOW_VERSION=$("$PY" -c "import neuroflow; print(neuroflow.__version__)")
OPENNVE_VERSION=$("$PY" -c "import opennve; print(opennve.__version__)")
PYTHON_VERSION=$("$PY" -c "import platform; print(platform.python_version())")

# smaller and read-only friendly: no pip cache, compiled bytecode
find "$PREFIX" -name "__pycache__" -type d -prune -exec rm -rf {} +
"$PY" -m compileall -q -j 0 "$PREFIX/python/lib" >/dev/null || true

# 3. the package tree
ROOT="$WORK/root"
mkdir -p "$ROOT$PREFIX" "$ROOT/usr/bin" "$ROOT/DEBIAN" "$ROOT/usr/share/doc/neuroflow"
cp -a "$PREFIX/python" "$ROOT$PREFIX/"
for program in neuroflow opennve; do
  cat > "$ROOT/usr/bin/$program" <<EOF
#!/bin/sh
# $program of the NeuroFlow package (Python $PYTHON_VERSION in $PREFIX): packages installed for the user
# with pip (~/.local) are left out, so that they do not replace the bundled ones
PYTHONNOUSERSITE=1 exec $PREFIX/python/bin/$program "\$@"
EOF
  chmod 755 "$ROOT/usr/bin/$program"
done
cat > "$ROOT/usr/share/doc/neuroflow/README" <<EOF
NeuroFlow $NEUROFLOW_VERSION with openNVE $OPENNVE_VERSION and Python $PYTHON_VERSION, installed in $PREFIX.
Commands: neuroflow (live view and workflow editor; opens the browser), opennve (command line).
Everything is in this package: installing it needs no internet connection.
NeuroFlow: https://github.com/fr3ak2402/NeuroFlow  openNVE: https://github.com/fr3ak2402/openNVE
Python: python-build-standalone (https://github.com/astral-sh/python-build-standalone), PSF license.
EOF
SIZE=$(du -sk "$ROOT" | cut -f1)
DEB_VERSION="${NEUROFLOW_VERSION}-1"
cat > "$ROOT/DEBIAN/control" <<EOF
Package: neuroflow
Version: $DEB_VERSION
Architecture: $DEB_ARCH
Maintainer: fr3ak2402 <96239814+fr3ak2402@users.noreply.github.com>
Installed-Size: $SIZE
Depends: libc6 (>= 2.28)
Section: science
Priority: optional
Homepage: https://github.com/fr3ak2402/NeuroFlow
Description: NeuroFlow and openNVE for event cameras (offline, with Python $PYTHON_VERSION)
 Live view of event cameras, workflow editor and tools of openNVE (Open Neuromorphic Vision
 Engine): openNVE $OPENNVE_VERSION, LiteRT, OpenCV, h5py and Python $PYTHON_VERSION are included,
 so installing needs no internet connection. Installed in $PREFIX; commands neuroflow, opennve.
EOF
mkdir -p "$OUT"
DEB="$OUT/neuroflow_${DEB_VERSION}_${DEB_ARCH}.deb"
dpkg-deb --build --root-owner-group -Zxz "$ROOT" "$DEB"
ls -lh "$DEB"
echo "$DEB"
