# TODO

Open tasks. GFM checkboxes — check when complete, then move the entry to `DONE.md`.
Completed work is in `DONE.md`; RE/patch detail is in `research/reverse-engineering.md`;
the canonical patches are `_transform/scripts/patch_riptel.py` + `_transform/scripts/patch_ripscrip.py`.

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

## About dialog ("About RIPtel Visual Telnet")

Reached from **Help ▸ About RIPtel** (menu id `TGMENU_ABOUT`) and shown on first load.
**Completely separate from the license** (the license is a single ASCII C string in `.data`
@0x3d7b4; About is an **RT_DIALOG in `.rsrc`** whose copyright/address/contact text is stored
as **UTF-16 static-control captions**). Editing one never affects the other — verified: the
license replacement left About intact. Confirmed there are **two About dialog variants**
(registered vs. unregistered), captions around `.rsrc` **0x519xx** and **0x520xx**
(e.g. `All Rights Reserved` @0x5198e/0x52052, `Weems Lane` @0x519d6/0x5209a). Some fields are
filled at runtime ("Version 3.1 (registered)", `Registered to: "RIPtel User"`, Serial); the
registered name is already patched (embed `"RIPtel User\0"` @0x447ca8; About name ptr @0x40a1e1).
The dialog also has the RIPtel logo bitmap. At 192 DPI the window measured ~513×425 px.
See `research/reverse-engineering.md`.

- [ ] **Dump the original About content → `_transform/patch/about.bin.old`** (reference, the
      way `license.old.bin` captures the original EULA). Identify the About RT_DIALOG(s) — walk
      `.rsrc` RT_DIALOG (type 5) / trace the `TGMENU_ABOUT` handler — and capture the original
      **dialog template bytes** for **both** variants (registered + unregistered), byte-exact.
      The visible text is UTF-16 in those templates, not `.data`.
- [ ] **Update the About text content** (new wording — TBD). The captions are UTF-16 inside the
      dialog template(s); edit them there. Remember to update **both** variants if both can be
      shown (we force registered, so the registered one is what normally appears).
- [ ] **YAML-driven string swaps (proposed mechanism).** For the small, *separate* strings —
      the About UTF-16 captions (company, copyright year, address, phone/fax/web/email) and any
      small `.data` strings worth centralizing — drive replacements from a
      `_transform/patch/strings.yaml` map (`original: replacement`) that the patcher applies.
      Constraints to honor:
      - Encoding per target: **UTF-16LE** for `.rsrc` dialog captions, ASCII for `.data`.
      - **In-place when `new ≤ old`** (pad the slack — NUL for C strings; for dialog captions
        keep them NUL-terminated). If `new > old`, a caption grows the DLGTEMPLATE and shifts
        every following control → must **rebuild the template** (fix item count/offsets), not
        just overwrite. Prefer keeping replacements ≤ original length to stay in-place.
      - Match on the exact original string (optionally scoped by section/resource) so a value
        that appears in several dialogs is only swapped where intended.
      - Adds a `pyyaml` dependency (or use a trivial `key = value` file to avoid it).
      - Scope note: this is for the **About** (and other small separate strings). The license
        header is **not** a separate string — it's replaced wholesale via `license.new.bin`.
- [ ] **Enlarge the About dialog + its text ~50% in each dimension.** Scale the dialog
      template's `cx`/`cy` and every control's `x`/`y`/`cx`/`cy` by 1.5 (dialog units), and
      bump the dialog **font point size ~1.5×** so the text itself is larger (not just the
      box). Account for the logo **bitmap** (it won't auto-scale — either swap for a larger
      bitmap or center it in the bigger dialog). The patcher already parses dialog templates
      (the DS_CENTER walk in `build()`), so it's the natural place to add this.

## Deliverable / installer (original CLAUDE.md goals)

- [ ] Copy the current patched binaries into `temp/staged/` (it still has the pre-scaling EXE + unpatched DLL): `RIPTEL.EXE` md5 `671eff3b…`, `Ripscrip.dll` md5 `fa8f38ec…`. Re-verify the full pipeline (launch, resize both ways, connect, mouse, cursor, Alt+Enter) in a clean prefix; record final MD5s in `research/reverse-engineering.md`.
- [ ] Finalize `PATCH.md` (end-user changelog) — already at repo root; confirm it reflects the shipped build.
- [ ] Build a new installer targeting `%LocalAppData%\Programs\RIPtel` (per-user, writable app dir). Seed the INIs (path-substituted `{INSTALLDIR}`). Add shortcuts for the help files (`RIPTEL.HLP`, `RIPSCRIP.HLP`) and an in-app shortcut that opens the RIPtel folder in Explorer.
- [ ] **Staging must CRLF-convert the human-readable `.txt` files.** The repo stores all `.txt`
      as **LF** (`.gitattributes`: `.txt` is normal text — including `_original/` readme/`*.TXT`;
      byte-exact still applies to binaries via LFS and to DOS-era app-data like `.rip/.fn/.ini`).
      So the **build/staging step that populates `temp/staged/`** (before the installer/packager
      run) must convert the shipped text files **LF→CRLF** for Windows — `license.txt`
      (ISC+rights notice), the original EULA as `license.old.txt`, any readme, etc. Do it in
      Python (`text.replace('\r\n','\n').replace('\n','\r\n')`), not sed.
- [ ] Convert `RIPtel/RIPSCRIP.HLP` → `docs/RIPSCRIP.html` (standalone: html/head/body; inline image assets as `data:` URLs).
- [ ] Convert `RIPtel/RIPTEL.HLP` → `docs/RIPTEL.html` (same, standalone with inlined images).
