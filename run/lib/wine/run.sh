#!/usr/bin/env bash
#
# Launch RIPtel in the test prefix, detached.
#
#   ./run/lib/wine/run.sh                        just launch
#   ./run/lib/wine/run.sh telnet://vert.synchro.net
#
# Prefer the telnet:// argument over typing the address: synthetic keystrokes do not
# reach the app, and on a shared display they collide with the user's own typing.
#
# Never leave a connected BBS window open -- ./run/lib/wine/kill.sh as soon as a test finishes.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/env.sh"

[[ -f "$APPDIR/RIPTEL.EXE" ]] || { echo "[wine/run] no prefix; run ./run/lib/wine/prefix.sh" >&2; exit 1; }
mkdir -p "$(dirname "$LOGFILE")"
cd "$APPDIR"
echo "[wine/run] DISPLAY=$DISPLAY  WINEPREFIX=$WINEPREFIX"
setsid "$WINE" RIPTEL.EXE ${1:+"$1"} </dev/null >"$LOGFILE" 2>&1 &
echo "[wine/run] pid $!  log $LOGFILE"
