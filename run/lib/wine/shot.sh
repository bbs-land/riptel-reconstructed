#!/usr/bin/env bash
#
# Screenshot / list the app's windows.
#
#   ./run/lib/wine/shot.sh                 list viewable top-level windows
#   ./run/lib/wine/shot.sh out.png         capture the RIPtel window
#
# Needs python-xlib (+ pillow to write the PNG):
#   sudo apt install python3-xlib python3-pil
# or set RIPTEL_PYTHON to an interpreter that has them.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/env.sh"
PY="$(pick_python Xlib)" || {
    echo "[wine/shot] no python with python-xlib." >&2
    echo "            sudo apt install python3-xlib python3-pil" >&2
    exit 1
}
exec "$PY" "$REPO/run/lib/wine/shot.py" "$@"
