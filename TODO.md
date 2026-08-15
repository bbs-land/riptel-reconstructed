# TODO

Open tasks. GFM checkboxes — check when complete, then move the entry to `DONE.md`.
Completed work is in `DONE.md`; RE/patch detail is in `research/reverse-engineering.md`;
the canonical patches are `scripts/patch_riptel.py` + `scripts/patch_ripscrip.py`.

Current build: **RIPTEL.EXE v6** (md5 `671eff3b`) + **Ripscrip.dll v9** (md5 `fa8f38ec`),
built by the patcher scripts from `_original/files/`. NOT yet copied into `temp/staged/`.

## Bugs

- [ ] **Garbled/accumulated rollover status-line text — FULL-SCREEN ONLY.** Windowed is clean; the "windowed junk" is just the corrupted 1280×960 canvas shown scaled after a full-screen round-trip. Repro: at maximized/full-screen (letterboxed 4:3, present UPSCALE path), hover back-and-forth across the home-screen buttons → the rollover status line accumulates/garbles and bakes into the canvas.
  **Model (RIPscrip spec + TeleGrafix source comments):** home-screen buttons are RIP mouse fields (`1M`, `ID=1:`..`ID=9:`) with entry/exit queries (MENU.MSE/MENU.ENT) that draw a status line. The status line is a **port-copy save/restore**: entry stamps text; exit restores by copying a backup offscreen port back over it via `RIP_PORT_COPY` (`2C`). So the accumulation is the **port-copy restore failing in the upscale present path**.
  **Next pass:** (1) re-audit the 5 "incremental blit→invalidate" redirects (0x100094bf,0x100095b4,0x10013caf,0x100334ca,0x100336e0) — confirm each dest is the window DC [inst+0x6a] and NOT an offscreen port↔canvas copy the status-line restore relies on. (2) Trace RIP_PORT_COPY (`2C`) / RIP_GET_IMAGE (`1C`) for the backup port at the upscale scale. Interim option: suppress the hint, or force a hint-region redraw.
- [ ] **Verify button mask / click / hot-field activity in FULL-SCREEN** (user to check): `.BMH` press-highlight, click firing the host command, `1M`/`1U` hot-field hover (cursor change + status line). Confirm cursor size looks right at various sizes/DPI.
- [ ] Launch shows black background ~1 frame (self-corrects). Optional: force a repaint after the init 4:3 snap.

## Features

- [ ] **Terminal region 80×24 → 80×25 on connect.** On connecting the terminal is set to 80×24; there's no in-canvas status bar in this version, so switch the connect/loading profile to 80×25 (likely one parameter — the row count). Find where the 24-row size is set (INI `TerminalEmulation`/rows, or a hardcoded 24 in the connect path) and bump to 25.
- [ ] Optional: explicit soft-blur pass on the upscale intermediate (currently HALFTONE downscale is the only blur).

## Deliverable / installer (original CLAUDE.md goals)

- [ ] Copy the current patched binaries into `temp/staged/` (it still has the pre-scaling EXE + unpatched DLL): `RIPTEL.EXE` md5 `671eff3b…`, `Ripscrip.dll` md5 `fa8f38ec…`. Re-verify the full pipeline (launch, resize both ways, connect, mouse, cursor, Alt+Enter) in a clean prefix; record final MD5s in `research/reverse-engineering.md`.
- [ ] Finalize `PATCH.md` (end-user changelog) — already at repo root; confirm it reflects the shipped build.
- [ ] Build a new installer targeting `%LocalAppData%\Programs\RIPtel` (per-user, writable app dir). Seed the INIs (path-substituted `{INSTALLDIR}`). Add shortcuts for the help files (`RIPTEL.HLP`, `RIPSCRIP.HLP`) and an in-app shortcut that opens the RIPtel folder in Explorer.
- [ ] Convert `RIPtel/RIPSCRIP.HLP` → `docs/RIPSCRIP.html` (standalone: html/head/body; inline image assets as `data:` URLs).
- [ ] Convert `RIPtel/RIPTEL.HLP` → `docs/RIPTEL.html` (same, standalone with inlined images).
