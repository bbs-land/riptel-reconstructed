# RIPtel 3.1 — Reverse-Engineering & Patch Reference

Durable RE findings for the RIPtel 3.1 patch project. This is the permanent record
(checked in). Session-transient state lives in `../WORKING.md` (NOT checked in); the
installer manifest lives in `./install-findings.md`.

The **canonical source of truth for every code patch is the two patcher scripts**:
`../_transform/scripts/patch_riptel.py` (RIPTEL.EXE) and `../_transform/scripts/patch_ripscrip.py` (Ripscrip.dll).
The addresses below document what those scripts do and why. If a script and this doc
disagree, the script wins — update this doc.

---

## What this project is

Reverse-engineer + binary-patch the 1997 RIPtel 3.1 Visual Telnet (a RIPscrip BBS
client) with no source, so it: runs on Windows 7+ per-user, is registered as
"RIPtel User", has no eval time-bomb, launches windowed/centered/resizable, is
DPI-aware, and **scales its RIP graphics cleanly to any window size**.

Companion documents in `./rip-startup/`:
- [`rip-startup/demos.md`](rip-startup/demos.md) — proof that **no RIP scene is compiled into either
  binary**; the EXE holds one 10-byte `$>menu.fn$` string and plays everything from `ICONS\`.
- [`rip-startup/startup.md`](rip-startup/startup.md) — how `ICONS\MENU.*` chains together, the
  LAB/CMD/MSG variable system, geometry, the fragile status-line save/restore, the `0xA8` ©
  encoding oddity, and a checklist for changing the home screen.

- Original (unpatched-but-relocatable) payload: `../_original/files/` (**NEVER edit — see CLAUDE.md**)
- Original installer: `../_original/installer/` (**NEVER edit**)
- Deliverable: `../temp/staged/`
- The before/after Wine bottles used for the install analysis have been removed from the repo;
  their findings are captured in `./install-findings.md`.

## Toolchain / paths (recreate as needed)

- **Patchers:** `../_transform/scripts/patch_riptel.py`, `../_transform/scripts/patch_ripscrip.py` — need `keystone-engine`.
- **Version:** `version.json` at the repo root is the single source of truth.
  `../_transform/scripts/buildversion.py` derives from it (`version_number()`), the patchers import
  it for their build banner, and `run/stage` regenerates the gitignored
  `../_transform/installer/version.nsh` that `riptel.nsi` includes. Run it bare to see everything
  it derives; `--nsh` rewrites the NSIS include.
  ⚠ The **RIPscrip version reply is NOT derived from version.json** — it is the RIPscrip language
  level, hardcoded as `RIPVER` in `patch_ripscrip.py`. Same for the app's own `"3.1"` literal,
  which is currently left at stock. See the Versioning section of `../TODO.md`.
- **keystone venv:** `python3 -m venv <SCRATCH>/venv && <SCRATCH>/venv/bin/pip install keystone-engine`.
  ⚠ This needs `python3.14-venv` on Ubuntu 26.04 — stock python 3.14 ships no `ensurepip`, so
  `python3 -m venv` cannot bootstrap pip without it (it is in the apt line under Bootstrapping).
  With it installed, `./run/stage` creates `temp/venv` by itself and nothing manual is required.
  Without sudo, `uv` is the fallback: `uv venv <SCRATCH>/venv && VIRTUAL_ENV=<SCRATCH>/venv uv pip
  install keystone-engine`, then `RIPTEL_PYTHON=<SCRATCH>/venv/bin/python RIPTEL_NO_VENV=1 ./run/stage`.
- **Disassembly:** `objdump -d` of the `_original/files/` binaries (AT&T). Note objdump misaligns in
  a few data-adjacent spots (e.g. around 0x10065431) — disassemble from the exact file
  offset there.
- **RIPscrip 3.x spec** (maintainer's in-progress protocol RE; **this app is the CANONICAL
  interpretation** — where they disagree, the binary wins and the spec should be corrected).
  Two checkouts exist and they use **different file-naming schemes**; cite the right one:
  - **Current / primary — use this:** `~/src/github.com/bbs-land/remote-imaging-protocol/version/3.0/ripscrip/`
    (dotted names). Keep in context: `README.md` + `1.1-protocol-and-command-hierarchy.md`;
    `1.4-terminal-ansi-view.md` has the text-mode size table; `9.0-command-reference.md` is the
    opcode index; `4.2-mouse-fields-and-pointer.md` / `4.3-buttons.md` cover `1M` / `1U`;
    `5.0-host-commands.md` + `5.5-file-transfer-and-queries.md` cover queries and `$FIELDID$`.
  - Older layout, still on disk: `…/remote-imaging-protocol (original)/version/3.x/ripscrip/`
    (numbered `01-`…`22-`). Earlier notes in this file cite `11-level-1-commands.md`,
    `12-level-2-commands.md` and `14-host-commands.md` — those are this tree, not the one above.


### Bootstrapping a bare machine — `./run/wine-up`

**The scripts are the recipe; this section is the why.** They are checked in, idempotent, and
derive the repo root from their own location, so they work in any clone and any session:

```
sudo apt install imagemagick xdotool wmctrl xserver-xephyr python3.14-venv python3-xlib nsis

./run/stage                    # build temp/staged/ from _original/files/
./run/wine-up [telnet://host]  # does every step below that is missing, then launches
                               #   --fresh rebuilds the prefix first

# the individual steps, if needed on their own:
./run/lib/wine/setup.sh        # fetch + install the pinned Bottles runner (no sudo, skips if present)
./run/lib/wine/prefix.sh       # clean Win7 prefix @192 DPI + payload  (DESTRUCTIVE: wipes the prefix)
./run/lib/wine/run.sh          # launch; optional telnet://host argument
./run/lib/wine/shot.sh x.png   # screenshot the window
./run/lib/wine/kill.sh         # wineserver -k  (NEVER pkill -f)
```

Environment knobs live in `run/lib/wine/env.sh`: `RIPTEL_WINEPREFIX`, `RIPTEL_DISPLAY`,
`RIPTEL_PAYLOAD`, `RIPTEL_PYTHON`.

Why each apt package: `imagemagick` = `import`/`convert` (ImageMagick 7 ships suffixed
`import-im7.q16` binaries but registers the plain names via `update-alternatives`, so older
notes still work); `python3.14-venv` = `ensurepip`, which stock 3.14 omits; `python3-xlib` =
the XTEST/XFixes helpers; `xserver-xephyr` = the nested-X small-screen test; `wmctrl` = EWMH
maximize, the modal-proof Alt+Enter; `nsis` = `makensis` for the installer.
⚠ `apt install keystone` is the **OpenStack identity service**, not the assembler —
`keystone-engine` is pip-only.

**Wine itself is not from apt.** Done 2026-09-30 on a fresh Ubuntu 26.04 install: there is no
system Wine, and the Bottles flatpak ships no runner until launched once, so
`~/.var/app/com.usebottles.bottles` may not exist at all. `run/lib/wine/setup.sh` drops the pinned
runner (`soda-11.0-5`, 155 MB download / ~630 MB on disk) straight into the directory Bottles
uses — no sudo, no GUI run, and the Bottles GUI picks it up later if wanted. The tarball
unpacks as `soda-11.0-5-x86_64` and is renamed to the bare runner name.
⚠ **Do not `apt install wine`** (10.0 on 26.04). Every measurement in `research/` was taken on
this exact runner build; a distro Wine makes results non-comparable. Changing `RUNNER_VER` in
`run/lib/wine/env.sh` is a deliberate act for the same reason.

**Where the prefix lives.** `temp/wine/prefix` — `temp/` is gitignored, so it survives reboots
and sessions but is never committed. ⚠ Do **not** put it in the agent session scratchpad: a new
session gets a new scratchpad path, so the prefix silently vanishes between sessions.

**What the prefix needs** (all done by `run/lib/wine/prefix.sh`): Windows 7; 192 DPI via `LogPixels`
= `0xc0` under **both** `HKCU\Software\Wine\Fonts` and `HKCU\Control Panel\Desktop`;
`ctl3d32.dll` deleted from `system32`+`syswow64` with `WINEDLLOVERRIDES=ctl3d32=n` so the
app-local copy wins; payload into `%LocalAppData%\Programs\RIPtel`. **No INI seeding** — see
Build + test.

⚠ **This machine differs from the older notes below.** Only `:0` exists (the old box had `:1`).
Wine reports WM_CLASS `steam_proton`, so match on the window **name** (`RIPtel (No Connection)`)
when looking a window up. `run/lib/wine/shot.py` uses python-xlib + pillow rather than
`import -window`, which cannot capture the OS mouse cursor anyway.

**Sanity check that the whole toolchain is intact:** `./run/stage` must reproduce `RIPTEL.EXE`
md5 `d2ca6159…` and `Ripscrip.dll` md5 `8c74f023…`, and `./run/lib/wine/run.sh` must come up windowed
at **1280×997** (3440×1440 screen) on the button menu with no licence/nag/tips box.
Verified end-to-end 2026-09-30.


## Building the deliverable — `./run/stage`

One command builds `temp/staged/` from scratch. `run/stage` is a thin entry point; the work is in
`_transform/scripts/stage.py`. It picks a Python with `keystone-engine`, falling back to creating
`temp/venv` and pip-installing it on first run (`$RIPTEL_PYTHON` overrides; `RIPTEL_NO_VENV=1`
makes a missing keystone a hard error instead of bootstrapping).

Order of operations — **later steps overwrite earlier ones**:

1. `temp/staged/` deleted and recreated; `_original/files/` copied in byte-exact
2. both patchers run from the **pristine** inputs (never from a previous stage)
3. CRLF for `readme.txt`, `RIPTEL.INI`, `RIPSCRIP.INI`
4. `riptel.pho` blanked to its 150-byte header
5. `PATCH.md` → `PATCH.txt`, then the overlay trees
6. manifest + MD5s

**Overlay trees** — the supported way to add or replace deliverable files without editing a
script. Copied recursively (subdirectories preserved), text files (`.txt .md .ini .nfo .diz .bat
.cmd`) get LF→CRLF, everything else is byte-exact so binaries are safe to drop in. Each file is
logged, and one that shadows something already staged is marked `(REPLACES staged file)` so it is
never silent.

| Dir | In the distribution zip | Inside `<INSTALLDIR>` | Staged by `run/stage`? |
|---|---|---|---|
| `_transform/_both/` | yes | yes | yes, first |
| `_transform/_inner/` | no | yes | yes, last (wins) |
| `_transform/_outer/` | yes | **no** | **no** — never staged, never installed |

The distribution zip (not built yet — see TODO) is the generated installer plus `_both/` plus
`_outer/`. `_inner/` reaches the user only inside the installer payload, which is why it is staged
but not zipped; `_outer/` is the mirror case — zipped but never staged.

`_both/` currently holds `license.txt` (the project notice, also used as the installer's
`MUI_PAGE_LICENSE`) and `license.original.txt` (the stock TeleGrafix EULA). Filenames in the overlays
are shipped verbatim — there is no rename map, so name the source file what it should ship as.

⚠ **`FONTS/RIPscrip.maf` is GENERATED, not copied.** `stage.py` step 2b runs
`_transform/scripts/make_maf.py`, which rebuilds the MicroANSI container with an added
**1280×960** resolution (the 640×480 set pixel-doubled — exact and lossless for 1bpp). It is the
only payload file that is not byte-exact from `_original/`. Required by the whitelist patch above;
see [`fonts.md`](fonts.md).

## The shipped payload is portable — `./run/stage` -> `temp/staged/`

There is **one** payload. `./run/stage` produces it and it is already the ready-to-run form: the
folder runs from anywhere, survives being moved, and writes nothing outside itself. (Until
2026-09-07 a second script, `./run/portable`, post-processed `temp/staged/` into a second tree;
its three outputs now live in `_transform/_inner/` and the two trees were byte-identical, so it
was removed.)

What makes it portable, and where each piece comes from:

1. **`_transform/_inner/RIPtel.ini`** — ships the spelling the EXE *writes*. The stock
   `RIPTEL.INI` is in `stage.py`'s `SKIP` and never copied: the EXE uses both spellings
   internally, which is one file on Windows but two rival files on a case-sensitive filesystem,
   and the app reads whichever matches exactly (see the filename-case trap).
2. **`_transform/_inner/RIPSCRIP.INI`** — overrides the stock template.
3. **`_transform/_inner/INSTALL.txt`** — added by the overlay.

Both INIs ship with the **location keys stripped** — `[setup] Path`, `DownloadDir`, `UploadDir`
and `[PATHS] DLLPATH`. There is deliberately **no `{INSTALLDIR}` substitution**; the point is that
no shipped file names a directory at all.

⚠ **Do not "helpfully" put those keys back.** An explicit key BEATS the runtime default, so a
packaged `Path=C:\RIPtel` re-pins the install: moving the folder then fails with
*"Can't open help file MESSAGES.HLP"*. Measured — that is exactly how it failed at
`C:\Apps\RIPtel31`. `stage.py` step 6 asserts on a surviving location key, a leftover
`{INSTALLDIR}` token, a shipped `RIPTEL.INI`, and the three `_inner/` files being present, so none
of this can regress silently.

⚠ `_transform/_outer/` is **not** in `temp/staged/`, by design — it ships beside the installer and
is never installed.

Verified end-to-end: fresh Win7 prefix, unzipped to `C:\RIPtel`, nothing seeded into `%WINDIR%` —
launches straight to the menu at 1280×998, render pixel-identical to the baseline, `%WINDIR%`
still empty afterwards, no `VirtualStore` copy, and the app writes `DownloadDir`/`UploadDir` =
`<user>\Downloads\` into its own folder. A completely bare install (zero INI files, arbitrary
path) also starts and reaches "(No Connection)" — with the caveat that `ScreenDisplay` then
auto-derives mode 3 and the window opens ~313×308 (stock behaviour; the shipped INI sets 0).

## Build + test (Wine)

The normal loop is three commands (see Bootstrapping above for first-time setup):

```
./run/stage                                  # _original/files/ -> temp/staged/
./run/wine-up telnet://vert.synchro.net      # sync changed EXE/DLL into the prefix, launch
./run/lib/wine/kill.sh                       # stop
```

`wine-up` copies `RIPTEL.EXE` / `Ripscrip.dll` over the installed payload (`$APPDIR` in
`run/lib/wine/env.sh`) when they differ, so binary-only iteration needs no prefix rebuild. Any
other payload change (INIs, overlays, fonts) needs `./run/wine-up --fresh`, which wipes the
prefix.
- ⚠ **Do NOT seed INIs into `%WINDIR%`** — that instruction was for the pre-portable build and is
  now wrong. The payload ships `RIPtel.ini` / `RIPSCRIP.INI` beside `RIPTEL.EXE` and the patched
  profile wrappers resolve them there; `{INSTALLDIR}` no longer exists (`stage.py` asserts its
  absence). Just copy `temp/staged/` into the app dir. Verified again 2026-09-30: after a run the
  app had written its own `RIPtel.ini` next to the EXE and `%WINDIR%` held no RIPtel/RIPscrip INI.
- Prefer the `telnet://host` launch arg over typing (shared-display keystrokes collide).
- Headless-test caveats: `xdotool`/`wmctrl`/`Xephyr` **are** installed as of 2026-09-30 (the apt
  line under Bootstrapping) — older notes saying otherwise are stale.
  `import -window` does NOT capture the OS mouse cursor. XResizeWindow
  triggers wine WM_KILLFOCUS (destroys the OS caret; unrecoverable synthetically) and does
  NOT go through the modal resize loop (so WM_ENTERSIZEMOVE/EXITSIZEMOVE-based behavior and
  real maximize must be verified by a human).

### Test harnesses — what to rebuild, and the traps

The **Wine harness is now checked in** as `run/wine-up` + `run/lib/wine/*` (see Bootstrapping) — those are durable and
should be edited, not re-invented. Everything else below still lives in the session scratch dir and
is **disposable**; what is worth keeping is the inventory and the gotchas. Rebuild as needed.

| Helper | What it does |
|---|---|
| `run/wine-up [--fresh] [telnet://host]` | **checked in.** setup/stage/prefix only if missing, sync changed EXE/DLL, kill any running instance, launch |
| `run/lib/wine/setup.sh` | **checked in.** install the pinned runner; idempotent |
| `run/lib/wine/run.sh [telnet://host]` | **checked in.** launch on `$RIPTEL_DISPLAY` (default `:0`); prefer the URL arg over typing |
| `run/lib/wine/kill.sh` | **checked in.** `wineserver -k` per prefix — see the trap below |
| `run/lib/wine/shot.sh [out.png]` | **checked in.** list windows / capture via python-xlib+pillow |
| `run/lib/wine/prefix.sh [payload]` | **checked in.** clean Win7 prefix at 192 DPI, `ctl3d32` deleted from `system32`+`syswow64`, payload into `%LocalAppData%\Programs\RIPtel`. **No INI seeding** — the payload is portable (see Build + test) |
| ~~`shot.sh`~~ | superseded by `run/lib/wine/shot.sh`. Look the window id up **each time** — it changes per run, and Wine's WM_CLASS is `steam_proton`, so match on the window NAME |
| `xin.py` | XTEST input (`move/click/press/release/key/type/find/activate/resize`), needs `python-xlib` |
| `sweep.py <winid>` | XTEST-sweeps the pointer across canvas + menu bar and logs every distinct **mouse cursor** the X server displays (size, hotspot, pixel md5) via XFixes `get_cursor_image` — the only way to measure the OS cursor, which `import` cannot capture reliably. Hotspots identify the exact RT_CURSOR resource |
| `peimp.py` | PE import/section parser (`imports()`, `r2r()`) — enumerate IAT addresses and count `ff15` call sites per API |
| `tnsniff.py` | local listener that logs telnet negotiation |
| `tnproxy.py` | transparent proxy to a real BBS logging IAC both ways — this is what found the SEND-LOCATION bug |
| `tnrows.py` / `tnpos.py` | row-count / cursor-addressing probes |
| `tnrip.py` / `tnmode.py` | row counts across RIP reset phases / per text mode. **Prefer `tnmode.py`** — it implements the wire framing correctly |
| `tnripver.py <port>` | probes `ESC[!` / `ESC[<n>!` and dumps the raw RIPscrip version reply |
| `tncolors.py <port>` | probes `$COLORS$` and `<<IF>>` branches via RIP_QUERY mode 0; found the 32-bit overflow |
| `tnpal2.py` / `tnpal3.py` / `tnbmppal.py` | palette behaviour — see `research/color-palettes.md` |
| `tnimg.py` / `tnimg2.py` / `tnimg3.py` | image loading across stage sizes, colour depths, formats — see `research/image-loading.md` |
| `tnjpegpal.py` | proves the JPEG path resolves against the *live* palette (with 8-bpp/24-bit BMP controls) |
| `tnstock2.py` | the image-loading headlines re-run on stock binaries |
| `imgcmp.py <shotdir>` | diffs a screenshot against a reference the harness scales itself (nearest-neighbour); this is what proved the client's stretch is exact |

Traps, each of which cost real time:

- ⚠ **Never `pkill -f RIPTEL.EXE`.** The `-f` matches the *agent harness's own* command line and
  kills the session shell. Use `wineserver -k` with `WINEPREFIX` set.
  ⚠ The same trap applies to **any** `pkill -f` in this repo's workflow — `pkill -f "Xephyr :2"`
  killed the session shell too. Kill by PID from `pgrep -x`, or use `wineserver -k`.
- ⚠ **Synthetic mouse input does NOT reach the RIP engine.** XTEST moves the pointer (verified with
  `query_pointer` — the position really changes) but the engine never reacts: a hover over a menu
  button renders a **pixel-identical** frame, so there is no rollover hint and clicks do nothing.
  ⚠ **Corrected 2026-09-07: keyboard XTEST does NOT work either.** An earlier version of this
  note claimed it did (Alt+Enter, dialog Return). Re-measured against the shipped build: with X
  input focus **confirmed on the app window** (`get_input_focus` returns it, after both
  `set_input_focus` and an EWMH `_NET_ACTIVE_WINDOW` message), synthetic keys produce **zero**
  pixel change and zero effect --
  menu activation (Alt+F), the `Alt+I` accelerator (command 13, Open RIPscrip file), and the
  documented **Alt+Enter full-screen control all do nothing** (window stays 1280x998).
  So the app cannot be driven synthetically at all -- not mouse, not keyboard, not menus, not
  accelerators. Drive the EWMH route for maximise/restore (see the CLAUDE.md note) and hand
  everything else to a human.
  ⚠⚠ **This invalidates a whole class of "test" — beware.** A harness that opens files this way
  reports success while doing nothing: the app stays alive because nothing happened, and a
  screenshot shows whatever the human last loaded. Always assert that the action *changed
  something* (diff two frames, check a window geometry) before reading any result from it.
  Consequence: anything needing in-scene interaction — Demos navigation, button/port-capture paths, the transition wipes — **cannot be
  driven from this harness** and has to be handed to a human. Do not read "nothing happened" as
  evidence about the code; check whether the input arrived at all first.
- ⚠ **Small-screen / fallback-window testing: use a nested X server.** `Xephyr :2 -screen 1024x768`
  on `:1`, then launch wine with `DISPLAY=:2`. This is what exposed the 0.625× init-scale bug,
  because `create_stub` only takes its 800×600 fallback when 1280×960 + chrome does not fit. Kill
  it by PID afterwards (see the `pkill -f` trap above).
- ⚠ **INI filename case (Wine/Linux only).** RIPTEL.EXE uses **both** `RIPtel.ini` (0x43ea54, the
  spelling it writes) and `RIPTEL.INI` (0x43f358). On Windows that is one file; on a case-sensitive
  filesystem two rival files can exist and the app reads whichever matches exactly. Seeding
  `RIPTEL.INI` while a previous run had already written `RIPtel.ini` gave a stale
  `ScreenDisplay=3` / `ShowTips=1` and a 313×308 black-canvas window that looked like a rendering
  bug. Ship/seed exactly one file, named `RIPtel.ini`.
- ⚠ **The client defers its telnet reply by ~one input event** — probe *n*'s answer arrives in
  probe *n+1*'s read window, so the first probe after connect looks dropped. Drain across probes
  and shift by one, or send one probe per connection. A fixed read window per probe makes a
  perfectly consistent mapping look scrambled.
- ⚠ **A modal error dialog blocks the engine and looks like silence.** `<<IF "literal"<"x">>`
  (literal on the left) raises *"Invalid variable name in IF pre-processor expression"* and every
  probe after it returns nothing. If replies stop dead mid-run, look at the screen before blaming
  timing — I misread exactly this as reply lag.
- ⚠ **Wire framing** for RIP scenes silently no-ops commands when wrong — see the framing rules in
  Terminal text geometry below.
- ⚠ **Establish the canvas rectangle per-run; never hard-code it.** The canvas is 1280×960
  device px, but its **top offset depends on the Windows DPI setting and the menu-bar height
  that results** — it is *not* a constant. It happened to be `y=37` at the 192 DPI this prefix
  uses; at 96 DPI or any other setting it will differ. Derive it each run by best-match search:
  slide the reference over candidate offsets and take the one that maximises exact-pixel count.
  A wrong origin turned a genuinely 100.0 %-exact render into "83 % exact, max delta 255" and
  would have supported a completely wrong conclusion.
- ⚠ **`import -window` captures the mouse cursor if it is over the window.** It shows up as a
  small block of differing pixels in the top-left corner and nothing else. Before explaining a
  few hundred stray pixels, check the difference bounding box — if it is ~16×38 at the origin,
  that is the pointer, not the engine.
- ⚠ **Measuring the mouse cursor needs real XTEST motion, not a warp, and the window focused.**
  `XWarpPointer` alone does not make the engine call SetCursor, so the probe reads whatever X
  inherited (the desktop theme cursor, e.g. 30×30) and the app looks like it sets nothing at all.
  Drive a sequence of `fake_input(MotionNotify)` steps across the canvas instead, and sample after
  each — the arrow/pointer only swap when the pointer actually crosses a RIP mouse field. Sampling
  once right after launch is also unreliable: the startup/wait cursor is still up for a second or two.
- ⚠ **Disable the TTY text window before any pixel comparison:** all-zero RIP_TEXT_WINDOW, the
  form 7 shipped `.RIP` files use. Otherwise the blinking text caret sits on the canvas and makes
  otherwise-identical renders differ. **When inlining it in a stream that also carries ANSI/text,
  introduce with SOH and terminate with `|#|#|#`** so the command cannot bleed into the text:
  `\x01|w0000000000|#|#|#\r`. The bare `!|`-at-line-start form is only safe in a pure-RIP stream.
- ⚠ **Stock binaries show the registration nag before they will connect. Dismiss it with
  Cancel / Escape — NOT Enter.** Enter takes the default button, which is *Register*.
- **House rule (maintainer's request): never leave a connected BBS window open.** Kill the app as
  soon as a test finishes. Use the local harnesses where possible and only hit a real BBS
  (`vert.synchro.net`) when the test genuinely needs one.

## Design decisions

- RIP virtual res = 640×480; engine native/max stage = **1280×960** (demo ICONS/*.RIP are
  1280×960; consts `0x500`/`0x3c0` at 0x10008eb2/0x10008ec3). Engine scales any content res
  to the 4:3 stage.
- Chose "pin the stage at 1280×960 + StretchBlt present to the window" over "render at window
  size" — keeps crispness, avoids losing live content on canvas realloc.
- Downscale = HALFTONE (crisp). Upscale = **also a single HALFTONE StretchBlt straight from the
  1280×960 canvas** (`SUPERSAMPLE = False`, the default). The nearest-2×/3× intermediate
  (up to 3840×2880, ~44 MB) is still implemented behind that flag but is unreachable by default:
  it costs up to 11 Mpx of extra traffic *per repaint* and buys little, because a full-screen 4:3
  dest is only a ~1.45× upscale (1280 → ~1857) — the ratio supersampling helps least at.
  Measured at 3440×1393 full screen, 5× `ICONS/MENU.FN` render, median send→stable-frame:
  **supersampled 4.296 s vs direct 3.468 s (−0.828 s, 19.3 % faster)**; only the 2× intermediate
  was active there (3× engages above 2560 dest width), and that is whole-render time (parse +
  draw + present), so the present-only share of the saving is much larger. Flip `SUPERSAMPLE` back
  to True if upscale quality is ever reported as a problem on a 4K/5K display, where the 3× path
  engages and the gap widens.
- The engine has 6 canvas→window blit paths (all use the window DC at instance+0x6a): the
  WM_PAINT present + 5 incremental. The present became a StretchBlt; the 5 incremental were
  redirected to InvalidateRect(whole window) so everything presents through the one scaled path.

---

## Patch reference — RIPTEL.EXE  (`_transform/scripts/patch_riptel.py`; .text VMA→file = VMA−0xC00)

Cracks & cosmetics:
- `isRegistered()`@0x40448a → always 1: NOP the 4 reject branches 0x404492/0x40449a/0x4044a2/0x4044b4 (`74 xx`→`90 90`). Removes registration AND the 60-day bomb (expiry is gated behind isReg at 33 sites).
- `evalDays()`@0x404689 → `mov eax,0x3c; ret` (belt-and-suspenders).
- Registered name: embed `"RIPtel User\0"`@0x447ca8 (over dead "Unregistered evaluation edition"); About @0x40a1c3 `74 1c`→`eb 1c`, name ptr @0x40a1e1 →0x447ca8.
- High-res perf nag: @0x409e07 `7c 4b`→`eb 4b`.
- DS_CENTER OR'd into 15 dialog templates (.rsrc walk).

Help & web hand-off (2026-10-06; all in `.patch`, strings at +0x1060..+0x1300):
- `shell_open(str)` cdecl → `ShellExecuteA(mainwnd 0x44f55c, "open", str, 0, 0, SW_SHOWNORMAL)`;
  shell32 is not imported, so resolved per call via LoadLibraryA (IAT 0x45b680) + GetProcAddress
  (0x45b72c). Returns the ShellExecute result (>32 = ok) or 0.
- `web_open`: `web_launch(engine, url)`@0x419c3d → `jmp`. Reached from File > Web (0x419e47, after
  the URL prompt; URL also saved as `[history] LastWebURL`) **and** registered with the engine as
  callback 0x47 @0x40915a (host-sent URLs). Stock read `[setup] WebBrowser` (global 0x44f8c8) and
  ran `"<exe>" url` through the launcher 0x4199ba (CreateProcessA@0x419a53 / WinExec@0x419aa0).
  Prepends `http://` unless the input starts with a scheme (2+ letters, `:`, non-digit — so
  `host:8080` and `C:\` get the prefix). Failure: timed status box 0x418b1a(hwnd, text, 2000) and
  clears 0x43da4c (the "launched from web" flag the stock failure paths clear). FTP launcher
  (0x419b33, `[setup] FtpClient`) untouched.
- `help_open`: all 51 `call [WinHelpA]` (IAT 0x45b8b0) → `call help_open; nop` (same stdcall
  shape). Includes the system-menu `TGMENU_HELP(n)` handler @0x406d95 (DEF files, e.g.
  `TELQUEST.DEF CMD1=TGMENU_HELP(1045)`) → `WinHelp(HELP_CONTEXT, n)`@0x406e31. Ignores the
  passed file; opens `riptel.help.html` beside the EXE (GetModuleFileNameA 0x45b71c).
  HELP_QUIT → no-op; HELP_CONTEXT n → `#ctx-n`; HELP_KEY/PARTIALKEY → `#search[?q=word]`; else
  no fragment. **ShellExecute on a file path drops `#fragment`** (Windows and Wine), so with a
  fragment it writes `riptel.help.goto.html` (meta refresh + `location.replace`) beside the EXE
  and opens that. Frame kept < 4 KB (no stack probe).
- Help > "How to use help" (id 16, HELP_HELPONHELP @0x407cf8) cut from both RT_MENU templates;
  the rest of each template is shifted down and the data-entry size reduced.
- Wine: `.html`/`http` → `winebrowser.exe "%1"` → `xdg-open`; verified in the prefix.

**Negative findings — verified ABSENT, do not go looking again:**
- **No self-integrity / checksum test** anywhere in RIPTEL.EXE. The patched binary is never
  validated against itself, which is why in-place `.data` and `.text` edits just work.
- **No second date check inside Ripscrip.dll.** The 60-day expiry lives entirely in the EXE and is
  gated behind `isRegistered()`, so forcing that predicate to 1 kills it outright — there is no
  independent time bomb in the engine to find.
- **The startup License/EULA modal is NOT an eval nag.** It is first-run-only, gated by a saved
  acceptance flag in the INI rather than by registration, so it is left in place deliberately
  (see `install-findings.md` §11.3). The eval "days remaining / expired" dialogs are all downstream
  of `isRegistered()` and never fire.

Injected `.patch` section @ VMA **0x495000** (RVA 0x95000, chars 0x60000020):
- `create_stub` — prepended **DPI-aware injection** (`GetModuleHandleA("user32.dll")`@0x45b670 → `GetProcAddress("SetProcessDPIAware")`@0x45b72c → call), then window sizing (content 1280×960, fallback 800×600) / centering / style (WS_OVERLAPPEDWINDOW 0x00CF0000). Strings at section **+0xF00** "user32.dll", **+0xF20** "SetProcessDPIAware".
- `wndproc_hook` — dispatch on msg:
  - WM_ENTERSIZEMOVE(0x231) → set shared flag `[0x100a1814]=1` (DLL global; see below).
  - WM_EXITSIZEMOVE(0x232) → clear flag, `snap43`, `InvalidateRect`(0x45b9ec).
  - WM_SYSKEYDOWN(0x104) + VK_RETURN(0x0D), non-repeat → **Alt+Enter fullscreen toggle** via ShowWindow(0x45b91c) SW_MAXIMIZE(3)/SW_RESTORE(9) based on GetWindowLongA(0x45b9a0)&WS_MAXIMIZE(0x01000000).
  - WM_SIZE(5) → if resizing-flag set, pass to orig; else `snap43` (4:3 client snap).
  - mouse 0x200–0x209 → remap window→1280×960 stage (letterbox-aware).
  - else → jmp orig wndproc 0x407345.
  - `snap43` subroutine: GetClientRect(0x45b908)/GetWindowRect(0x45b8f8)/MoveWindow(0x45b94c) to make the CLIENT exactly 4:3, **width-driven but screen-bounded**:
    - Returns immediately when `GetWindowLongA(hwnd, GWL_STYLE) & WS_MAXIMIZE`. A maximized window
      must keep the size the WM gave it — the DLL's present already pillarboxes any aspect. Without
      this guard, maximize ran the width-driven snap and produced a client `3440*3/4 = 2580` px tall
      on a 1440 px screen: **the "full screen hides content behind the bottom bar" bug** (TODO ~L93).
      It was the app, not Wine or the WM. Measured: pre-fix Alt+Enter → window `3440×1393` at y=85
      (bottom 1478 on a 1440 screen); post-fix → `3440×1275`, the WM's own maximized geometry.
    - The height cap is the work area **below the window's own top**:
      `SystemParametersInfoA(SPI_GETWORKAREA=0x30)` → `wa.bottom - wr.top`, floored at 240 px.
      When it clamps, the WIDTH is derived from that height (`client_w = client_h*4/3`) instead —
      so widening by the frame can never push the bottom off the screen.
      ⚠ `SM_CYFULLSCREEN` and `SM_CYMAXIMIZED` were both tried first and are both **wrong** here:
      they are heights measured from y=0, so a window at y=250 still ended ~100–200 px past the
      screen bottom, and `SM_CYMAXIMIZED` additionally includes the off-screen maximized frame.
    - `SystemParametersInfoA` is **not in the IAT**, and the `.patch` section is READ|EXECUTE (not
      writable) so a resolved pointer cannot be cached. It is resolved per call via
      GetModuleHandleA(0x45b670)+GetProcAddress(0x45b72c) using the `SystemParametersInfoA` string
      at `BASE+0xF60`; that costs nothing because `snap43` only runs on resize *release* /
      restore / programmatic sizing, never per frame. Falls back to `GetSystemMetrics(SM_CYSCREEN)`.
    - Skips the `MoveWindow` entirely when both dimensions are already within 2 px. This replaced
      the old `|cw*3 - ch*4| < 8` early-out, which could not see the clamp (a window already 4:3
      but taller than the screen would never be corrected). It also bounds the reentrancy:
      MoveWindow → WM_SIZE → `snap43`, which converges in at most one extra 1 px step.
    - Best-effort Y pull-up (`y = min(wr.top, wa.bottom - newH)`, floored at 0) is also applied, but
      ⚠ **do not rely on it** — the WM on the test display (`:1`) ignores app-initiated position
      changes, which is why the height cap is made relative to `wr.top` rather than to y=0.
- `build_ini` + three profile-API wrappers — **INIs resolve next to RIPTEL.EXE, not `%WINDIR%`.**
  Both binaries call `GetPrivateProfileStringA`/`IntA`/`WritePrivateProfileStringA` with the bare
  names `RIPtel.ini` (0x43ea54) / `RIPTEL.INI` (0x43f358) / `RIPSCRIP.INI` (0x43f46c, and one in
  the DLL); Windows resolves any non-full-path name to `%WINDIR%` (install-findings.md §7.1).
  `build_ini(dst, src)` returns `<dir of GetModuleFileNameA(NULL)>\<src>`, passing through
  NULL/empty, `\…` and `X:…` unchanged; each wrapper rewrites the **last** argument
  (`lpFileName` in all three signatures) and calls the real API through the untouched IAT, with
  the matching stdcall `ret` (16/24/16). `GetModuleFileNameA(NULL, …)` reports the **EXE's** path
  even from inside the DLL, so both binaries anchor to the same directory. Stateless — the path is
  built in the caller's frame, so both `.patch` sections stay as they were.
  EXE IATs: GetPrivateProfileIntA 0x45b678, GetPrivateProfileStringA 0x45b694,
  WritePrivateProfileStringA 0x45b6a4, GetModuleFileNameA 0x45b71c (9 / 13 / 19 call sites).
  DLL IATs: 0x10096500, 0x10096508, 0x100964f8, GetModuleFileNameA 0x10096540 (1 / 3 / 1).
  - ⚠ **The redirect is a byte-pattern scan and MUST be bounded to `.text`.** Unbounded it also
    matches the `call dword ptr [<iat>]` *inside the wrappers being injected into `.patch`* and
    turns each wrapper's call to the real API into a call to itself — infinite recursion at the
    first settings read. The tell is the site count coming out one high per API (10/14/20).
  - ⚠ **Not every site is `call dword ptr [iat]`.** The Tools-config writer caches the pointer
    (`mov esi, [0x45b6a4]` @0x419f97) and does `call esi` for every key of all ten `[toolN]`
    sections; patched separately as `mov esi, imm32` (`8b 35` → `be`, 6→5 bytes + NOP). Symptom
    when missed: a stray `%WINDIR%\RIPtel.ini` holding *only* `[tool0]..[tool9]`.
- **Default `[setup] Path` / `DownloadDir` / `UploadDir`, and `[PATHS] DLLPATH`.** All four are
  plain `push <ptr>` `lpDefault` arguments, so repointing them at runtime buffers is a 4-byte
  immediate swap each. Stock values are 1997 relics: `Path` and `DLLPATH` both `"C:\RIPSCRIP"`,
  `DownloadDir` `"RECEIVE"`, `UploadDir` `"SEND"`.
  | site | what | now points at |
  |---|---|---|
  | EXE 0x408de1 | lpDefault of the GetPrivateProfileStringA @0x408df0 ("setup","Path",…) | `EXEDIR_BUF` |
  | EXE 0x40dc35 / 0x40dc4e | lpDefault args of read helper 0x40da3a(key, buf, default, size) | `DLDIR_BUF` |
  | DLL 0x1000591f / 0x10005ac3 | lpDefault of the GetPrivateProfileStringA @0x1000592e / 0x10005ad2 | `G_EXEDIR` |
  - ⚠ **Only the READ sites.** For DownloadDir/UploadDir, 0x40dd9d and 0x40de43 are the *writer*
    (0x40da5e) and 0x40e912 is settings-table registration (0x40eb63); repointing those would
    corrupt saved values. Note 0x408de6 is the *key* push — the default is the one before it.
  - **Buffers.** EXE: `EXEDIR_BUF` 0x446000 and `DLDIR_BUF` 0x446200, carved from the dead EULA
    slack in `.data` (chars 0xC0000040, writable) that patch 3b already zero-fills — the new
    licence text ends well before 0x440600 and the original terminator is at 0x447c51, so ~30 KB
    there is guaranteed-zero and unreferenced. DLL: `G_EXEDIR` at `SECT_VA+0x8a0` (its `.patch`
    section is already RWX); blob padded 0x8a0 → 0x9c0.
  - **Filling them: `ensure_dirs` (EXE) / `ensure_exedir` (DLL), called from `build_ini`.** That
    ordering is the entire point. The app reads its settings at 0x40947d → 0x408dca **before it
    creates the main window**, so `create_stub` is far too late to prepare these. A profile-API
    wrapper, by contrast, always runs before the real API can dereference `lpDefault`, so the
    buffers are guaranteed populated by the time a missing key falls back to them — no assumption
    about startup order at all. Buffers start zeroed, so byte 0 doubles as the "filled yet?" flag;
    a failed `GetModuleFileNameA` simply retries next call.
  - `DLDIR_BUF` = `%USERPROFILE%\Downloads` via `GetEnvironmentVariableA` (not imported — resolved
    through GetModuleHandleA/GetProcAddress on kernel32), then `CreateDirectoryA` to be sure it
    exists; falls back to `EXEDIR_BUF`. ⚠ This is the conventional location, not a
    `SHGetKnownFolderPath(FOLDERID_Downloads)` lookup, so a *relocated* Downloads folder is not
    followed.
  - ⚠ **The shipped INI must NOT set these keys.** An explicit value beats the default, so a
    packaged `Path=C:\RIPtel` re-pins the install and moving the folder brings back
    *"Can't open help file MESSAGES.HLP"*. `temp/staged/`'s INIs deliberately omit `Path`,
    `DownloadDir`, `UploadDir` and `DLLPATH` for exactly this reason.
  - ⚠ With no INI at all the app still starts, but `ScreenDisplay` defaults to `-1` (auto) and it
    derives mode 3 → a ~313x308 window. Stock behaviour, not caused by these patches; the shipped
    INI carries `ScreenDisplay=0`. Read site: 0x40daae, helper 0x40d9e2(key, default, max).
- `license gate` @0x4099c7 — reads `LicenseViewed` (0x43f54c) via 0x40d9e2; on 0 shows the modal
  0x40a4d2, **exits the app** if declined, else writes the flag via 0x40da05. `jne`→`jmp` at
  0x4099da takes the already-viewed exit unconditionally. Text untouched (see the 3b patch).
- `startup tips` — `cmp [0x44fb88], 0 / je / call 0x41922c` @0x409d5d; `je`→`jmp` at 0x409d64.
  0x44fb88 is the ShowTips global, bound to the `ShowTips` key (0x448d14) by the settings-table
  call at 0x40ea03; the dialog's own checkbox (control 0x66) is at 0x419131/0x4191c5. The app
  rewrites `ShowTips=1` into its INI, which is why the INI alone is not enough.
- `naws_hook` — front-ends the telnet **DO**-option handler: option 31 replies `IAC WILL NAWS` +
  `IAC SB NAWS 0 80 0 25 IAC SE` (12 B built inline, `send` 0x436dec on socket `[0x44b0f4]`), sets
  0x451fc0[31]=1 / 0x452380[31]=0 and posts 0x464 like the handler's own WILL case; any other option
  tail-jumps the original 0x41eb19. Cols/rows must track `patch_ripscrip.py`'s rows[] table.
- `loadcursor_hook` — LoadCursorA wrapper pinning the EXE's cursors to `CURSOR_PX` (32) device px via
  `GetModuleHandleA("user32.dll")`@0x45b670 → `GetProcAddress("LoadImageA")`@0x45b72c → `LoadImageA(hInst,
  name, IMAGE_CURSOR, 32, 32, LR_SHARED)`, falling back to the real LoadCursorA@0x45b940 on any failure.
  String at section **+0xF40** "LoadImageA". Counterpart to `patch_ripscrip.py` stub K — keep `CURSOR_PX`
  in sync. **Stateless by design:** this section is `0x60000020` (READ|EXECUTE, *not* writable), so there
  is nowhere to cache a resolved pointer or a handle; `LR_SHARED` makes the system do both, which also
  avoids leaking a cursor per call. Safe only while the size is a compile-time constant — the shared
  cache is keyed by resource, not size.
- `wndproc_hook` also handles **WM_CREATE** → `SetTimer(hwnd, 0x52495054 'RIPT', FRAME_MS, NULL)` and **WM_TIMER** → if `G_DIRTY` (0x100a182c) is set, clear it and `InvalidateRect(hwnd,NULL,TRUE)`. This is the deferred half of the DLL's `paint_now` throttle: it flushes whenever the message pump IS running. Timers with any other id fall through untouched.
- Redirects: CreateWindowExA call @0x409900 → create_stub; lpfnWndProc operand @0x40989f: 0x407345 → hook;
  DO-handler call @0x41e4ba → naws_hook; the 5 LoadCursorA sites (`ff1540b94500`) 0x41503e, 0x4159aa,
  0x416b14 (IDC_WAIT — the hourglass) and 0x420c0b, 0x420c4e (IDC_ARROW → the `SamplerStatus` /
  `StatusField` WNDCLASSes) → loadcursor_hook. Not observable under Wine (`SM_CXCURSOR` stays 32 there);
  it is real Windows at 192 DPI that would otherwise show a 64×64 hourglass beside 32×32 RIP cursors.
- One-byte fix: SEND-LOCATION subneg queue length @0x41faeb `6a 05`→`6a 20` (see Telnet negotiation).
- Key IATs: GetSystemMetrics 0x45b904, CreateWindowExA 0x45b9ac, GetClientRect 0x45b908, GetWindowRect 0x45b8f8, MoveWindow 0x45b94c, GetWindowLongA 0x45b9a0, ShowWindow 0x45b91c, InvalidateRect 0x45b9ec, GetModuleHandleA 0x45b670, GetProcAddress 0x45b72c. Orig wndproc 0x407345; screen-dim globals 0x43e67c/0x43e680; class-style imm @0x409898 (kept 0x23 = CS_HREDRAW|VREDRAW).

Telnet negotiation (RIPTEL.EXE):
- Parse loop 0x41e3xx reads IAC triplets 3 bytes at a time (recv thunk 0x436e99) and dispatches:
  SB→0x41fd25, WILL→0x41e722, WONT→0x41dcfe, DO→**0x41eb19**, DONT→0x41dab0 (all cdecl `(ctx, opt)`,
  option read as a **signed byte** at `[ebp+0xc]`).
- WILL/DO handlers are jump tables over options 0..0x27: DO idx@0x41ee30 → targets@0x41ee00 (12
  cases); WILL idx@0x41ea46 → targets@0x41ea12 (13 cases). Reusable reply cases inside the DO
  handler: 0x41ebf0 = "reply WILL", 0x41ecf3 = "reply WONT". Both then set 0x451fc0[opt] / 0x452380[opt]
  and `PostMessage(ctx, 0x464, socket, 2)`.
- Subnegotiation *sender* = 0x41f8e5 `(ctx, opt, n)`, its own jump table idx@0x41fd08 →
  targets@0x41fcc8 over `opt-10`. Output is sprintf'd into a 40 B stack buffer then queued with
  0x41bada `(outbuf@0x44b0e0, ptr, len, 0)`. **Option 23 (SEND-LOCATION) queues a hardcoded len 5
  for a 32 B message — the stock truncation bug; patched to 0x20 @0x41faeb.**
- Socket handle global `[0x44b0f4]`; send thunk 0x436dec (WSOCK32 ord 19); "last option" scratch
  word `0x44b0d8`. Option-state arrays: 0x451fc0 (we sent WILL), 0x452380, 0x452528.
- NAWS is **not** implemented in stock RIPtel (option 31 → refuse case); `naws_hook` adds it.

## Terminal text geometry (Ripscrip.dll)

Text coordinates live in a fixed **640×350** virtual space (consts `0x27f`/`0x15d` in
RIP_TEXT_WINDOW 0x10008034) that is mapped onto the display rect — so at the 1280×960 stage a
14 px cell presents as 38.4 px.

| Table | VA | Values (per text mode) |
|---|---|---|
| cell size (byte pairs w,h) | 0x100760b8 | 8×8, 7×8, **8×14**, 7×14, 16×14 |
| cols[] (WORD) | 0x100760c8 | 80, 91, **80**, 91, 40 (unpatched — already matches the spec) |
| rows[] (WORD) | 0x100760d8 | 42→43, 42→43, **24→25**, 24→25, **39 left stock** |

The RIPscrip 3.0 spec's `<size>` table and RIPtel's own MESSAGES.HLP both say
80×43 / 91×43 / 80×25 / 91×25 / 40×25, i.e. every stock `rows[]` entry is one short — the
classic "reserve the bottom line for the RIPscrip 1.x status bar" that this build never draws.
**Mode 4 is left at its stock 39**, and measurement shows the choice is inert: the engine
**clamps mode 4 to a maximum of 25 rows** (14 px cell in the 350-line text space, 350/14 = 25 —
i.e. the spec's 40×25). Over the wire, `!|w…14` asking for 39 rows yields 25, asking for 25
yields 25, asking for 10 yields 10. So `rows[4]` = 39 and = 25 behave identically;
`patch_ripscrip.py` asserts it stays 39.

⚠ **When testing text modes, measure character WIDTH, not row pitch.** Modes 2 (8×14) and
4 (16×14) share a cell height, so both give a 38 px row pitch at the 1280×960 stage; only the
glyph pitch distinguishes them (~16 px vs ~32 px).

### Wire framing for RIP test scenes

Getting this wrong silently no-ops commands and produces false negatives:

> **Easiest fix: use the SOH introducer and the framing problem goes away.** `\x01|` (SOH,
> Ctrl-A) and `\x02|` (STX) **replace the `!`** and are accepted **anywhere in the stream** —
> not just at line start (`1.1-protocol-and-command-hierarchy.md:90`, ripper.c:18196-18197).
> They exist so BBSes can start a sequence mid-line while users, whose control characters get
> stripped, cannot. For a test harness that means no CRLF framing, no CSI reset, and no
> dependence on whether the previous scene terminated cleanly. The shipped corpus uses this as
> a scene-start convention: **111 of 116 files open their first command line with SOH + `|`**,
> then switch to `!|`; in `ICONS/`, 76 files begin `\x01|!` and 4 begin `\x01|*`.
> The rules below apply to the `!|` introducer, which is what the existing harnesses use.

- open a RIP line only at the **beginning of a line**. Precisely (spec 1.1 "Introducers"): the
  previously emitted byte must be NUL, CR, LF or VT, **or the text cursor must already be at
  column 1** — an ANSI clear/home sequence works only because it leaves the cursor there, so it
  is the cursor position that matters, not the "reset";
- close each scene with `|#|#|#` (RIP_NO_MORE ×3, per spec, for noise immunity) then **CRLF**
  before any plain ANSI/text;
- send each scene as its own write, with a pause;
- after `!|*` re-send the prologue `!|J10|n2000|M08|fZKQO` before any command taking coordinate
  arguments — the reset restores default base math / coordinate size, so MegaNum args are
  otherwise misparsed. (`ICONS/TELPORT.FN` does exactly this after BLUEFADE, with a comment.)
  Commands may share one line: `!|J10|n2000|M08|fZKQO|w…`.

**Row-count test recipe** (the maintainer's, and what `tnmode.py` automates): ANSI clear
(`ESC[2J ESC[H`) → RIP reset (`\r\n!|*|#|#|#\r\n`) → prologue → set the text mode
(`!|w<x0><y0><x1><y1><wrap><size>`, MegaNum base-36 args) → `|#|#|#` + CRLF → ANSI clear → paint
rows with absolute cursor addressing (`ESC[<row>;1H`) and count what actually lands. The
alternative, if a wire harness is inconvenient, is dropping a `.RIP` file into the runtime's
`ICONS\` and loading it from the menu.

0x10008577 builds the default text window as `SetRect(0,0,cols[m]-1,rows[m]-1)` and calls
RIP_TEXT_WINDOW 0x10008034, which stores **cols at record+0x24 and rows at record+0x25** of the
per-window 0xF1-byte record (`[[inst+0x12]] + 0xF1*[inst+0x12].a`); +0x2a/+0x2c/+0x2d are cursor
column and the scroll-region top/bottom. Row-count getter = 0x10009c8d `(inst, window=-1)`.

RIPtel runs **mode 2** (8×14, 80 cols). 24×14 = 336 of the 350 lines: the stock tables reserve the
bottom text line for the RIPscrip 1.x in-canvas status bar, which this version never draws — hence
the wasted row. 25×14 = 350 fills it exactly. Patched in `patch_ripscrip.py` ("text rows 24->25"),
together with the ANSI **DECSTBM** (`ESC[r`) no-parameter default bottom margin — three hardcoded
`movw $0x18,-2(%ebp)` at 0x100370ab/0x100370bc/0x100370d3 in the CSI handler 0x10037067, capped to
the live row count immediately after, so 25 just means "whole window" again.

## Embedded license / EULA text (RIPTEL.EXE) — for replacing the License modal

The text shown by the License modal (`TGMENU_LICENSE`) is **one NUL-terminated C string** in
`.data`, not a resource and not length-prefixed. It is a combined block:
`"RIPtel Visual Telnet v3.1, a RIPscrip-enabled Telnet Browser\r\nCopyright (c) 1997…"` +
contact info + `DISCLAIMER` + the full EULA (sections 1–18 + Exhibit A (a)–(l)).

| Item | Value |
|---|---|
| String start | file **0x3d7b4** → VMA **0x43ffb4** |
| String end (NUL) | file **0x45451** |
| Length | **31,901 bytes** (incl. header; the `DISCLAIMER…` EULA proper starts at file 0x3d99c / VMA 0x44019c) |
| Referenced by | a **single pointer** in `.data` at file **0x4545c** (VMA **0x447c5c**), value `0x43ffb4` |
| Encoding | pure 7-bit ASCII (⇒ identical as ASCII / UTF-8 / CP1252), **CRLF** line endings |
| Reads until | the NUL (C string); nothing hardcodes the length |

**Capture:** `_original/LICENSE.TXT` (the original TeleGrafix EULA © 1997 TeleGrafix
Communications Inc.), kept as the record of the stock license. It is the EULA proper
(`DISCLAIMER` … Exhibit A), i.e. from file 0x3d99c — it does **not** include the leading
title/copyright/contact header (0x3d7b4–0x3d99c) that shares the same C string. The repo copy
is stored **LF-terminated**, with **one line per paragraph** (same paragraph structure as the
binary, just LF instead of CRLF). Only the line endings differ from the embedded string.

### Replacing it
- **Shorter — in place (simplest).** Overwrite from file 0x3d7b4 with the new text + a `\0`; the
  modal stops at the NUL. **Zero the slack** from the new NUL up to 0x45451 so the old EULA
  doesn't linger. No pointer edit, no offset shifts, file size unchanged.
- **Longer / any length — relocate + repoint.** Put the new string in the appended `.patch`
  section (VMA 0x495000) and change the single pointer at file 0x4545c (VMA 0x447c5c) to the new
  VMA. Same repoint pattern as the About-name string (§ Cracks & cosmetics).
- **Do NOT grow in place:** only ~11 bytes of slack sit between the NUL (0x45451) and the pointer
  table at 0x4545c — writing past 0x45451 corrupts `.data`.

### ⚠ Line-ending requirement for any future replacement
`_original/LICENSE.TXT` is **LF**; the modal is a Windows control and expects **CRLF**. Any
replacement (this file, or an LF-authored notice) must be **converted LF→CRLF, then
NUL-terminated**, kept **7-bit ASCII** (equivalently CP1252) — **no BOM**. In the patcher, do it
in Python (not sed, which mishandles this):

```python
blob = text.replace('\r\n','\n').replace('\n','\r\n').encode('ascii') + b'\x00'
```

The current `LICENSE.TXT` keeps one line per paragraph, so no unwrapping is needed — only the
LF→CRLF conversion above. (If you ever hard-wrap it for readability, you must also unwrap the
soft breaks first — join adjacent non-blank lines, keeping blank lines as paragraph separators —
before the CRLF conversion.) Injection target: overwrite at file 0x3d99c (EULA proper) or
0x3d7b4 (incl. header), or relocate + repoint per above.

### Patch artifacts (dialog replacement)
- `_transform/patch/license.old.bin` — the **original** embedded EULA, byte-exact (file
  0x3d99c → NUL, 31,413 B, CRLF, no NUL). Reference / verification blob.
- `_transform/patch/license.new.bin` — the **replacement** dialog text (from
  `_transform/_both/license.txt` = the combined ISC + rights notice), already dialog-ready:
  CRLF, one line per paragraph, 7-bit ASCII, **NUL-terminated**, ~1.3 KB. Fits the original
  slot with room to spare → in-place replacement works; relocate+repoint also fine.
- The `.new.bin` contains **no title/copyright/contact header**. To show only the new notice,
  inject at the full-string start **0x3d7b4** (where the pointer aims) or relocate+repoint; if
  injected at 0x3d99c the original title/copyright/contact lines remain above it.
- `.bin` is LFS-tracked, byte-exact (`.gitattributes`), so no line-ending drift.

## Patch reference — Ripscrip.dll  (`_transform/scripts/patch_ripscrip.py`; STAGE_W,STAGE_H=1280,960)

Injected `.patch` section @ VMA **0x100a1000** (RVA 0xa1000, chars 0xE0000020 RWX — globals written). Stub order: `gcr_hook`, `present_hook`, `inval_hook`, `invp_hook`, `xor_on_canvas`(0x100a11f4), `caret_hook`(0x100a122c), `caret_reset`(0x100a1348), `killfocus_hook`, `my_loadcursor`, `paint_now`.

Section globals (offset from section base 0x100a1000):
- +0x800 interDC, +0x804 interBmp, +0x808 **g_hwnd**, +0x80c caretW, +0x810 caretH,
  +0x814 **G_RESIZING** (=0x100a1814; the EXE writes this directly — DLL loads at its
  preferred base 0x10000000, HARD contract with patch_riptel.py, asserted in the script),
  +0x818 G_LOADIMAGE, +0x81c G_CUR_IDC, +0x820 G_CUR_SIZE, +0x824 G_CUR_HANDLE.
  Strings: +0x830 "user32.dll", +0x840 "LoadImageA". blob padded to +0x860.

Stubs & redirects:
- `gcr_hook` — after GetClientRect at the display-resize site, force display RECT to 0,0,1280,960; capture g_hwnd=[esp+4] early. Redirect GetClientRect@0x10033ad8.
- `gcr_hook` is ALSO used for the **scalable-font sizer** — redirect @0x100410fb (see below).
- `present_hook` — compute 4:3 dest in client; **always PatBlt(BLACKNESS) the whole client first** (fixes 1px letterbox white bar); **canvas edge fix-up** (2×1px BitBlt: col1→col0, row1→row0 — a RIP scene's background fill never paints device row/col 0, leaving the raw white DDB showing as a 1px white line at the top/left of the stage); SetStretchBltMode HALFTONE; StretchBlt canvas→dest. With `SUPERSAMPLE = True` an upscale (dest>1280) goes via a nearest-2×/3× intermediate (interDC/interBmp, up to 3840×2880) instead; **the default is False**, which emits `jmp direct` in place of the `cmp [ebp-28], 1280 / jle direct` test so the intermediate path is never entered. **Skips entirely (`ret 36`) while G_RESIZING set** (deferred resize). Redirect present BitBlt@0x1000456f.
- `inval_hook` — InvalidateRect→NULL rect. Redirect @0x1000544d & 0x10005481.
- `invp_hook` — incremental blit → InvalidateRect(g_hwnd,NULL). Redirect the 5 incremental canvas→window BitBlts @0x100094bf,0x100095b4,0x10013caf,0x100334ca,0x100336e0.
  ✅ **Audited** (2026-08-15) — none is a port↔canvas copy, so the status-line save/restore never
  went through them: 0x100094bf & 0x100095b4 are **window DC → window DC** scrolls (hdcSrc and
  hdcDest are both `[inst+0x6a]`; the canvas is scrolled by the separate BitBlt just above each,
  which is why terminal scrolling still works), 0x10013caf is the canvas→window mirror in helper
  0x10013c69, and 0x100334ca & 0x100336e0 are **window DC → newly created offscreen** content-
  preserve copies in the canvas-realloc path (moot here, since the stage never changes size).
- `xor_on_canvas` — inverts on the canvas DC ([[inst+0x22]]+0x6c) then calls the engine's mirror helper 0x10013c69 (→invalidate→scaled present). Redirect reverse-video/cursor cell block @0x1002c40a (fn 0x1002c3f7; edi=inst,esi=rect).
- `caret_hook` — at the sole SetCaretPos site, scale caret position stage→window (4:3 dest) AND rescale caret SIZE (destroy+recreate a solid caret when the scaled cell size changes; native cell = font-table entry `base=[inst+0x12]+2*movsx[[inst+0x46]+0x35]`, charW `[base+0x4c]`, charH `[base+0x56]`). Redirect SetCaretPos@0x10018cd8 (`ff15c8660910`).
- `caret_reset` — transparent CreateCaret thunk: zero G_CARETW then jmp real CreateCaret, so a WM_SETFOCUS recreate while resized re-scales next SetCaretPos. Redirect the 4 CreateCaret sites 0x100043ca/0x10007ac7/0x10007fe4/0x10008384 (`ff154c660910`).
- `killfocus_hook` — on WM_KILLFOCUS clear the stuck rollover hint: point hover hit-test 0x10004035 at off-field coords (clears every field's highlight+hint) then destroy the caret. Redirect the WM_KILLFOCUS dispatch je @0x10004457 (RIP_ProcessEvent case).
- `paint_now` — **frame throttle.** Called by `inval_hook`/`invp_hook` (which no longer invalidate directly). If ≥ `FRAME_MS` has elapsed since the END of the last present: `InvalidateRect(hwnd,NULL,FALSE)` + **`UpdateWindow`** (synchronous), then re-stamp `G_LASTPAINT`; otherwise just raise `G_DIRTY` and let RIPTEL.EXE's `WM_TIMER` flush it. Globals `G_DIRTY` @+0x82c (absolute-address contract with the EXE, like `G_RESIZING`), `G_TICK` @+0x860, `G_UPDWIN` @+0x864, `G_LASTPAINT` @+0x868; strings "kernel32.dll" @+0x870, "GetTickCount" @+0x880, "UpdateWindow" @+0x890 (neither API is imported, both resolved once via GetModuleHandleA@0x1009659c / GetProcAddress@0x100965ac; any failure degrades to flag-only, never to a crash).
  - **Why it was needed:** the engine repainted once per draw op. Windows would normally coalesce many `InvalidateRect` calls into one `WM_PAINT`, but the DLL **pumps the queue itself** between draw steps (`PeekMessageA` ×2 @IAT 0x100966a8, `DispatchMessageA` ×1 @0x10096694), so coalescing never gets a chance — a 332-step wipe cost ~13 s at full screen, and the main menu ~4.3 s.
  - ⚠ **Must be SYNCHRONOUS.** The corpus paces animation with `$D(1)$` (1/60 s), which per spec "stops everything" — it **blocks the message loop**. A deferred `WM_TIMER` repaint therefore cannot fire during a paced animation: measured 2 distinct frames across 5.34 s (frozen, then one jump). `UpdateWindow` paints without needing the pump.
  - ⚠ **Stamp `G_LASTPAINT` AFTER the paint, not before.** Stamping before means a present that outlasts the interval leaves the next call instantly eligible — the throttle fails open exactly when painting is slow, observed as text appearing "a character at a time".
  - ⚠ **Measuring:** "time until the frame is stable" cannot distinguish *animating* from *frozen then one jump*. Count DISTINCT frames (`scratchpad/wipetime.py`).
- `my_loadcursor` — LoadCursorA wrapper pinning **every** mouse cursor to `CURSOR_PX` (32) device pixels via LoadImageA (resolved through GetProcAddress@0x100965ac / GetModuleHandleA@0x1009659c), cached by (hInst,name,size). Redirect the 6 LoadCursorA sites 0x10006523,0x10034549,0x10034558,0x100345d3,0x1003460f,0x1003467a (`ff1580660910`). Client-arrow set fn: 0x10034635 (via WM_SETCURSOR case 0x100045bd).
  - Considered and **rejected** (maintainer's call): remapping RIP's cursors onto the system set
    (`IDC_ARROW`/`IDC_HAND`) so they would follow the user's Windows theme and cursor-size
    preference. Only ids 1 and 4/10 have plausible system equivalents — the other ~10 are
    centre-hotspot (15,15) crosshair/drag shapes with no `IDC_*` counterpart, and the 1997 artwork
    would be lost. Pinning to 32 px overrides the user's size preference; that is the accepted
    trade-off, noted in `PATCH.md`.
  - ⚠ **It must NOT skip app cursors (`hInst!=0`) — that was the original bug.** `Ripscrip.dll` ships **14 RT_CURSOR resources of its own** (ids 1–14, all authored 32×32): the RIP arrow (id 1, hotspot 9,3), the hand/pointer used over mouse fields (ids 4/10, hotspot 12,2), and ~10 centre-hotspot (15,15) crosshair/drag shapes. Site **0x100345d3** loads them as `LoadCursorA(hInst, id)` — these are the cursors actually seen over the canvas, so an `hInst!=0` early-out missed the entire visible problem while appearing to work.
  - `LoadCursorA` has **no size argument**: it returns the cursor at `SM_CXCURSOR`, which scales with DPI on Wine *and* Windows (32@96, 64@192), stretching the 32×32 artwork 2× at 192 DPI. `LoadImageA`'s `cx`/`cy` are **absolute device pixels** — asking for 32 gives 32 at any DPI. No DPI arithmetic is needed or wanted, and no Wine-vs-native detection: verified byte-identical cursors (XFixes md5) at both 96 and 192 DPI.
  - `LR_SHARED` (0x8000) is required: the RIP cursor flips arrow↔pointer on every mouse-field crossing, which otherwise leaks a handle per flip. It is safe **only** because every request uses the same fixed size — the shared cache is keyed by resource, not size. Any runtime-varying size must drop `LR_SHARED` and `DestroyCursor` on replace instead.
  - Not the app's doing: the `riptel` main window class registers **`hCursor = NULL`** (`xor ebx,ebx` @0x409861, WNDCLASS+24 stored @0x409892, RegisterClassA @0x4098ca in RIPTEL.EXE). With no class cursor the app never resets the cursor on plain mouse-move, so an idle/unfocused window shows whatever X inherited (the desktop theme cursor). Only real pointer motion over a mouse field makes the engine call SetCursor — a single `XWarpPointer` does not, which makes naive probing read the desktop cursor and look like "the app sets nothing".

### MicroANSI terminal-font resolution whitelist — 4 immediates

Not a stub; four 2-byte immediates. The engine only loads a bitmap terminal font from
`FONTS/RIPscrip.maf` for **six hardcoded resolutions**, compared at `0x1004716b`-`0x10047253`.
`0x10047145` sets `[ebp-0x38] = 1`; `0x10047253` clears it on no match; `0x1004750e`
(`cmp dword ptr [ebp-0x38], 0 / je`) then **skips the MAF loader call** at `0x10047536`, and
control falls through to `CreateFontA(..., ANSI_CHARSET, "RIPScrip")` at `0x100476b6` — the
incomplete TrueType face. `STAGE_W,STAGE_H = 1280,960` matches none of the six, so stock
behaviour in this build is *always* that fallback.

Fix: repurpose the **exact 640×480 arm**, which the `gcr_hook` display pin makes unreachable
on its own.

| VMA | file | stock | patched |
|---|---|---|---|
| 0x1004716f | 0x04656f | `cmp bx, 0x280` (640) | `0x500` (1280) |
| 0x10047176 | 0x046576 | `cmp [ebp+0x14], 0x1e0` (480) | `0x3c0` (960) |
| 0x1004717e | 0x04657e | `mov [ebp-2], 0x280` | `0x500` |
| 0x10047184 | 0x046584 | `mov [ebp-4], 0x1e0` | `0x3c0` |

⚠ **Half a fix on its own.** It needs the matching 1280×960 entry that
`_transform/scripts/make_maf.py` adds to the container — otherwise the loader finds no match and
falls back exactly as before (measured: 67,073 px difference). Conversely the container alone does
nothing, because at a non-whitelisted resolution the engine never opens the file at all
(`WINEDEBUG=+file`: no `CreateFileW`, only `FindNextFile` enumeration).

⚠ **Do not "fix" this at `CreateFontA`.** Both `CreateFontA(..., "RIPScrip")` sites patched to
`OEM_CHARSET` change **zero pixels** — `0x100476b6`/file `0x046aa1` (ANSI) and
`0x100487fa`/file `0x047be4` (SYMBOL). They are the fallback, reached only after the real path
already failed. Full story: [`cp437-terminal-font.md`](cp437-terminal-font.md); font-system
overview: [`fonts.md`](fonts.md).

- MAF loader `0x1002d744` — builds `"%s\\FONTS\\%s"` (`0x100790f8`) + `"RIPSCRIP.MAF"`
  (`0x1007f234`, the only standalone occurrence; the other 11 are tails of error strings).
  Its own gate `cmp word ptr [ebp+0x14], 5` is the **font index 0-4**, not a resolution.

## File > Open > RIPscrip file — the three fixes in one handler (`0x40610c`)

All three live in the single "open a RIPscrip file" handler. Verified working by the maintainer
2026-09-07 (screen clears, SAUCE not rendered, several files loaded in a row without incident).

1. **Stray placeholder box removed.** The handler opened with
   `MessageBoxA(GetFocus(), "Text Mesage", "Text", MB_ICONQUESTION)` — body and caption both
   placeholders, result discarded: debug code that shipped. NOP'd, 25 bytes @`0x406110`
   (file `0x005510`).
   ⚠ The typo is why it is not in `MESSAGES.HLP` and why searching for "Text Message" finds
   nothing — the literal is `Text Mesage`, one `s`, at `.data` `0x43e9e8`.
   The real *"RIPscrip graphics are not currently enabled"* Yes/No warning after it is KEPT.
2. **`RIP_Redisplay` -> `RIP_FullReset`** @`0x406195` (file `0x005595`). The handler re-presented
   the screen it was about to draw over, so a loaded file landed on top of the old one. Both are
   `cdecl(inst)`, so it is a 4-byte rel32 swap — thunks `0x41c018` -> `0x41c0c0`. FullReset is the
   engine's `!|*`.
3. **SAUCE stripped — `sauce_open` stub**, redirecting the `call` @`0x4061a4` (file `0x0055a4`).

### SAUCE and why the scope is what it is

SAUCE (acid.org rev 5) appends metadata to art files:
`[content][0x1A EOF][optional COMNT block][128-byte record]`. The record is the last 128 bytes
(`SAUCE` + `00`); byte 104 is the comment-line count, so the block is `5 + n*64` bytes.
**Cut at the EOF byte, not at the record start** — cutting at the record leaves the comment block
and the `0x1A` in the stream.

⚠ **Do not trust the `FileSize` field** (offset 90). Measured over the maintainer's 2,186-file
corpus: 1,428 carry SAUCE, and **59 (4.1%) have an impossible `FileSize`** — 13 are all zeros,
others are ASCII spaces. Deriving the cut from the EOF marker matched the field on all 1,350
files where the field is sane, and is right on the ones where it is not. Two files legitimately
end `#|#\r\n` + `0x1A`, i.e. the EOF byte really is there and stripping it is correct.

⚠ **SCOPE (maintainer's call): direct File > Open only — NOT the wire, NOT RIPscrip includes.**
This is free rather than costly, because of the call graph:
`RIP_ProcessFile` has **exactly one** EXE call site (`0x4061a4`, this handler); the telnet stream
goes through `RIP_ProcessBuffer` (`0x405bf3`, `0x41f325`); and `$>FILE$` includes are resolved
**inside** `Ripscrip.dll` and never reach the export. Patching the one call site therefore cannot
leak into the other paths, with no filtering logic.

⚠ **Read the conventions off the DLL, not the call sites.** The push order at the call sites reads
as `RIP_ProcessBuffer(inst, len, buffer)`. It is actually **`(inst, buffer, length)`** —
`[ebp+8]`/`[ebp+0xc]`/`[ebp+0x10]` at `0x100057a2`. Trusting the push order passes a length where
a pointer belongs. Both exports are plain `cdecl` (`ret`, caller cleans); the `add esp, 0xc` after
the ProcessBuffer call is one instruction later than you expect, which is easy to miss.

The stub falls back to the stock `RIP_ProcessFile` whenever there is no SAUCE record or anything
fails, so ordinary files keep the original path. APIs used are all already imported: CreateFileA
`0x45b7ac`, SetFilePointer `0x45b7a4` (also used for the size, since GetFileSize is not imported),
ReadFile `0x45b7a8`, CloseHandle `0x45b6c4`, GlobalAlloc/Free `0x45b688`/`0x45b68c`.

### Accelerators

`Alt+I` (accelerator table command **13**) opens this handler directly — matches the label on the
menu item. Full table: 33 entries, dumpable from RT_ACCELERATOR.

## `$COLORS$` 32-bit overflow (Ripscrip.dll) — patch N

Handler `0x100180ff`: `GetDeviceCaps(PLANES) * GetDeviceCaps(BITSPIXEL)` -> index 0..32 into a jump
table at **`0x10018278`**; each case loads a pre-baked decimal string equal to 2^bits. Index 32
(every modern display) returns **`"4294967296"`** = 2^32.

`<<IF>>` parses operands as **32-bit integers**, so 2^32 wraps to 0 — verified live: `$COLORS$`
compares equal to both `"4294967296"` and `"0"`, and is `<"1"`. Therefore
`<<IF $COLORS$<"256">>` is true and all 15 corpus scenes take the low-colour branch
(`BLUEBACK.FN` flat blue instead of the `BLUEFADE.FN` gradient).

**Patch:** repoint jump-table slot 32 (`0x100182f8`) from the index-32 case `0x1001825c` to the
index-24 case `0x10018224`, so 32-bpp reports `16777216`. Data-only, one DWORD. Also the truthful
value (32-bpp = 24 colour bits + 8 alpha) and inside signed 32-bit. Verified after patching:
`$COLORS$` -> `16777216`, conditional -> HIGH -> `BLUEFADE.FN`.

⚠ `<<IF>>` needs a **variable** on the left. A literal (`<<IF "65536"<"256">>`) raises the modal
*"Invalid variable name in IF pre-processor expression"* (`.data` `0x82010`) and **blocks the
engine** until dismissed — it looks like the script silently stopped.

Full write-up + probe transcripts: [`rip-startup/startup.md`](rip-startup/startup.md) §8.

## RIPscrip version reply / `$RIPVER$` (Ripscrip.dll `.data`)

One 14-byte literal at **VMA 0x100803b0** (file 0x7e9b0) serves both the auto-sense reply and the
`$RIPVER$` text variable, so they can never disagree. Stock value **`RIPSCRIP030001`**
(`RIPSCRIP` + `MMmmrr` = language level 03.00.01) followed by a **2-byte NUL pad** before the next
string, so 15 chars is the in-place ceiling.

It lives in the terminal-identification cluster, which is the giveaway that this is the auto-sense
string:

```
"%s%c\0" | "RIPSCRIP030001\0\0" | "\x1b[?6;128;1c\0" | "\x1b[?6;128;1;2c\0" | "\x1b[%hd;%hdR\0" | "\x1b[0n\0"
 0x100803a8   ^0x100803b0            DA reply            DA reply (2)           CPR                DSR
```

Three references, two consumers:

| VA | Role |
|---|---|
| `0x10035627` | `ESC[!` version query, default/param `0` — sends the string **bare, no CR/LF** |
| `0x10035658` | `ESC[3!` variant — `sprintf("%s%c", str, 0x0D)`, then the send helper adds the LF |
| `0x1004b6d1` | `$RIPVER$` getter; returns the same pointer. Writes set a flag and return NULL (read-only) |

The handler at `0x100355e1` dispatches on the CSI numeric parameter (`[eax]` = param array,
`[eax+0x14]` = param count, defaulted when 0). **Verified live** (`tnripver.py`, patched build):

| Query | On the wire |
|---|---|
| `ESC[!` / `ESC[0!` | `RIPSCRIP030002` — 14 bytes, no terminator |
| `ESC[1!`, `ESC[2!` | *nothing* — these cases call `0x10031420(inst, 0/1)` and never send |
| `ESC[3!` | `RIPSCRIP030002\r\n` — 16 bytes |
| `ESC[4!` and up | *nothing* (default case) |

⚠ **Test-harness trap:** the client defers its reply by roughly one input event — probe *n*'s
answer arrives during probe *n+1*'s read window, and the first query after connect looks like it
was dropped. Reading a fixed window per probe makes the whole mapping look scrambled and
inconsistent between runs. Drain across probes and shift by one, or send a single probe per
connection.

**Patched** (patch M in `patch_ripscrip.py`) to a hardcoded **`RIPSCRIP030002`** — the `RIPVER`
constant at the top of that file. Same language level (RIPscrip **3.0**), revision 1 → 2, purely so
a host can distinguish this patched client from a stock one. Nothing about what the engine
understands changes. **No CR/LF is appended** — bare is what RIPterm and SyncTERM both send, hosts
time out in ~1–1.5 s waiting for it, and the CR/LF form is already reachable via `ESC[3!`.

> **This is the RIPscrip language level, NOT the application version — do not wire it to
> `version.json`.** An earlier revision of this project derived it from the app version
> (`3.1.2` → `RIPSCRIP030002`) and that was **reverted**: it announced a language level with no
> published spec. `patch_ripscrip.py` asserts the `RIPSCRIP03` prefix and the 14-byte length so
> this cannot regress. The application's own version literal is a separate string in RIPTEL.EXE
> (VMA 0x43f330, still stock `"3.1"` — see the Versioning section of TODO.md).

> **Spec-repo correction:** the RIPscrip 3.0 docs
> (`1.0-introduction.md:49`, `1.1-protocol-and-command-hierarchy.md:238`) present
> `RIPSCRIP03000` (13 bytes) as "the reply RIPtel's own FAQ documents", contrasted with SyncTERM's
> 14-byte `RIPSCRIP030001`. The canonical binary answers **`RIPSCRIP030001`** — SyncTERM matches
> RIPtel exactly, and the 13-byte form is a RIPTEL.HLP documentation error, not a second reply.
> The `ESC[3!` CR-terminated variant appears undocumented as well.

## "Engine sees the real window instead of the stage" — the GetClientRect audit

The whole design pins the engine to a 1280×960 stage and lets `present_hook` scale it. Anything in
the engine that reads the **real** client rect therefore computes geometry in a different space than
everything around it, and only misbehaves once the window stops being 1280 wide. This produced the
full-screen status-line bug and is the first thing to suspect for similar "only wrong when
maximized" defects. Ten `GetClientRect` (IAT 0x10096644) sites:

✅ **Audit completed (2026-09-04)** — every site now has a decided verdict, not a guess.
**Five are hooked; five are confirmed correct as-is.** No site is left undecided — the last one
(0x10027aef) was hand-verified by the maintainer, since its path is not reachable from this
harness.

| Site | Role | Verdict |
|---|---|---|
| 0x10033ad8 | display resize → engine display RECT | **hooked** (`gcr_hook`) |
| 0x100410fb | fn 0x10040ed0, scalable/RFF font point size = `clientW*72/refW` | **hooked** — was the full-screen status-line bug |
| 0x100060b4 | `RIP_InstanceInit`, resolution-MODE ladder → `[[inst+0x22]]+0x46` | **hooked** — see below |
| 0x10006395 | `RIP_InstanceInit`, engine ACTUAL resolution → `[[inst+0xe]]+0x2c/+0x30` | **hooked** — the small-screen 0.625× bug |
| 0x10027aef | fn 0x10027a90, scratch-surface builder: `w*640/clientW`, `h*350/clientH` → CreateCompatibleBitmap | **hooked** — verified by hand; see below |
| 0x100034f9, 0x100188a2 | dialog centering: `GetWindowRect(dlg)` + `GetClientRect(parent)` + `ClientToScreen`, `0xFFFF`/`-1` = "centre", then clamp inside the parent | ✅ window space — correct as-is (verified by disassembly) |
| 0x10012bdd | `CreateRectRgn` from the client → clip region for the **window** DC ([inst+0x62]) | ✅ window space — correct as-is |
| 0x10005f8b | init: `PatBlt(BLACKNESS)` over the whole window | ✅ window space — correct as-is |
| 0x10005f5d | init: rect filled then **overwritten at 0x100060b4 before any use** | ✅ dead — no effect |

Note fn 0x10040ed0 mixes both bases: it scales some metrics off the engine display rect
(`[inst+0x22]+0x3a` / `+0x3e`, i.e. the pinned stage) and the font size off the raw client rect.
At 1280 wide the two agree by accident, which is why this only ever showed up maximized.

### The two `RIP_InstanceInit` sites — the small-screen 0.625× bug

`[[inst+0xe]]` carries the RIPscrip scaling pair: **+0x24/+0x28 = reference resolution**
(set to 640×350 by fn 0x10031052) and **+0x2c/+0x30 = actual resolution** (set by fn 0x1003106b,
which has exactly **one** call site, 0x100063b7, inside `RIP_InstanceInit`). Those four fields
*are* the virtual→physical scaler: fn **0x10031084** (32-bit) and **0x100310b8** (16-bit) compute
`coord * actual / ref` for every RIP coordinate.

Both sites run *after* 0x10006078 calls the hooked display-resize 0x10033a1a — so the canvas is
already the 1280×960 stage while these still read the real window, and nothing corrects them later.

- Harmless whenever the initial client really is 1280×960, which is why it hid for so long.
- But `create_stub` (patch_riptel.py) falls back to an **800×600 client** whenever 1280×960 +
  chrome does not fit the screen. Then actual = 800×600 against a 1280×960 canvas scales every RIP
  coordinate by **0.625**. ✅ **Measured on a 1024×768 Xephyr display**: the scene rendered into
  the top-left 500×375 of the 800×600 client (500 = 800×0.625, 375 = 600×0.625, both exact) while
  the *hooked* font sizer still drew text at full stage size — labels overflowed their buttons and
  the copyright line was clipped off the left edge. After hooking, content spans x 0..798 of 800.
- The mode ladder at 0x100060b4 classifies the client into `[[inst+0x22]]+0x46`: ≤640×350 → 0,
  640×480 → 1, 800×600 → 2, 1024×768 → 3, larger → 4. Pinned to the stage it is always 4, which is
  what a 1280-wide window already produced — so no change on normal displays.
- Pinning also removes a standing off-by-one: the real initial client is 1280×**961** (chrome is
  37 px — measured, window 800×637 for an 800×600 client), so actual-H was 961 against a 960 stage.
  Not visible (the 1280 menu render is pixel-identical before and after), but now consistent.

### 0x10027aef — hooked and verified

fn 0x10027a90 (callers 0x10027a65, 0x10046b8e) converts a rect into 640×350 virtual units —
`w*640/clientW` and `h*350/clientH`, the ×350 being the `lea/shl/sub` chain at
0x10027b6c–0x10027b78 — and `CreateCompatibleBitmap`s that size. The source rect is stage-space,
so the divisor must be the stage too; using the real client under-allocates the scratch surface at
every window size except 1280×960 (maximized at 3440 wide, ~2.7× too small).

`(0x10027aef, "scratch-surface")` is in the redirect list, so the divisor is now the stage.

⚠ **This site is not machine-verifiable in this harness** — its path is the Demos/port-capture
transition machinery, and synthetic XTEST input does not reach the engine at all: the pointer moves
(verified, `query_pointer` reports the new position) but a hover over a menu button renders a
**pixel-identical** frame, so neither the rollover hint nor a click can be triggered. What the
machine checks *do* establish is only that it changes nothing elsewhere:

| check | result |
|---|---|
| 1280 window, main menu, full-frame compare vs the 4-hook build | **pixel-identical** |
| maximized 3440×1275 | still presents a 1649×1237 stage into a 1238 px client |
| 800×600 client on a 1024×768 Xephyr display, full-frame compare | **pixel-identical** |

That is expected: at a 1280×960 client the hook only moves the divisor 961 → 960, so it can only
show up where the client is *not* the stage — i.e. maximized, in the port-capture path.
✅ **Exercised by hand and confirmed good** (maintainer, Demos → Commands → Buttons plus the wipe
transition). The audit is therefore closed with no undecided site: five hooked, five correct-as-is.

(Hooking it does **not** fix the "resize during a transition corrupts the canvas" bug — a separate
open defect. Do not read a passing transition test as fixing that one.)

Engine facts:
- Instance struct: hwnd=[inst+0x66]; window DC=[inst+0x6a] (also cached at +0x62); canvas DC=[[inst+0x22]]+0x6c; display rect right/bottom=[[inst+0x22]]+0x3a/+0x3e (left/top +0x32/+0x36); field container=[inst+0x1e] (fields at [container], count [container+0x16], mouse XY [container+0x44]/[+0x48], hovered idx [container+0x4e]).
- RIP_ProcessEvent 0x100043f5 (esi=arg0 context, magic word 0x9df3; edi=[esi+0x1e]=field container set @0x1000442b). Cases: WM_PAINT 0xf→0x10004537 (present blit 0x1000456f), WM_SETFOCUS 0x07→0x10004512 (caret create 0x1000438c), WM_KILLFOCUS 0x08→0x10004529 (caret destroy 0x10004340), WM_MOUSEMOVE 0x200→0x10005283 (hover hit-test 0x10004035), WM_LBUTTONDOWN 0x201→0x100052e7, WM_LBUTTONUP 0x202→0x1000537d.
- Hover status line (rollover hint) = mouse-field entry/exit queries doing a `RIP_PORT_COPY` (`2C`) backup/restore of the status region. Hint draw path 0x10013ed0 (strcpy 0x10065431→0x10068910; draw 0x1004ab3e). Hover hit-test 0x10004035 (first loop clears/erases non-hovered fields via 0x10013ed0 + 0x10013ed0's draw; erase label 0x10013ed0→0x1004ab3e).
  **The scene side is fully readable in `_original/files/ICONS/MENU.*`** — worth reading before
  touching this path again: `MENU.FN` loads the screen (`$RESET$`, BLUEFADE/BLUEBACK background,
  then MENU.DEF/MNU/MSE); `MENU.DEF` holds `LAB1..9`, `CMD1..9` and the `MSG1..9` hint strings;
  `MENU.MNU` draws the 3×3 `TELBUT.BMP` buttons; `MENU.MSE` creates the nine `1M` mouse fields
  (`ID=1:`…`ID=9:`), then **creates port #1 as the status-line backup** (`!|2p1000` delete,
  `!|2P10000NO1800010000` define, `!|2C05KJJT8KR10000NO18000000` capture) and registers the
  entry/exit queries (`!|15000$MCURSOR(4)$$>menu.ent$`, `!|16000$MCURSOR(0)$$>menu.ext$`);
  `MENU.ENT` pastes port #1 back, selects the **RFF outline font** (`|y…dixon`) and writes
  `|@HSKA$&MSG<<FIELDID>>$`; `MENU.EXT` just pastes port #1 back. So the hint is drawn with a
  *scalable* font but erased with a *fixed-size* port paste — any oversizing of that font is
  unerasable and accumulates.
- Hot-icon button press mask = pre-rendered `.BMH` highlight-state bitmaps auto-shown while depressed (paired by filename convention, never named in script).
- Caret IATs: CreateCaret 0x1009664c, DestroyCaret 0x10096650, GetCaretBlinkTime 0x10096654, ShowCaret 0x100966c4, SetCaretPos 0x100966c8, HideCaret 0x100966cc.
- GDI IATs: GetClientRect 0x10096644, BitBlt 0x100963e4, StretchBlt 0x10096488, SetStretchBltMode 0x10096458, PatBlt 0x100963ec, CreateCompatibleDC 0x100964a0, CreateCompatibleBitmap 0x10096460, SelectObject 0x100963c0, InvalidateRect 0x1009665c, GetDC 0x10096678, ReleaseDC 0x10096674, InvertRect 0x100966dc, Rectangle 0x10096468, LoadCursorA 0x10096680, SetCursor 0x10096670.
- RIP exports of interest: RIP_ProcessEvent 0x100043f5, RIP_Redisplay 0x100055f9 (re-BLITS the canvas — does NOT re-render), ripGetDisplayRect 0x1003280a, RIP_GetScreenDC 0x100070e0.

## The three `.HLP` files — only one is WinHelp

| File | Size | Format | Contents |
|---|---|---|---|
| `RIPTEL.HLP` | 347 KB | **WinHelp** (magic `0x00035f3f`) | the user manual. B+tree directory (page size 1024) with `\|SYSTEM \|TOPIC \|FONT \|CTXOMAP \|KWBTREE \|KWDATA \|KWMAP \|TTLBTREE` |
| `RIPSCRIP.HLP` | 38 KB | TeleGrafix string resource | 1194 strings: engine error messages **and the engine's internal function-name table** (`RIP_*`, `Device_*`, `picklist*`, `tvarProc*`) |
| `MESSAGES.HLP` | 18 KB | TeleGrafix string resource | 163 strings: RIPtel UI prompts, dialog text, "Did You Know?" tips |

`RIPSCRIP.HLP` is where the RIPscrip 3.0 spec project's "HLP" evidence tags come from (e.g. id 862
`RIP_TextWindow`, and the MicroANSI text-mode list). Read with
`_transform/scripts/dump_hlpres.py <file> [--grep S] [--out F]`.

### "RIPscrip Help File Resource" format (little-endian)

Same container family as `riptel.pho`.

```
0x00  30 B    "\x04 RIPscrip Help File Resource "   title, \x04-delimited
0x1e   2 B    04 0a
0x20   2 B    1a 00                                 DOS EOF + pad
0x22  WORD    count   = highest string id + 1  (ids 0..15 unused in both files)
0x24  count x DWORD   absolute file offset per id; 0 = id not defined (sparse)
      64 B    reserved / padding
      ...     NUL-terminated 8-bit strings (CP437/CP1252 era)
```

## About dialog (RT_DIALOG in `.rsrc`)

Tool: `_transform/scripts/dump_dialog.py <exe> --list | --id N [--out FILE]` — walks the
RT_DIALOG tree and decodes DLGTEMPLATE + every DLGITEMTEMPLATE (id, class, style + STATIC
sub-style, rect in dialog units, UTF-16 caption).

| | id 490 (**the live one**) | id 2 (unreferenced twin) |
|---|---|---|
| `.rsrc` file offset / size | 0x51f4c / 1732 B | 0x5186c / 1760 B |
| Template rect | 232×154 dialog units, 27 items | 228×170 du, 28 items |
| Font | 10 pt MS Sans Serif | 10 pt MS Sans Serif |
| Copyright caption | "© 1996-97" | "© 1997" |
| Reference dump | `_transform/patch/about.490.old.bin` | `_transform/patch/about.2.old.bin` |

- Shown by `DialogBoxParamA(hInst, 490, NULL, dlgproc 0x40a012, 0)` @**0x40a374**.
- **Registered vs. unregistered is runtime, not a second template.** 0x40a101…0x40a1fa formats
  one of four `.data` strings (0x447d9c / 0x447d70 / 0x447d38 / 0x447d0c) and fills control
  **502** (version line, `SetDlgItemTextA` @0x40a1a4), **504** (`Registered to:`) and **503**
  (serial). `isRegistered()` 0x40448a is called @0x40a1a6 to choose the branch.
- **No bitmap control**: the two captionless statics are `SS_ETCHEDHORZ` (209×1 divider) and
  `SS_BLACKFRAME` (218×88 frame round the address block). The RIPtel logo is drawn by the
  dlgproc, so scaling the template will not scale or move it.
- Rescaling the template is length-preserving (only `short` fields change), so it can be done
  fully in place; growing a **caption** is not — that shifts every following control and needs
  the template rebuilt (item count/offsets).

## Ctl3d32.dll

Not patched by a script — the fix is **baked into `../_original/files/Ctl3d32.dll`** (md5 656243be…):
1-byte at file offset **0x1674** (`74 3c`→`EB 3c`) defeats the "must be in the Windows system
directory" self-location check so it loads app-local. Verified in a win7 prefix with no
ctl3d32 in system32/syswow64.

## Screen transitions (`ICONS/WIPE*.FN`) and their pacing

- **`WIPE.FN` is NOT a wipe** — it is the dispatcher: `$>wipe<<rand(24,2,4)>>.fn$`. The 25 real
  wipes are `WIPE00`–`WIPE24`. Never inject anything into `WIPE.FN`; a delay there stalls *before*
  every transition rather than during one.
- Which transition uses which wipe: **`MENU.RET` / `TELDEMOS.RET` → `WIPE01` (fixed)** — that is
  the back-to-main-menu effect; menu *entry* (`TELCMDS.FN`, `TELDEMOS.FN`, `TELDRAW.FN`,
  `TELENGIN.FN`) → `WIPE00` (fixed); `TELCMDS.RET` / `TELDRAW.RET` / `TELENGIN.RET` →
  `$>WIPE$RAND(24,2,4)$.FN$` (**random per run** — this is why single-run comparisons of transition
  behaviour prove nothing; pin the file in the test prefix to make a repro deterministic).
- Sizes span 36×: `WIPE21` 11 drawing steps / 782 B up to `WIPE19`/`WIPE20` 321 steps / 29,217 B.
  A fixed "every Nth step" therefore preserves that spread; pace to a *duration* instead.
- **The wipes carry NO pacing of their own.** All 197 `$D(` in the shipped payload are in
  `SHADOW.FN` (176) and `SPECLEFX.RIP` (21) — **zero** in any `WIPE*.FN`. (The 3.0 spec says
  otherwise in two places; see the spec-correction items in `TODO.md`.) Their stock duration was
  therefore entirely per-step repaint cost — ~13 s for `WIPE19` at full screen — which is why they
  finish near-instantly once frame throttling lands.
- **`$D(n)$` delays n/60 s** and per spec "stops everything" — it **blocks the message loop**, so
  any deferred (timer-driven) repaint cannot fire during a paced animation. See `paint_now` above.
- Drawing lines are exactly `!|2C…` (RIP_COPY_REGION, 2,212 across the set) and `!|1g…` (56).
  Everything else is header (`!|J10` `!|n2` `!|M08` `!|fZKQO`), comment (`!|!`), port switch
  (`!|2s000`) or terminator. A tick belongs only after a drawing line.
- A text-variable command (`!|1<ESC><res:4>$…$`) may be **appended after** other commands on a
  line — the corpus does this (`|10000$COMPAT$`, `|10000$DTW$`) — but **nothing may follow it**,
  because a text string argument runs to end of line. The shipped corpus always gives the
  heartbeat its own line (`SHADOW.FN`), which is the convention this project follows.
- The shipped pacing is a **content overlay**, not a binary patch: `_transform/_inner/ICONS/`,
  regenerated by `_transform/scripts/pace_wipes.py <orig-icons> <dest-icons> [min-sec] [max-sec]`
  (always reads `_original/`, so retuning cannot compound). Current target: 0.5 s at `WIPE01`'s
  step count up to 1.5 s at the largest, clamped, scaled on drawing-step count.
- `RIP_BAUD_EMULATION` (level 3, `e`, `rate_val:4`) appears **nowhere** in the payload or the
  INIs, and an injected `!|3e2GW0` (115,200; encoding verified correct — `!|J10` sets base 36)
  stalled the engine outright, so it is likely unimplemented. See `TODO.md`.

