# Introduction

Hello claude, I'm Michael. I'm an engineer tasks with reverse-engineering an existing old windows based application with a missing source in order to remove a registration block as well as any date/time based execution bomb where the application stops functioning when unregistered. I would like to remove the registration checks as well as set the registered user to "RIPtel User" in the application.

I am running under linux, but you can leverage wine in order to run any processes you need. I have bottles installed as a flatpack with the bottles diretory set to `~/bottles/` if that helps as well.

The installer installs under `C:\Program Files (x86)\RIPtel` - I'm going to want to create a new intaller that installs to it goes into `%LocalAppData%\Programs\RIPtel` since the app wants to write files to its' own directory. This doesn't work with modern windows. Will also want to add shortcust for the help files that already get installed as well as an in-application shortcuts folder for the RIPtel dictory opening with explorer... so it's easier to get to..

The RIPScrip version 3.0 language specification is checked out under `~/src/github.com/bbs-land/remote-imaging-protocol/version/3.0/ripscrip/` which are a reverse engineered effort from this application. The application itself is canonical, but should help with finding what to look for a lot of the time. The readme.md and the 1.1 document will be useful to have in context a lot of the time. it will help in cases of diagnosing where certain actions take place.

## Original Package Contents

## Tasks

See `TODO.md` for open tasks (GFM checkboxes). When a task is finished, check it and
**move the entry into `DONE.md`** (keep TODO.md to the remaining work).

`DONE.md` is **NOT checked in** and may be cleared/removed from time to time — like
`WORKING.md`, it is transitional: an in-flight status log so the maintainer can review what
workers have completed. Do not rely on it as a permanent record; anything worth keeping
long-term belongs in `research/` (or `PATCH.md` for user-facing changes).

## Project layout / where things are (read this coming in fresh)

- **The canonical patches are the two Python scripts** — `_transform/scripts/patch_riptel.py`
  (RIPTEL.EXE) and `_transform/scripts/patch_ripscrip.py` (Ripscrip.dll). They read from
  `_original/files/` and emit patched binaries. They need the `keystone-engine` assembler.
  Everything the app does differently from stock is defined there; treat them as the source
  of truth.
- **`_original/` — DO NOT TOUCH.** Pristine source inputs, kept read-only for reference and
  rebuilds:
  - `_original/files/` — unpatched-but-relocatable payload (the patch input; formerly
    `staging/`). `Ctl3d32.dll` here has its 1-byte app-local fix already baked in (not done
    by a script).
  - `_original/installer/` — the original Wise installer `RTEL3100.EXE` (formerly
    `installer/`), catalogued in `research/install-findings.md`.
    Do not edit, overwrite, or regenerate anything under `_original/`; patchers only read from
    it and write elsewhere (`temp/staged/`, scratch).
- `temp/staged/` — intended deliverable. NOTE: as of now it still holds the OLD pre-scaling
  binaries; the current patched EXE/DLL have not been copied in yet (see TODO "Deliverable").
- **`run/` — the checked-in command scripts. Use these; do not re-invent them in scratch.**
  `run/stage` builds the payload. `run/wine-up [--fresh] [telnet://host]` is the one Wine
  entry point: it installs the pinned runner (`soda-11.0-5`, no sudo, no Bottles GUI), stages,
  builds the Win7/192-DPI prefix in `temp/wine/prefix`, syncs changed binaries into it — each
  only if needed — then launches. The individual steps live in `run/lib/wine/`
  (`setup.sh`, `prefix.sh`, `run.sh`); `run/lib/wine/shot.sh` screenshots,
  `run/lib/wine/kill.sh` stops. Knobs are in `run/lib/wine/env.sh`
  (`RIPTEL_WINEPREFIX`, `RIPTEL_DISPLAY`, `RIPTEL_PAYLOAD`, `RIPTEL_PYTHON`).
  **Coming in fresh on a new machine, run `./run/wine-up`** — the full bootstrap,
  including the one-line `apt install`, is in `research/reverse-engineering.md`
  ("Bootstrapping a bare machine").
- `PATCH.md` (repo root) — the end-user changelog (what changed, plain language).
- `research/` — durable RE findings (checked in): `research/reverse-engineering.md`
  (full patch/address reference, build+test, engine facts, the full-screen hint-bug model)
  `research/install-findings.md` (installer manifest, INI, registry, CTL3D32), and
  `research/fonts.md` (what each `.CHR`/`.RFF`/`.maf`/`.ttf` file is and which half of the
  display it draws — read this before touching anything font-related).
- `DONE.md` — completed tasks moved out of TODO.md. **Transitional; NOT committed** (in
  `.gitignore`) and may be cleared periodically — an in-flight status log for the maintainer,
  not a permanent record.
- `WORKING.md` — **transient session checkpoint; NOT to be committed.** Anything worth
  keeping belongs in `research/` instead.
- RIPscrip protocol spec (the user's separate in-progress RE, this app is the canonical
  interpretation): `/home/tracker1/src/github.com/bbs-land/remote-imaging-protocol (original)/version/3.x/ripscrip/`.

## Current status (high level)

Done: registration/time-bomb removed, registered as "RIPtel User", CTL3D32 app-local,
windowed centered/resizable 4:3, supersampled RIP scaling (1280×960 stage → StretchBlt),
caret + client-cursor scaling, deferred resize, DPI-aware, Alt+Enter full-screen, misc
cosmetics. Open: a full-screen-only rollover-status-line accumulation bug, the 80×25
terminal region, and packaging (copy current binaries to `temp/staged/`, build the per-user
installer, HLP→HTML). See `DONE.md` / `TODO.md`.

Build + test commands and the Wine setup are in `research/reverse-engineering.md`; the
commands themselves are `run/wine-up` and `run/lib/wine/*` (above).
The user watches the live app and gives feedback in real time — prefer the `telnet://host`
launch arg over typing (shared-display keystrokes collide). **This machine has only
`DISPLAY=:0`** (older notes say `:1`, which was the previous box); override with
`RIPTEL_DISPLAY` if that changes.

Note: the prefix must be 192 DPI, not the default (unset, 96), so it shows decently on
modern, higher-resolution displays. `run/lib/wine/prefix.sh` sets this; if you build a prefix by
hand, set `LogPixels` under both `HKCU\Software\Wine\Fonts` and `HKCU\Control Panel\Desktop`.

When running the **stock (unpatched)** binaries for a baseline, the registration nag
appears first and blocks the connect. Dismiss it with **Cancel / Escape — never Enter**:
Enter takes the default button, which is *Register*.

Never `pkill -f RIPTEL.EXE` — the `-f` matches the agent harness's own command line and
kills the session shell. Use `wineserver -k` with `WINEPREFIX` set.

**Alt+Enter (full screen) does nothing while a modal is up** — the license dialog on first launch
in a fresh prefix, and the "connecting" modal on every connect. Wait for both to clear before
sending it, or the keystroke is swallowed and the window silently stays its original size.
Alt+Enter is handled on WM_SYSKEYDOWN and just calls
`ShowWindow(SW_MAXIMIZE/SW_RESTORE)`, so an EWMH `_NET_WM_STATE_MAXIMIZED_HORZ|VERT` client
message to the root window is an equivalent, modal-proof way to drive it from a test harness.

Never leave a connected BBS window open — kill the app as soon as a test finishes.

Research assets that get copied into the test prefix (e.g. test bitmaps into `ICONS/`)
must be removed again when the test is done, so the prefix keeps matching the shipped
payload. `_original/` is never touched.
