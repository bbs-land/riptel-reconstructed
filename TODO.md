# TODO

Open tasks. GFM checkboxes — check when complete, then move the entry to `DONE.md`.
Completed work is in `DONE.md`; RE/patch detail is in `research/reverse-engineering.md`;
the canonical patches are `_transform/scripts/patch_riptel.py` + `_transform/scripts/patch_ripscrip.py`.

Entries prefixed **DEFERRED** are decided-not-to-do-now, kept for the evidence rather than as work:
per `README.md`, behaviour that only misbehaves under Wine and is fine on native Windows is not
patched. The bar is "usable as a RIPscrip 2/3 reference", not "fix every 1997 defect".

Current build: **RIPTEL.EXE** md5 `a9cfc5fa` + **Ripscrip.dll** md5 `4c121fa5`, built by the
patcher scripts from `_original/files/`. `temp/staged/` is current (`./run/stage`) and carries
the paced wipes from `_transform/inner/ICONS/`. `temp/riptel/` is the ready-to-run portable copy of the
same payload, built by `./run/portable` — no installer, no `%WINDIR%` step, and no directory named
in any shipped file (see `research/reverse-engineering.md`, "The portable copy"). ⚠ The frame-pacing work in these two binaries is **not yet
verified by measurement** — see Performance below before committing them. The **installer** version comes from `version.json`;
nothing inside the binaries does (see Versioning).

## Bugs

- [x] **Terminal renders CP1252 instead of CP437 — the portable copy never registers
      `Ripscrip.ttf`.** FIXED — `load_font` in `patch_riptel.py` calls
      `AddFontResourceExA(<exe dir>\Ripscrip.ttf, FR_PRIVATE, 0)`. Verified with `%WINDIR%\Fonts`
      empty and no registry entry: the character grid is **pixel-identical** (0 px) to the
      font-installed render, vs 22,277 px against the broken one. Move to DONE.md.
      Superseded detail below kept until then. DigitalMan's report, confirmed; **not** a Synchronet detection bug.
      Full evidence, format notes and the ruled-out paths: `research/cp437-terminal-font.md`.
      Probe: `research/assets/tncp437.py` (local listener + browser reference).
      - **Cause.** Neither binary calls `AddFontResourceA`, so `Ripscrip.ttf` must be
        **system-registered**; shipping it in the program folder does nothing. The original
        Wise installer registered it (`%WINDIR%\Fonts` + `HKLM\…\CurrentVersion\Fonts` ->
        `ripscrip`, see `install-findings.md` §5/§7.5). `run/portable` does not, and
        `INSTALL.txt` says "nothing to register" — so **we introduced this**.
      - **Measured, single variable** (same INIs, unpatched DLL): font unregistered ->
        `0xE0`-`0xFF` render `à á â …`; registered -> `α ß Γ …`. **40,871 px** differ.
      - **Fix direction.** Per-user registration needs no elevation on Win10 1809+:
        copy to `%LocalAppData%\Microsoft\Windows\Fonts` + `HKCU\…\CurrentVersion\Fonts`
        (`install-findings.md` §7.5). But that is **not portable** — it writes outside the
        folder, which is the one thing the portable build promises not to do. Decide between:
        a first-run registration step, `AddFontResourceExA(…, FR_PRIVATE)` injected into the
        patcher (app-local, nothing written outside the folder — probably the right answer for
        a portable build), or documenting the manual install. Whatever is chosen, `INSTALL.txt`
        and `PATCH.md` must stop claiming there is nothing to register.
      - ⚠ **Do not reach for the GDI charset argument.** Both `CreateFontA(…, "RIPScrip")`
        sites were patched to `OEM_CHARSET` and changed **zero pixels** (md5-identical
        screenshots): `0x100476b6` / file `0x046aa1` (`ANSI_CHARSET`) and `0x100487fa` /
        file `0x047be4` (`SYMBOL_CHARSET`). Wine derives the code page from the *resolved*
        font, not the request.

- [ ] **Terminal glyphs missing even with the font registered — the app uses the wrong font
      file.** `FONTS/RIPscrip.maf` (MicroANSI bitmap, 30 fonts) contains a **complete and
      correct** CP437 set, control range included, with `τ`/`φ` in the right cells. The
      TrueType font that actually renders has **no outlines** for `0x01`-`0x13`, `0x16`-`0x1F`,
      `0x7F`, `0x9E`, `0xA9`, `0xB0`-`0xDF` and most of `0xE0`-`0xFE`; `0xE7` comes out `ç`
      (want `τ`) and `0xED` comes out `ø` (want `φ`). The box drawing appears anyway, from a
      fallback face — which is why its vertical metrics do not match the surrounding text.
      - Not yet traced: which path selects the TTF over the MAF, and whether the MAF is used
        at all in 3.1. Leads: `ripDefaultAnsiFont`, `ripCacheAnsiFonts`, `ripAnsiEmulation`,
        the "Illegal character set" switch default at `0x1001795a`, and RIPTEL.EXE's
        `RIP_GetFontData` import.
      - Worth doing for a **reference** implementation: the terminal side is exactly the kind
        of behaviour this build exists to compare against.

- [ ] **Give the un-owned popup windows a real owner (and the dialog window type).** Small,
      contained, and worth doing on its own merits: an un-owned top-level popup is wrong regardless
      of window manager, and these are the ones a user can actually meet.
      Inventory + owners: `research/modal-windows.md`.
      - **Dialog 303 "Connecting to System"** — `CreateDialogParamA` @`0x417261` passes
        `hWndParent = 0`. **Modeless *and* un-owned.** Pass the main window (`[0x44f55c]`) instead.
        This is the one that visibly drifts and loses z-order.
      - **Dialog 490 (startup splash)** — `CreateDialogParamA` @`0x40a37a`, same `push 0` owner.
        Same fix. (Note 490 is the *splash*; the modal Help ▸ About is id 2 @`0x40a003` and is
        already owned — see the re-corrected note in the About section below.)
      - **`0x10028237` "Session Paused" / "Hit any key to continue"** (Ripscrip.dll) — the one
        NULL-owner `MessageBoxA` that is genuinely user-facing rather than a developer diagnostic.
        Owner is available as `[inst+0x66]`.
      - Both `CreateDialogParamA` sites push a literal `0`, so this is a 4-byte immediate swap each,
        the same shape as the `lpDefault` repointing already in `patch_riptel.py`.
      - ⚠ **Not** a fix for the lost-modal symptom (that is the WM — see below). Judge it on
        "un-owned popups are wrong", and verify only that nothing regresses.
      - **Deliberately NOT in scope:** the other ~229 NULL-owner `MessageBoxA` sites (7 EXE, 223
        DLL). They are developer diagnostics — captions like `dibBitmapToDIB()`, `show_bmp_file()`,
        and seven that use a **build path** (`C:\src\rip3\dll32\Images\DibShow.cpp`). They
        should never fire in normal use; sweeping them buys nothing for reference/testing work.

- [ ] **DEFERRED — modals not centred / lost behind the main window is a Wine + COSMIC issue.**
      Measured 2026-09-07; full evidence in `research/modal-windows.md`. Deferred under the
      "Wine-only misbehaviour is not patched" rule in `README.md`.
      - **Not** DPI: reproduced identically at 96 DPI (only the box size changes).
      - **Not** the app: the shipped build sets `DS_CENTER` on **all 34** templates, and Wine
        already tags the boxes `WM_TRANSIENT_FOR` = main window +
        `_NET_WM_WINDOW_TYPE_DIALOG`. On a bare `Xephyr` with **no WM** the box is correctly
        screen-centred.
      - **It is the WM:** COSMIC's `Smithay X WM` raises the parent over its own transient child,
        and **rejects** `_NET_WM_STATE_ABOVE` and `_NET_WM_STATE_MODAL` despite advertising both in
        `_NET_SUPPORTED`. Same WM behaviour that defeated the `snap43` Y pull-up.
      - ⚠ **`MB_TOPMOST`/`MB_SETFOREGROUND` would not help** — `MB_TOPMOST` is Wine requesting
        `_NET_WM_STATE_ABOVE`, which this WM ignores. Do not spend a patch on it.
      - To close: confirm on native Windows (expected fine — a disabled owner flashes its modal and
        keeps it in front). If so, delete this entry rather than patching anything.
      - Note for whoever revisits: the comdlg32 dialogs (`PrintDlgA` `0x40cf51`,
        `GetOpenFileNameA` `0x418a66`, `GetSaveFileNameA` `0x418a5f`, all reached via `ff25`
        thunks) place themselves from their owner field and are outside the `DS_CENTER`
        pass entirely, so they could never have been fixed that way.

## Performance

- [ ] **Test `RIP_BAUD_EMULATION` (maintainer wants this).** First attempt stalled the engine
      outright: `!|3e2GW0` (115200) injected into WIPE19 meant the wipe never ran at all. The
      encoding was **correct** — the wipe header's `!|J10` sets base math to 36, and `2GW0` is
      115,200 as a MegaNum (it would be 591,872 as an UltraNum) — so the fault is not the number.
      Most likely `!|3e` is simply not implemented and the parser then mis-consumes the rest of
      the file. Cheapest next probe: `!|3e0000` alone (a no-op rate) on a SHORT wipe, to find out
      whether the command is parsed at all before blaming the rate value.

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

⚠ **Re-corrected (2026-09-07) — the 2026-08-15 reading was wrong, and it matters for the tasks
below.** It took `0x40a374` for `DialogBoxParamA(hInst, 490, NULL, 0x40a012, 0)` and concluded
"only id 490 is ever shown; id 2 is a dead twin". Both halves are wrong: `0x40a374` is the
`push 0x1ea` *inside* a **`CreateDialogParamA`** sequence, and the `push 0` just before it is the
**owner**, not a template argument. **Both dialogs are live, on different paths, sharing dlgproc
`0x40a012`:**
- **id 490** — `CreateDialogParamA` @`0x40a37a`, **modeless with a NULL owner**: the *startup
  splash* (this is the box that sits on screen while the title still says "(Initializing)").
- **id 2** — `DialogBoxParamA` @`0x40a003`, properly modal and owned: *Help ▸ About*.

So "Update the About text" and "Enlarge the About dialog" below must be applied to **both**
templates, or the two paths will diverge. Full inventory with owners:
`research/modal-windows.md`.

Registered vs. unregistered is decided at **runtime inside the dialog** — 0x40a101…0x40a1fa picks between four `.data` format strings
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
      `RequestExecutionLevel user`, HKCU only): payload from `temp/staged/`, Start-menu shortcuts
      (app, RIPtel Help via winhlp32, **RIPtel Folder → Explorer**, Patch Notes, Uninstall),
      optional desktop shortcut, `telnet://` URL handler under HKCU, Add/Remove Programs entry,
      and an uninstaller. **It has never been compiled or run** — no NSIS toolchain in this
      environment (`makensis` absent; `nsis` is available via `apt` but that needs sudo). To
      finish: install NSIS, `makensis _transform/installer/riptel.nsi`, then
      test install/launch/uninstall in a clean Wine prefix (`freshprefix.sh` shows the shape).
      Unverified specifics to check on first build: whether `winhlp32.exe` is present on the
      target (Windows 7+ ships it only as an optional download — may need a fallback), and that
      `File /r` picks up the empty `Files\` dir.
      - ⚠ **The .nsi still contains the OLD INI handling and must be updated first.** It seeds
        path-substituted INIs into `%LOCALAPPDATA%\VirtualStore\Windows\` via a `${WordReplace}`
        loop. That is now **wrong on both counts**: the patched binaries read/write their INIs
        next to `RIPTEL.EXE` (so nothing belongs in VirtualStore or `%WINDIR%`), and writing
        `Path` / `DownloadDir` / `UploadDir` / `DLLPATH` at all would **re-pin the install** and
        break if the user moves the folder — the same failure that produced
        "Can't open help file MESSAGES.HLP" during testing. Drop the seeding loop entirely and
        ship the INIs the way `./run/portable` does (location keys stripped); see
        `research/install-findings.md` §7.1's superseding note and `run/portable` itself.
      - Since the app is now fully portable, consider whether the installer is even the primary
        deliverable, or whether the zip of `temp/riptel/` is.
- [ ] **Build the distribution zip** — probably `run/dist`, alongside `run/stage`. Contents: 1. the generated installer (`temp/RIPtel-<VERSION>-setup.exe`) 2. `_transform/both/*` — license.txt, license.original.txt (these ship **both** here and inside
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
- [ ] **Spec: a text-variable command must be the LAST command on its line.** `1.1` (protocol &
      command hierarchy) documents that several commands may be chained on one line with `|`, and
      `1.2` notes in passing that "a text string is likewise always last and never number-encoded"
      — but the *consequence* for line composition is never stated where a reader composing a
      stream would look. Because the text argument of `!|1<ESC><res:4>` runs to end of line, a
      text-variable command can be **appended after** other commands (the corpus does this:
      `|10000$COMPAT$`, `|10000$DTW$`, `|10000$COFF$`, `|10000$RESET(OVERFLOW)$` all occur
      mid-line) but **nothing may follow it on that line**. Worth an explicit sentence in the
      §1.1 syntax rules, cross-referenced from `5.1-text-variables.md`.
      Found while pacing the wipe overlay (`_transform/scripts/pace_wipes.py`), where the choice
      was whether `$D(n)$` had to occupy its own line — it does not; the shipped corpus simply
      always writes it that way (`SHADOW.FN`).
- [ ] **Spec: `$D(1)$` is NOT used by the wipes — two evidence citations are wrong.**
      `5.1-text-variables.md` calls `$D(1)$` "the single most-used variable in the demo corpus
      (197 uses, pacing the wipe effects)" and cites `corpus (SHADOW.FN, WIPE*.FN)`;
      `5.5-file-transfer-and-queries.md` similarly calls it "the heartbeat of every wipe
      animation". Verified against the shipped payload: all 197 occurrences are in **`SHADOW.FN`
      (176)** and **`SPECLEFX.RIP` (21)** — **zero** in any `WIPE*.FN`. The wipes carry no pacing
      at all; stock RIPtel's wipe duration came entirely from per-step repaint cost, which is why
      they run near-instantly once painting is throttled. Also worth recording that `$D(n)$` is in
      60ths of a second (so `$D(1)$` ≈ 16.67 ms), and that `RIP_BAUD_EMULATION` (level 3, `e`)
      appears nowhere in the payload or INIs.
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
      2. **Paletted bitmaps ARE resolved through the RIP palette, at load time.** ⚠ This point
         previously said the opposite; that was wrong and is corrected in
         `research/image-loading.md`. A 4/8-bpp BMP is nearest-RGB matched into whatever palette
         is active when it loads; only a 24-bit BMP (pixel-exact) or a load with flag 2 (commit
         the file's palette) escapes it. The earlier "bitmaps keep their own colours" reading came
         from testing with `TESTEGA.BMP`, whose palette *is* the default RIP 16 — making the remap
         the identity function. Worth an explicit note because every shipped `ICONS/*.BMP` uses the
         EGA 16 at 0-15 in the engine's default order, so an image *looking* right proves nothing.
      3. **One table, not two.** `!|Q`/`!|a` (the "16-colour Desktop Palette") and `!|D`/`!|d`
         (the 256-entry Drawing Palette) write the same structure — the 16-colour set is entries
         0-15. A 3.x `!|D` on 0-15 recolours 1.54-style content and vice versa.
      4. **Default 256 layout:** EGA 16 at **0-15** (not at the end), greyscale ramp from 16, then
         an RGB colour cube — the classic VGA arrangement.
      5. **`!|*` restores the default palette; `M08` does not reset it.** The 1.54 spec says
         RIP_RESET_WINDOWS restores the default 16-colour palette; it restores the whole 256 too.
      6. All of the above reproduced on **100% stock binaries**, so it is engine behaviour and not
         an artefact of this project's patches.
- [ ] **Update/clarify the spec on image loading — BMP, JPEG and PNG.**
      Not release-blocked. Full evidence, measurements and re-runnable harnesses:
      `research/image-loading.md` (+ `research/assets/make_imgtests.py`). Points to land:
      1. **Everything except a 24-bit BMP is quantised to the active RIP 256-colour palette at
         load time** — paletted BMPs *and* JPEGs alike, and it happens even though the device is
         32-bit and `$COLORS$` reports 16777216. Measured against a self-built nearest-neighbour
         reference: 24-bit BMP **100.0% pixel-exact**; 8-bpp BMP 8.6%; JPEG q95 7.2%. All three
         quantising paths land on the *same* wrong values (170→168, 85→84, (40,40,48)→(52,52,52)),
         which are default-palette entries. **And it is the *live* palette, not a fixed internal
         table** — changing the palette with `!|D` moves **88.6%** of a JPEG's pixels
         (positive control, 8-bpp BMP: 93.2%; negative control, 24-bit BMP: **0**). Having no
         palette of its own is exactly why a JPEG cannot escape: there is no `!|1b` flag 2
         equivalent, and `RIP_IMAGE_STYLE` flag 8 is documented as ignored for JPEGs, so **a host
         has no way to obtain a full-fidelity JPEG.** The counter-intuitive asymmetry is worth
         stating in the spec: a 24-bit BMP and a JPEG carry the same kind of data (24-bit RGB, no
         palette), yet the BMP is pixel-exact and the JPEG is quantised — the difference is the
         code path, not the data. For full-fidelity photographic artwork, ship a 24-bit BMP.
         This also contradicts the flag-2 prose in `4.0-icons-and-bitmaps.md`, which says that on
         a terminal "already running in a 32K, 64K or 24-bit color mode … there are more than
         plenty colors to represent the bitmap perfectly" and the palette is therefore ignored.
         The shipping driver quantises anyway.
      1b. **The remap is a nearest-RGB colour match, not index passthrough**, and `!|D` can only
         write palette entries **0-63** (a write with `start=128` is accepted and silently does
         nothing; pacing, chunk size and framing make no difference). Both proven with a file whose
         colour table is byte-identical to the engine default: after greying entries 0-63 its cells
         do NOT come out grey (8/64), they re-match to the nearest surviving colour (`0000a8` ->
         `2800a8`, `00a800` -> `28b400`), while flag 2 makes the image immune. Consequence worth
         stating: a host **cannot** drive the terminal into a chosen 256-colour gamut, and 64 is the
         size of the EGA master that `!|Q`/`!|a` already index. Also: the default entries 0-63 are
         **not** the EGA 64 master - it is the classic VGA layout (16 EGA, 16 greys, cube from 32),
         and the EGA 16 use `a8`/`54`, not `aa`/`55`, which is where every `170->168` shift comes from.
      2. **`RIP_LOAD_BITMAP` flag 2 commits only the first 236 palette entries** (236 = 256 − 20,
         Windows' reserved static colours). Indices 236-255 are nearest-matched into the committed
         0-235 set — verified entry-by-entry with a 256-cell index probe. Authored art should stay
         at ≤236 colours or ship as 24-bit. A 4-bpp BMP + flag 2 is 100.0% exact.
      3. **Flag 4 (auto-dither) is a no-op** on a modern display — byte-identical output with and
         without, on both 8-bpp and 24-bit sources.
      4. **`(x1,y1) = 0,0` ("verbatim") is in DEVICE pixels and ignores the world frame.** The
         spec says the bitmap "is shown verbatim in whatever resolution of the disk based file"
         without saying which coordinate space that is. Proven: the same source under world
         640×480 and world 2560×1920 renders at identical device size. The destination rectangle,
         when non-zero, *is* in world units. An oversized verbatim image is **clipped silently**,
         not scaled — the likely cause of "large images don't load" reports. Worth spelling out
         *why*, because the origin is in range and nothing looks out of bounds: in verbatim mode
         the destination **extent** is not in the command at all, it comes from the file's own
         pixel dimensions applied in device space, so a 1920×1440 file at `(0,0)` implies a
         1920×1440 destination on a 1280×960 canvas. Verified pixel-identical to the source's
         top-left 1280×960 crop.
         **Add authoring guidance: always pass a destination rectangle.** Verbatim mode is
         resolution-*dependent* placement — the very thing the 2.0 world frame exists to avoid —
         so the same file covers a different fraction of the screen on every terminal and is
         cropped rather than fitted on a small one. The corpus agrees unanimously: **69 of 69**
         `!|1b` uses give an explicit rectangle, **0** use verbatim.
         ⚠ **And fix an outright error in `4.0-icons-and-bitmaps.md`**, which claims "menu scenes
         place TELBUT.BMP button skins with `(x1,y1)` zero for verbatim size". They do not —
         `MENU.MNU` uses `!|1b3Y7YCCAY0000000000TELBUT.BMP`, `x1,y1` = `CCAY`. No shipped file
         places a bitmap verbatim, so that sentence should be replaced with the census above.
      5. **The world frame does not affect a full-stage image at all** — byte-identical renders
         across five different world frames. Worth stating explicitly; it follows from `!|f` being
         a pure coordinate mapping but is easy to assume otherwise. Also confirmed live: the
         default frame after `!|*` really is **640×350** (`$WORLDW$`/`$WORLDH$` query).
      6. **1-component (grayscale/"GrayPEG") JPEG renders as colour garbage.** A 3-component JPEG
         with R=G=B renders correctly; the same picture as true grayscale is corrupted (2.5% exact,
         max delta 255 — greys emerge as teal, blue, RGB noise). The white paper advertises GrayPEG
         support; none of the 7 shipped JPEGs is grayscale, so the path was never exercised. Hosts
         should convert to 3-component. **Progressive JPEG works** — it was the a-priori suspect
         and is not the problem.
      7. **PNG is not supported and fails completely silently** through both `!|1p` and `!|1b` —
         no error box, no modal, nothing on the wire. **Missing files also fail silently**, which
         contradicts the spec text for both `RIP_LOAD_BITMAP` and `RIP_LOAD_ICON` ("a box should be
         displayed on screen indicating that the given bitmap could not be loaded"). A host cannot
         distinguish "asset missing" from "asset is black".
      8. **Scaling is nearest-neighbour** (`StretchBlt`/`COLORONCOLOR`), provably: a 24-bit BMP
         matches a nearest-neighbour resize with max delta 0.
      9. The grayscale-JPEG corruption and the flag-2 palette commit both reproduce on **100%
         stock binaries**.
- [ ] **Make repository public** - Make the `bbs-land/riptel-reconstructed` project public.


## Deferred Bugs

The following bugs are deferred and may or may not be dealt with at a later date and time.  They are 
not high priority.

- [ ] **Resizing during a transition animation corrupts the canvas.** Repro (automated, reliable —
      `scratchpad/repro.py`, no connection needed, demos are local): maximize → Demos → Commands →
      Buttons (wait for the full render) → click Back (top-right, yellow) → un-maximize 500 ms
      later. 1 s after the resize the canvas shows the Buttons page and the Commands page
      composited at the wrong scale with a large black region. It **self-heals** ~10 s later once
      the transition finishes and a full present runs, so it is transient corruption of the
      *presented frames*, not of the canvas.
      - **Measured cause: stale present geometry, NOT the scratch bitmap and NOT the XOR path.**
        In the broken frame the content begins at window **x = 814**, which is the *maximized*
        4:3 letterbox offset (817); the windowed stage starts at x = 0. So frames drawn during the
        rest of the animation still use the pre-resize letterbox origin.
      - **What the "animation" actually is:** `TELCMDS.RET` ends with
        `<<IF $TGMENU_WIPES$="1">>$>WIPE$RAND(24,2,4)$.FN$` — it picks one of 24 `WIPE*.FN` files
        **at random**, so the transition differs run to run. Each wipe is a scripted list of
        region-copy ops (`!|1g…|2C…` per line) operating on a drawing **port** (`!|2s000`, port 0;
        the port itself is built by `TELPORT.FN`, "full-screen drawing port"). So the wipe reveals
        the already-drawn new menu by copying regions — which is why every step of it can be wrong
        and why it takes seconds. Not baud-paced: `RIP_BAUD_EMULATION` (level 3, `e`, `rate_val:4`)
        exists in the spec but appears **nowhere** in the shipped payload or the INIs.
      - **0x10027aef — NOT cleanly ruled out (earlier note was too strong).** Hooking it to the
        pinned stage left the x = 814 offset byte-identical, but the port/scratch surface is
        allocated *before* the resize, so the hook can only affect surfaces created afterwards.
        The test therefore cannot separate "wrong idea" from "right idea, applied too late". To
        settle it, the port would have to be re-created (or re-sized) on WM_SIZE as well.
      - **Dense sampling (52 frames @ 0.25 s) settles the shape of it:** the frame content changes
        on essentially every sample for ~13 s after the resize, with the left edge of drawn content
        pinned at **x = 816 in 51 of 52 samples**; at t = 13.47 s it snaps to x = 0 and is clean.
        So the animation keeps rendering wrongly for its *entire remaining duration* — this is not
        a single stuck frame at the moment of the size change.
      - ⚠ **Therefore "pause across the resize, then resume" is NOT sufficient** — it would have to
        stay paused for the whole rest of the animation, and there is no animation-complete signal.
        Worth noting `G_RESIZING` could not be reused as-is anyway: it hangs off
        WM_ENTERSIZEMOVE/EXITSIZEMOVE and a maximize/restore never goes through those.
      - ✅ **SETTLED — it is a cached WINDOW-space origin, not stage-space content.** Method: pin
        the wipe (the randomness is what made every earlier result ambiguous) by replacing the
        selection line in the **prefix copy** of `TELCMDS.RET` with `$>WIPE19.FN$` — WIPE19 is the
        longest wipe at 29,217 B / 332 lines vs 782 B / 25 lines for the short ones, a 37× spread,
        so the resize reliably lands inside it. (Restore the file afterwards; `_original/` is never
        touched.) Then restore to two different widths and compare where the content edge lands:

        | restore width | trials | content edge | stage-space would predict |
        |---|---|---|---|
        | 1280 | 3/3 corrupt | **816** | 816 |
        | 1700 | 3/3 corrupt | **816** | 1084 (816 × 1700/1280) |

        The edge does **not** move with the destination, so it is not stage/port content — it is
        the *maximized* 4:3 letterbox origin (817) cached in window space and never refreshed.
      - ⇒ **Resizing or rescaling the drawing ports will NOT fix this**, and neither will pinning
        port allocations to the stage. The fix is to refresh/recompute the cached present origin
        when the window size changes — which points straight at the swallowed-WM_SIZE lead below,
        and at hooking WM_SYSCOMMAND (SC_RESTORE 0xF120 / SC_MAXIMIZE 0xF030), the one signal that
        fires for the title-bar button, caption double-click and the system menu alike.
      - An earlier 8-trial run at 1700 that came back all-clean was **wipe-size luck**, not a
        geometry effect: with random selection most draws are the 25-line wipes, which finish
        before the resize can matter. Do not repeat that experiment without pinning the wipe.
      - **Strong lead — `wndproc_hook` SWALLOWS WM_SIZE.** In the not-dragging path `wmsize` calls
        `snap43` and then `xor eax,eax / ret 16`: it never tail-jumps the original wndproc
        (0x407345). So on a maximize/restore — which sends WM_SIZE but *no*
        WM_ENTERSIZEMOVE/EXITSIZEMOVE — the app's own resize handling never runs, and neither the
        EXE nor the engine is ever told the window changed. Anything the engine caches from the
        window (a port allocated off the client rect, a letterbox origin) therefore has no
        opportunity to refresh, which fits "every wipe frame keeps the pre-resize geometry".
        ⚠ Swallowing it may well be deliberate — forwarding WM_SIZE could make the engine realloc
        its canvas, which the pinned-stage design exists to avoid ("avoids losing live content on
        canvas realloc"). Test forwarding it, but watch for canvas loss.
        ⚠ **Still true after the full-screen fix**, but note the maximize path changed: `snap43`
        now returns immediately when `WS_MAXIMIZE` is set (see `DONE.md`), so on a
        maximize/restore `wmsize` swallows WM_SIZE *and* does no `MoveWindow` — the window keeps
        the WM's geometry. That removes a size change the old code introduced, but it does not
        notify the engine either, so this lead is unaffected.
      - Note a window **move** also raises WM_ENTERSIZEMOVE/EXITSIZEMOVE, so it sets G_RESIZING
        (presents skipped during the drag) and on release runs `snap43` + `InvalidateRect(NULL)` —
        i.e. **moving the window forces the full clean repaint and would clear the corruption**.
        Worth knowing when reproducing by hand: move the window after the resize and the evidence
        disappears.
      - Next: find what draws during a transition that does not recompute its geometry — a
        canvas→window blit path that is neither `present_hook` nor one of the 5 incremental sites
        already redirected to InvalidateRect.
      - ⚠ Harness caveats: **the Back button picks a random transition each time**, so comparing
        the *pattern* of corruption between two single runs proves nothing — compare invariants
        (the pinned offset) or run many trials. And full-window `get_image` polling is ~5 MB per
        sample and does perturb timing; sample a thin strip when the timing matters.

## To Review

From DigitalMan:

- [x] DigitalMan: that riptel doesn't seem to be rendering CP437 chars correctly.
      **Confirmed, diagnosed, two bugs — see Bugs above and `research/cp437-terminal-font.md`.**
      Not a Synchronet detection bug; reproduces against a local listener with no BBS involved.
- DigitalMan: The VT102 checkbox in the dialing directory doesn't seem to do anything
- DigitalMan: I don't understand why "End of line" is configurable (CR or CR & LF) - that Telnet protocol requires that the enter key send CR/NUL or CR/LF - always
- DigitalMan> Anyway ran it, it's still a hunk of junk
- * DigitalMan shrugs :-)
- DigitalMan: I love how you click Questions->Telnet, and it opens in a browser: https://www.microsoft.com/en-US/windows/end-of-support
