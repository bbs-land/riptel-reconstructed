# RIPtel 3.1 — Patch Notes

Patched build of RIPtel 3.1 Visual Telnet (RIPscrip BBS client, 1997) for modern
Windows (7+) and high-DPI displays. This document lists every change made to the
original binaries.

> Draft — hand-edit before distribution.

## Files changed

| File | Original MD5 | Patched MD5 | What changed |
|------|--------------|-------------|--------------|
| `RIPTEL.EXE`   | `3e343f33…` | `7ad5b678…` | registration, time-bomb, windowed launch, nag, dialogs |
| `Ripscrip.dll` | `bade8b1f…` | `91dff3c1…` | supersampled scaling, cursor scaling |
| `Ctl3d32.dll`  | (v2.31)     | `656243be…` | loads from the app folder instead of the Windows system dir |

`RIPTEL.INI` / `RIPSCRIP.INI` and `riptel.pho` are shipped pre-seeded (see below);
they are data files, not code patches.

---

## Registration / licensing

- **Registration checks removed.** The app always reports itself as registered; the
  serial/registration prompts no longer gate any functionality.
- **Registered user set to "RIPtel User".** Shown in the About box.
- **60-day evaluation time-bomb removed.** The expiry countdown was gated behind the
  registration check, so it never triggers; the day counter is also pinned so the
  system clock is never consulted.
- The first-run license/EULA screen is left as-is (it is a one-time acknowledgement,
  not an eval limit).

## Runs on modern Windows

- **`Ctl3d32.dll` loads from the application folder.** The stock DLL refuses to load
  unless it lives in the Windows system directory; that self-location check is patched
  so the app-local copy works. (Windows 7+ only — no legacy Win9x/NT support.)
- **Per-user install / writable app folder.** The app writes files next to itself,
  which fails under `C:\Program Files`. The installer targets
  `%LocalAppData%\Programs\RIPtel`, and the INI files are seeded per-user so the app
  can read/write its settings and paths.

## Window & display

- **Launches in a centered, resizable window** instead of full-screen.
- **True 4:3 client area — no black side bars.** The window auto-sizes so the drawable
  area is exactly 4:3, and resizing keeps that ratio.
- **Supersampled RIP scaling (the big one).** The RIP engine renders into a fixed
  1280×960 canvas which is then smoothly scaled to whatever size the window is:
  - Making the window **smaller** downscales with halftone smoothing (crisp).
  - Making it **larger** renders through a 3× intermediate (3840×2880) then downscales,
    which tames the blocky "checkerboard" upscaling.
  - Mouse clicks are remapped so RIP buttons stay clickable at any window size.
  - **Requires reasonably modern hardware (~2012 or newer).** The persistent large
    canvas plus a scaled blit on every repaint is more work than the 1997 original;
    on very old machines it may feel sluggish.
- **Text cursor scales with the window.** The blinking cursor tracks both position and
  size as the window is resized (including different RIP font/region sizes).
- **DPI-aware.** The app now declares itself DPI-aware, so the RIP display fills the window
  correctly at any Windows/Wine display-scaling setting (e.g. 150% / 192 DPI) while the menus
  render at the readable, scaled size. (No effect at 100% / 96 DPI.)
- **Smooth resize.** Resizing shows a quiet outline while dragging and snaps to the scaled
  image on release, instead of repainting on every frame.
- **High-resolution performance nag suppressed** ("Video Configuration Suggestion").

## Startup / cosmetic

- **Demo phone-book cleared** (`riptel.pho`) — the dead 1997 BBS entries are removed.
- **"Did You Know?" tips disabled** at startup (`ShowTips=0`).
- **Dialogs centered on screen** (License, loading, and other template dialogs no longer
  appear offset relative to the window).

---

## Notes for packaging

- Deliverable binaries live under `temp/staged/`. (NOTE: as of this draft, `temp/staged/` still holds
  the earlier pre-scaling binaries — the current `RIPTEL.EXE` `7ad5b678…` and
  `Ripscrip.dll` `91dff3c1…` need to be copied in.)
- Add Start-menu/desktop shortcuts for the help files (`RIPTEL.HLP`, `RIPSCRIP.HLP`) and
  an in-app shortcut that opens the RIPtel folder in Explorer.

<!-- Reverse-engineering detail for maintainers is in research/ (research/reverse-engineering.md, research/install-findings.md). -->
