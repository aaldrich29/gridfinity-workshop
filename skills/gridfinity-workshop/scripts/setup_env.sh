#!/usr/bin/env bash
# One-time (per session) setup for gridfinity-workshop on Linux x86_64.
#   - OpenSCAD development snapshot (the library needs features newer than the 2021.01 release)
#   - gridfinity_extended_openscad library (github.com/ostat/gridfinity_extended_openscad)
#   - Python packages
# Re-running is safe; finished steps are skipped. Prints the env vars to use at the end.
set -euo pipefail
PREFIX="${GF_PREFIX:-$HOME/.gridfinity}"
LIB="${GRIDFINITY_LIB:-$HOME/gridfinity_extended_openscad}"
mkdir -p "$PREFIX/bin"

# 1. Python packages
python3 -c "import cv2, numpy, scipy, shapely, trimesh, ezdxf, reportlab, PIL" 2>/dev/null || \
  pip install -q opencv-contrib-python-headless numpy scipy shapely trimesh ezdxf reportlab pillow manifold3d \
      --break-system-packages 2>/dev/null || \
  pip install -q opencv-contrib-python-headless numpy scipy shapely trimesh ezdxf reportlab pillow manifold3d
python3 -c "import cv2; cv2.aruco" || { echo "OpenCV without aruco - install opencv-contrib-python-headless"; exit 1; }

# 2. OpenSCAD development snapshot
have_new_openscad() { "$1" --version 2>&1 | grep -qE 'version 20(2[4-9]|[3-9][0-9])'; }
OSCAD=""
for c in "${OPENSCAD:-}" "$PREFIX/bin/oscad" openscad-nightly openscad; do
  [ -n "$c" ] && command -v "$c" >/dev/null 2>&1 && have_new_openscad "$c" && { OSCAD="$(command -v "$c")"; break; }
done
if [ -z "$OSCAD" ]; then
  if [ "$(uname -s)" != "Linux" ] || [ "$(uname -m)" != "x86_64" ]; then
    echo "Install the OpenSCAD development snapshot manually: https://openscad.org/downloads.html#snapshots"
    echo "then set OPENSCAD=/path/to/openscad"; exit 1
  fi
  NAME=$(curl -fsSL https://files.openscad.org/snapshots/ | grep -oE 'OpenSCAD-[0-9.]+-x86_64\.AppImage' | sort -u | tail -1)
  [ -n "$NAME" ] || { echo "Couldn't list files.openscad.org/snapshots (network blocked?)"; exit 1; }
  echo "Downloading $NAME ..."
  curl -fsSL -o "$PREFIX/openscad.AppImage" "https://files.openscad.org/snapshots/$NAME"
  chmod +x "$PREFIX/openscad.AppImage"
  (cd "$PREFIX" && rm -rf squashfs-root && ./openscad.AppImage --appimage-extract >/dev/null)   # no FUSE needed
  ln -sf "$PREFIX/squashfs-root/AppRun" "$PREFIX/bin/oscad"
  OSCAD="$PREFIX/bin/oscad"
fi
echo "OpenSCAD: $("$OSCAD" --version 2>&1 | tail -1)"

# 3. Library
if [ ! -f "$LIB/gridfinity_basic_cup.scad" ]; then
  git clone --depth 1 https://github.com/ostat/gridfinity_extended_openscad "$LIB"
fi
echo "Library: $LIB ($(git -C "$LIB" log -1 --format=%cd --date=short 2>/dev/null || echo unknown))"

# 4. Smoke test
TMP=$(mktemp -d)
"$OSCAD" --backend=manifold -o "$TMP/t.stl" -D 'width=[1,0]' -D 'depth=[1,0]' -D 'height=[2,0]' \
  "$LIB/gridfinity_basic_cup.scad" >/dev/null 2>&1 && echo "Smoke test: OK" || { echo "Smoke test FAILED"; exit 1; }
echo
echo "export OPENSCAD=$OSCAD"
echo "export GRIDFINITY_LIB=$LIB"
