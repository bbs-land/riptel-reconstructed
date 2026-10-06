# Shared environment for the RIPtel Wine harness. Source it; do not execute.
#
#   REPO             repo root (derived, never hardcoded)
#   RUNNER_VER       the pinned Bottles runner. Changing it is a deliberate act --
#                    every measurement in research/ was taken on this build.
#   RIPTEL_WINEPREFIX   override the prefix location (default temp/wine/prefix)
#   RIPTEL_DISPLAY      override the X display (default :0)
#   RIPTEL_PAYLOAD      override the payload (default temp/staged)

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"

RUNNER_VER="soda-11.0-5"
RUNNERS_DIR="$HOME/.var/app/com.usebottles.bottles/data/bottles/runners"
RUNNER="$RUNNERS_DIR/$RUNNER_VER"
RUNNER_URL="https://github.com/bottlesdevs/wine/releases/download/$RUNNER_VER/$RUNNER_VER-x86_64.tar.xz"
WINE="$RUNNER/bin/wine"

# temp/ is gitignored, so the prefix survives reboots and sessions but is never committed.
# (The session scratchpad is NOT durable -- a new session gets a new path.)
export WINEPREFIX="${RIPTEL_WINEPREFIX:-$REPO/temp/wine/prefix}"
export WINEDLLOVERRIDES="ctl3d32=n"     # app-local Ctl3d32.dll must win
export WINEDEBUG="${WINEDEBUG:--all}"
export DISPLAY="${RIPTEL_DISPLAY:-:0}"

PAYLOAD="${RIPTEL_PAYLOAD:-$REPO/temp/staged}"
APPDIR="$WINEPREFIX/drive_c/users/$USER/AppData/Local/Programs/RIPtel"
LOGFILE="$REPO/temp/wine/wine.log"

# Pick a python that can import a given module (mirrors run/stage's approach).
# usage: pick_python <module>   -> echoes an interpreter path, or returns 1
pick_python() {
    local mod="$1" c
    for c in "${RIPTEL_PYTHON:-}" python3 "$REPO/temp/venv/bin/python3"; do
        [[ -n "$c" ]] && command -v "$c" >/dev/null 2>&1 || [[ -x "$c" ]] || continue
        "$c" -c "import $mod" >/dev/null 2>&1 && { command -v "$c" || echo "$c"; return 0; }
    done
    return 1
}
