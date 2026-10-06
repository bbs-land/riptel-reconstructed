#!/usr/bin/env bash
#
# Build a clean test prefix and install the payload into it.
#
#   ./run/lib/wine/prefix.sh                 rebuild temp/wine/prefix from temp/staged
#   ./run/lib/wine/prefix.sh <payload-dir>   use a different payload
#
# DESTRUCTIVE: wipes $WINEPREFIX first. That is the point -- tests must start clean.
#
# What the prefix needs, and why (see research/reverse-engineering.md):
#   * Windows 7          -- the app's target; Win10+ changes common-control behaviour
#   * 192 DPI            -- so it is legible on a modern display, and because the
#                           DPI-awareness patches are only exercised above 96
#   * NO ctl3d32 in system32/syswow64 -- the app-local Ctl3d32.dll must be the one that
#                           loads; Wine ships its own and it would win otherwise
#   * NO INI seeding into %WINDIR% -- the payload is portable and resolves its INIs next
#                           to RIPTEL.EXE. Seeding %WINDIR% is the OLD pre-portable recipe.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/env.sh"

[[ -n "${1:-}" ]] && PAYLOAD="$1"
if [[ ! -f "$PAYLOAD/RIPTEL.EXE" ]]; then
    echo "[wine/prefix] no RIPTEL.EXE in $PAYLOAD" >&2
    echo "[wine/prefix] build it first:  ./run/stage" >&2
    exit 1
fi
[[ -x "$WINE" ]] || { echo "[wine/prefix] no runner; run ./run/lib/wine/setup.sh first" >&2; exit 1; }

echo "[wine/prefix] prefix:  $WINEPREFIX"
echo "[wine/prefix] payload: $PAYLOAD"

if [[ -d "$WINEPREFIX" ]]; then
    "$RUNNER/bin/wineserver" -k 2>/dev/null || true
    sleep 1
fi
rm -rf "$WINEPREFIX"
mkdir -p "$(dirname "$WINEPREFIX")"

echo "[wine/prefix] wineboot -u"
"$RUNNER/bin/wineboot" -u >/dev/null 2>&1 || true
"$RUNNER/bin/wineserver" -w

echo "[wine/prefix] Windows 7, 192 DPI"
"$WINE" reg add 'HKCU\Software\Wine'         /v Version   /d win7              /f >/dev/null 2>&1
"$WINE" reg add 'HKCU\Software\Wine\Fonts'   /v LogPixels /t REG_DWORD /d 192  /f >/dev/null 2>&1
"$WINE" reg add 'HKCU\Control Panel\Desktop' /v LogPixels /t REG_DWORD /d 192  /f >/dev/null 2>&1

echo "[wine/prefix] removing Wine's own ctl3d32"
rm -f "$WINEPREFIX/drive_c/windows/system32/ctl3d32.dll" \
      "$WINEPREFIX/drive_c/windows/syswow64/ctl3d32.dll"

echo "[wine/prefix] installing payload -> %LocalAppData%\\Programs\\RIPtel"
mkdir -p "$APPDIR"
cp -r "$PAYLOAD/." "$APPDIR/"
chmod -R u+w "$APPDIR"

"$RUNNER/bin/wineserver" -k 2>/dev/null || true
echo "[wine/prefix] done -- $(find "$APPDIR" -type f | wc -l) files"
echo "[wine/prefix] next: ./run/lib/wine/run.sh [telnet://host]"
