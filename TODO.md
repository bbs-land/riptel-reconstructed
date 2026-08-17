# TODO

Open tasks. GFM checkboxes — check when complete, then move the entry to `DONE.md`.
Completed work is in `DONE.md`; RE/patch detail is in `research/reverse-engineering.md`;
the canonical patches are `_transform/scripts/patch_riptel.py` + `_transform/scripts/patch_ripscrip.py`.

Current build: **RIPTEL.EXE** md5 `e26c37d1` + **Ripscrip.dll** md5 `6a853409`, built by the
patcher scripts from `_original/files/`. `temp/staged/` is produced by
`./run/stage` and is current. The **installer** version comes from `version.json`;
nothing inside the binaries does (see Versioning).

## Bugs

- [ ] **Confirm the client mouse-cursor size at full-screen / various DPI** (user to check). The rest
      of the hot-field checklist is now verified headlessly — `.BMH` press-highlight, click firing the
      host command, and `1M` hover (highlight + status line) all behave correctly maximized. The OS
      cursor can't be captured by `import`, so its scaled size is the one item left to eyeball.
- [ ] Launch shows black background ~1 frame (self-corrects). **Explained, and content-driven:**
      `MENU.FN` runs `$RESET$` (clears to black) and nothing repaints until `BLUEFADE.FN` finishes
      — see `research/rip-startup/startup.md` §1. Pre-existing (stock does it too), not a
      regression from the windowed-launch/scaling work, and now slightly *more* visible since the
      `$COLORS$` fix means the slower 3,448 B gradient runs instead of the 151 B flat fill. Low
      priority; optional fix is a repaint after the init 4:3 snap. Deliberately NOT in the readme.
- [ ] Re-check the remaining unhooked `GetClientRect` sites in Ripscrip.dll for the same
      "engine sees the real window instead of the 1280×960 stage" class of bug that produced the
      full-screen status-line defect. Ten sites total; 0x10033ad8 (display) and 0x100410fb (font
      sizer) are hooked. Most likely next suspect: **0x10027aef** (fn 0x10027a90) sizes an offscreen
      DC/bitmap from the client rect and then scales by it — at 3440×1355 that both over-allocates
      and mis-scales. Probably the `RIP_GET_IMAGE`/port-capture path, so it may show up as wrong
      icon/port captures when maximized. Others: 0x100034f9 + 0x100188a2 (post-`GetParent` mapping),
      0x10012bdd (clip region for the window DC — window space, correct as-is), 0x10005f5d/0x10005f8b
      (init + window erase — window space), 0x100060b4/0x10006395 (640×350 bounds checks).

## Features

- [ ] Optional: explicit soft-blur pass on the upscale intermediate (currently HALFTONE downscale is the only blur).

## Versioning

`version.json` at the repo root is the single source of truth. `_transform/scripts/buildversion.py`
reads it and derives everything else; `run/stage` regenerates `_transform/installer/version.nsh`
(gitignored) from it on every build.

Already wired: the **installer** `VERSION` / `VERSIONNUM`. That is currently the only consumer.

**Explicitly NOT wired to `version.json`** — the **RIPscrip version reply**
(`RIPSCRIP030002`, the `RIPVER` constant in `patch_ripscrip.py`). That field is the RIPscrip
_language level_, not the application version; it stays at RIPscrip **3.0** with the revision
digits bumped 01→02 only so a host can distinguish this patched client from a stock one. An
earlier iteration derived it from the app version (`3.1.2` → `RIPSCRIP030102`) and was reverted;
`patch_ripscrip.py` now asserts the `RIPSCRIP03` prefix and the 14-byte length to stop it
recurring. Bump the trailing digits by hand if a future patch needs to be distinguishable.

(The RIPscrip spec-doc update for `RIPSCRIP030002` is **blocked on public release** — it is the
last item in this file.)

- [ ] **Review the hard-coded `"3.1"` application-version references — leave as-is for now.**
      They are deliberately untouched; the task is to _catalogue_ them, confirm each one really
      means the **application** version (as opposed to the RIPscrip language level or the driver
      version, which are separate numbers), and then decide **one at a time** whether it should be
      patched from `version.json` or left stock.
      Known site: the literal `"3.1"` in RIPTEL.EXE `.data` @VMA **0x43f330** (file 0x3cb30), in
      the identity cluster `"TeleGrafix Communications, Inc."` / `"RIPtel Visual Telnet"` /
      `"3.1"` / `"Win32"`. **Five** code sites load it: `0x408d8d`, plus the four About
      format-string branches `0x40a123` / `0x40a13c` / `0x40a160` / `0x40a179` (the
      registered/unregistered × with/without-Origin variants at 0x447d0c…0x447d9c). The About
      line reads `Version %s (registered) ... [Driver v%s]`, so the _same_ literal feeds every
      variant. `patch_riptel.py` asserts the bytes are still `3.1\0` so this can't drift silently.
      Constraint if it is ever patched: the slot is **3 bytes + 1 NUL**, so an in-place value must
      be ≤3 characters — `"3.1"` fits, `"3.1.2"` does not and would need the string relocated into
      the `.patch` section with all five pointers repointed.
      Also confirm what feeds the `[Driver v%s]` half (About shows `3.0.07`, but the only version
      literals in Ripscrip.dll are `3.00.04` and `1.0.4`, so it is computed somewhere) and whether
      `$TERMINFO(…)` exposes any of these.

## About dialog ("About RIPtel Visual Telnet")

Reached from **Help ▸ About RIPtel** (menu id `TGMENU_ABOUT`) and shown on first load.
**Completely separate from the license** (the license is a single ASCII C string in `.data`
@0x3d7b4; About is an **RT_DIALOG in `.rsrc`** whose copyright/address/contact text is stored
as **UTF-16 static-control captions**). Editing one never affects the other — verified: the
license replacement left About intact. At 192 DPI the window measured ~513×425 px.
Full control-by-control decode: `python3 _transform/scripts/dump_dialog.py _original/files/RIPTEL.EXE --id 490`.

**Corrected (2026-08-15):** the two templates are **not** registered vs. unregistered.
`DialogBoxParamA(hInst, 490, NULL, 0x40a012, 0)` @0x40a374 means **only id 490 is ever shown**;
id 2 is a near-identical older twin with no reference on this path (keep it in sync anyway, or
confirm it is dead before ignoring it). Registered vs. unregistered is decided at **runtime
inside the one dialog** — 0x40a101…0x40a1fa picks between four `.data` format strings
(0x447d9c / 0x447d70 / 0x447d38 / 0x447d0c) and fills control **502** (version line),
**504** (`Registered to:`) and **503** (serial). The registered name is already patched
(embed `"RIPtel User\0"` @0x447ca8; About name ptr @0x40a1e1).
Also corrected: the template has **no bitmap control** — items 22/23 are `SS_ETCHEDHORZ`
(a 209×1 divider) and `SS_BLACKFRAME` (a 218×88 box around the address block). So the RIPtel
logo is **not** a dialog control; it must be drawn by the dlgproc, which means the enlarge task
has to deal with it separately (there is nothing in the template to scale).

- [ ] **Update the About text content** (new wording — TBD). The captions are UTF-16 inside the
      dialog template; edit them there. Reference dumps are already captured (see DONE):
      `_transform/patch/about.490.old.bin` (live) and `about.2.old.bin` (twin).
- [ ] **YAML-driven string swaps (proposed mechanism).** For the small, _separate_ strings —
      the About UTF-16 captions (company, copyright year, address, phone/fax/web/email) and any
      small `.data` strings worth centralizing — drive replacements from a
      `_transform/patch/strings.yaml` map (`original: replacement`) that the patcher applies.
      Constraints to honor: - Encoding per target: **UTF-16LE** for `.rsrc` dialog captions, ASCII for `.data`. - **In-place when `new ≤ old`** (pad the slack — NUL for C strings; for dialog captions
      keep them NUL-terminated). If `new > old`, a caption grows the DLGTEMPLATE and shifts
      every following control → must **rebuild the template** (fix item count/offsets), not
      just overwrite. Prefer keeping replacements ≤ original length to stay in-place. - Match on the exact original string (optionally scoped by section/resource) so a value
      that appears in several dialogs is only swapped where intended. - Adds a `pyyaml` dependency (or use a trivial `key = value` file to avoid it). - Scope note: this is for the **About** (and other small separate strings). The license
      header is **not** a separate string — it's replaced wholesale via `license.new.bin`.
- [ ] **Enlarge the About dialog + its text ~50% in each dimension.** Scale the dialog
      template's `cx`/`cy` and every control's `x`/`y`/`cx`/`cy` by 1.5 (dialog units), and
      bump the dialog **font point size ~1.5×** (currently 10 pt MS Sans Serif) so the text
      itself is larger, not just the box. Template is **232×154 dialog units, 27 items**.
      Doable purely in place: scaling only rewrites existing `short` fields, so the template
      length never changes and no offsets shift (unlike a caption edit that grows). The
      patcher already walks dialog templates (the DS_CENTER pass in `build()`), and
      `_transform/scripts/dump_dialog.py` already has the full DLGTEMPLATE/DLGITEMTEMPLATE
      parser to lift. Note the logo is drawn by the dlgproc, not a control — scaling the
      template will not move or resize it.

## Deliverable / installer (original CLAUDE.md goals)

- [ ] Finalize `PATCH.md` (end-user changelog) — already at repo root; confirm it reflects the shipped build.
- [ ] **Build the installer.** The script is written and reviewable —
      `_transform/installer/riptel.nsi` (NSIS, per-user `%LOCALAPPDATA%\Programs\RIPtel`,
      `RequestExecutionLevel user`, HKCU only): payload from `temp/staged/`, INI seeding with
      `{INSTALLDIR}` resolved into `%LOCALAPPDATA%\VirtualStore\Windows\`, Start-menu shortcuts
      (app, RIPtel Help via winhlp32, **RIPtel Folder → Explorer**, Patch Notes, Uninstall),
      optional desktop shortcut, `telnet://` URL handler under HKCU, Add/Remove Programs entry,
      and an uninstaller. **It has never been compiled or run** — no NSIS toolchain in this
      environment (`makensis` absent; `nsis` is available via `apt` but that needs sudo). To
      finish: install NSIS, `makensis _transform/installer/riptel.nsi`, then
      test install/launch/uninstall in a clean Wine prefix (`freshprefix.sh` shows the shape).
      Unverified specifics to check on first build: the `${WordReplace}` INI-seeding loop,
      whether `winhlp32.exe` is present on the target (Windows 7+ ships it only as an optional
      download — may need a fallback), and that `File /r` picks up the empty `Files\` dir.
- [ ] **Build the distribution zip** — probably `run/dist`, alongside `run/stage`. Contents: 1. the generated installer (`temp/RIPtel-<VERSION>-setup.exe`) 2. `_transform/both/*` — license.txt, license.old.txt (these ship **both** here and inside
      `<INSTALLDIR>`, which is what `both/` means) 3. `_transform/outer/*` — files that ship **only** beside the installer and are never
      installed (currently empty; readme/FILE_ID.DIZ-style files would go here)
      Note `_transform/inner/*` is deliberately NOT in the zip — it is install-only, and reaches
      the user inside the installer payload. Same LF→CRLF rule as staging (see the overlay table
      in `research/reverse-engineering.md`); the zip should carry CRLF text so it reads correctly
      when unpacked on Windows. Name it to match `version.json` (e.g. `RIPtel-3.1.2-patched.zip`).
      Blocked on the installer actually compiling (item above).
- [ ] Convert `RIPTEL.HLP` → `docs/RIPTEL.html` (standalone: html/head/body; inline image assets
      as `data:` URLs). **This is the only one of the three `.HLP` files that is actually WinHelp**
      (magic 0x00035f3f, 347 KB, internal files `|SYSTEM |TOPIC |FONT |CTXOMAP |KWBTREE |KWDATA
|KWMAP |TTLBTREE`). Needs a real WinHelp reader: B+tree directory → `|TOPIC` (LZ77 +
      phrase compression) → RTF-ish topic text → `|bm*` bitmaps. No decompiler is installed
      (`helpdeco` absent, `nsis`/`innoextract`-style tooling absent); either add one or write the
      reader. Not started — a half-working converter is worse than none.
- [x] ~~Convert `RIPSCRIP.HLP` → `docs/RIPSCRIP.html`~~ — **premise was wrong, dropped.**
      `RIPSCRIP.HLP` and `MESSAGES.HLP` are _not_ WinHelp and are not user-facing documentation:
      they are TeleGrafix "RIPscrip Help File Resource" indexed **string tables** (same container
      family as `riptel.pho`). Nothing to render as a help page. See DONE / research for the format
      and `_transform/scripts/dump_hlpres.py` to read them.
      ⚠ Knock-on: the installer must **not** create a Start-menu shortcut for `RIPSCRIP.HLP` —
      WinHelp/`hh.exe` cannot open it. Only `RIPTEL.HLP` is a real help file.

---

## After public release (do these LAST)

Gated on the patched build actually being published — `RIPSCRIP030002` should not be documented
as a value "in the wild" before it is.

- [ ] **Update the RIPscrip spec docs** (separate repo: `bbs-land/remote-imaging-protocol`, local
      checkout `~/src/github.com/bbs-land/remote-imaging-protocol/version/3.0/ripscrip/`) for the
      auto-sense reply / `$RIPVER$` string. Three things to land: 1. **`RIPSCRIP030001` is the last official RIPtel value**, and **`RIPSCRIP030002` is this
      patched build** — i.e. `…0002` becomes the newest value in the wild. Worth stating that
      the revision digits identify the _implementation_, not a language-level change: both are
      RIPscrip 3.0 and understand the same commands. 2. **Correction to the current text.** `1.0-introduction.md:49` and
      `1.1-protocol-and-command-hierarchy.md:238` present `RIPSCRIP03000` (13 bytes) as "the
      reply RIPtel's own FAQ documents", contrasted against SyncTERM's 14-byte
      `RIPSCRIP030001`. The canonical binary answers **`RIPSCRIP030001`** — SyncTERM matches
      RIPtel exactly, and the 13-byte form is a RIPTEL.HLP documentation error, not a second
      real reply. The "match on the `RIPSCRIP03` prefix" advice at
      `1.1-protocol-and-command-hierarchy.md:241` still stands (and matters more now). 3. **The parameterized query variants**, currently undocumented there: `ESC[!` / `ESC[0!` →
      bare 14 bytes, `ESC[1!` / `ESC[2!` → no reply, `ESC[3!` → the same string with `\r\n`
      appended (16 bytes), `ESC[4!`+ → no reply. Verified against the canonical binary; see the
      RIPscrip version reply section of `research/reverse-engineering.md` for the addresses and
      the test-harness reply-lag trap.
- [ ] **Update the spec on `<<IF>>` comparison semantics — now resolved, no longer a hypothesis.**
      `5.2-templates-and-conditionals.md` says lexical-vs-numeric cannot be distinguished from the
      corpus, because for 16/256/65536 the two agree. It is **numeric with 32-bit truncation**:
      with `$COLORS$` = `"4294967296"` (2^32) the driver reports it **equal to `"0"`** and `<"1"`,
      which no lexical comparison could do. Also undocumented there: `<<IF>>` requires a
      **variable** on the left-hand side — a literal (`<<IF "65536"<"256">>`) raises the modal
      *"Invalid variable name in IF pre-processor expression"* and blocks the engine. And
      `$COLORS$` genuinely returns 2^32 on 32-bpp hardware, which overflows that comparison — the
      shipped `<<IF $COLORS$<"256">>` background test is broken on every modern display as a
      result. Full evidence + probe transcripts: `research/rip-startup/startup.md` §8.
      (Not release-blocked, unlike the `RIPSCRIP030002` item — this one is a plain spec
      correction and could land any time.)
- [ ] **Update/clarify the spec on palette behaviour — the 3.0 driver differs from 1.54.**
      Not release-blocked. Full evidence, probe transcripts and re-runnable harnesses:
      `research/color-palettes.md` (+ `research/assets/`). Points to land:
      1. **`1.54/2.0-colors-and-attributes.md`, RIP_SET_PALETTE** claims a palette change makes
         *"any colors on the screen … instantly switch to the new color set"* and that *"you may
         obtain color cycling effects by using this command"*. **Neither is true of the 3.0
         driver.** The palette is consumed when a primitive is rasterised; the canvas then holds
         resolved RGB. Verified: forcing a full repaint (maximise *and* restore, both scales
         re-presented) changes nothing — only re-issuing the drawing commands does.
         **Palette-cycling animation does not work at all.** The 1.54 text describes EGA hardware
         behaviour that a Windows DIB implementation cannot reproduce.
      2. **Bitmaps are wholly independent of the RIP palette.** They carry their own colour table
         and never consult it — unaffected by a palette change, by a repaint, or by reloading with
         a different palette in force. Verified index-by-index (16/16 → 0/16 against a native-bar
         control) with `TESTEGA.BMP`, whose palette is exactly the default RIP 16. Worth an
         explicit note because every shipped `ICONS/*.BMP` uses the EGA 16 at 0-15 in the engine's
         default order, so an image *looking* right proves nothing.
      3. **One table, not two.** `!|Q`/`!|a` (the "16-colour Desktop Palette") and `!|D`/`!|d`
         (the 256-entry Drawing Palette) write the same structure — the 16-colour set is entries
         0-15. A 3.x `!|D` on 0-15 recolours 1.54-style content and vice versa.
      4. **Default 256 layout:** EGA 16 at **0-15** (not at the end), greyscale ramp from 16, then
         an RGB colour cube — the classic VGA arrangement.
      5. **`!|*` restores the default palette; `M08` does not reset it.** The 1.54 spec says
         RIP_RESET_WINDOWS restores the default 16-colour palette; it restores the whole 256 too.
      6. All of the above reproduced on **100% stock binaries**, so it is engine behaviour and not
         an artefact of this project's patches.
- [ ] **Make repository public** - Make the `bbs-land/riptel-reconstructed` project public.
