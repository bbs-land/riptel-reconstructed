#!/usr/bin/env bash
#
# Stop everything in the test prefix.
#
# ⚠ NEVER use `pkill -f RIPTEL.EXE` (or `pkill -f` anything) in this repo's workflow:
#   -f matches the agent harness's own command line and kills the session shell.
#   wineserver -k is scoped to $WINEPREFIX and is the safe form.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/env.sh"
"$RUNNER/bin/wineserver" -k 2>/dev/null || true
echo "[wine/kill] wineserver -k  ($WINEPREFIX)"
