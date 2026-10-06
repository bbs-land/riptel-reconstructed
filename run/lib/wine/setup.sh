#!/usr/bin/env bash
#
# Install the pinned Bottles Wine runner. Idempotent -- safe to re-run.
#
#   ./run/lib/wine/setup.sh            install if missing, then report the version
#   ./run/lib/wine/setup.sh --force    re-download even if present
#
# There is NO system Wine requirement and NO sudo. The Bottles flatpak does not need to
# have been launched: this drops the runner straight into the directory Bottles uses, so
# the GUI picks it up later if you ever want it.
#
# Do NOT `apt install wine` instead. research/ measurements are all against this exact
# build; a distro Wine is a different build and makes results non-comparable.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/env.sh"

FORCE=""
[[ "${1:-}" == "--force" ]] && FORCE=1

if [[ -x "$WINE" && -z "$FORCE" ]]; then
    echo "[wine/setup] already installed: $RUNNER"
else
    command -v curl >/dev/null || { echo "[wine/setup] curl is required" >&2; exit 1; }
    echo "[wine/setup] installing $RUNNER_VER (~155 MB download, ~630 MB on disk)"
    mkdir -p "$RUNNERS_DIR"
    tmp="$RUNNERS_DIR/.$RUNNER_VER.tar.xz.part"
    curl -fsSL --retry 3 -o "$tmp" "$RUNNER_URL"
    rm -rf "$RUNNER" "$RUNNER-x86_64"
    tar -xf "$tmp" -C "$RUNNERS_DIR"
    rm -f "$tmp"
    # The tarball unpacks as <ver>-x86_64; Bottles expects the bare runner name.
    [[ -d "$RUNNER-x86_64" ]] && mv "$RUNNER-x86_64" "$RUNNER"
    [[ -x "$WINE" ]] || { echo "[wine/setup] no wine at $WINE after extract" >&2; exit 1; }
fi

echo -n "[wine/setup] "; "$WINE" --version
echo "[wine/setup] next: ./run/lib/wine/prefix.sh"
