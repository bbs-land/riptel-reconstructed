# Baked-in RIP scenes — search result

**Question asked:** the start-up screen looks like a demo RIP scene loaded straight into the
client area, so is there an embedded `!|J10…` RIP script compiled into `RIPTEL.EXE` (and possibly
other screens alongside it)? If so, catalogue their offsets and byte ranges.

**Answer: no. There are no baked-in RIP scenes in either binary.** Not compressed, not in a
resource, not in `.data`. The start-up screen is `ICONS\MENU.FN` **on disk**, played by a 10-byte
host-command string in the EXE. That string, and one companion, are the *only* RIPscrip content
compiled into RIPtel.

This document records the search so it does not have to be repeated, and catalogues what is
actually there.

---

## 1. What is in the EXE

Exactly two RIPscrip strings, adjacent in `.data`, each referenced from exactly one call site:

| File offset | VMA | Bytes | Content | Referenced from |
|---|---|---:|---|---|
| `0x0475c8` | `0x449dc8` | 11 (10 + NUL) | `$>menu.fn$` | `0x414ace` |
| `0x0475d4` | `0x449dd4` | 6 (5 + NUL) | `$DTW$` | `0x414b15` |

Both are **text variables**, not scene data:

- **`$>FILE$`** is the local-playback prefix — "play this RIP scene from the icon path"
  (spec [5.3 Local File Playback](../../../remote-imaging-protocol/version/3.0/ripscrip/5.3-local-playback.md);
  the four prefixes are `$>` scene, `$)` WAV, `$<` BMP, `$(` JPEG).
- **`$DTW$`** deactivates the text window, so raw ANSI stops being drawn over the graphics. Per the
  spec, `$COFF$$DTW$` is the standard demo-scene prologue.

Both are handed to the engine through the same import:

```asm
; 0x414ace — restore the home screen (guarded by four state checks above it)
push 0x449dc8                  ; "$>menu.fn$"
mov  eax, ds:0x43c02c          ; RIP instance handle
push eax
call 0x41c030                  ; -> IAT 0x45b814 = RIP_QueryCommand

; 0x414b15 — inside the start-up / disconnect path at 0x414ae2, which first calls
; 0x41c024 (IAT 0x45b81c = RIP_ResetEnvironment), then 0x41496f and 0x414ec9
push 0x449dd4                  ; "$DTW$"
mov  eax, ds:0x43c02c
push eax
call 0x41c030                  ; -> RIP_QueryCommand
```

So the EXE's entire contribution to the start-up screen is: reset the environment, deactivate the
text window, and ask the engine to play a file. Everything drawn comes off disk.

`Ripscrip.dll` exports `RIP_PlaybackLocalRIPFile` and `RIP_ProcessFile` as well; the file-loading
machinery lives entirely in the engine.

## 2. How the search was done (so a negative is trustworthy)

Run against pristine `_original/files/`. Every one of these came back empty or explained:

| Probe | RIPTEL.EXE | Ripscrip.dll |
|---|---|---|
| `!\|` (RIP line prefix) | **1** — coincidental byte pair inside a pointer table at `0x22393`, not text | **1** — same, at `0x76610` |
| `!\|J` | 0 | 0 |
| `\x01\|!` (the .RIP/.FN file header) | 0 | 0 |
| `\|J10`, `\|fZKQO`, `\|w0000`, `\|c00`, `\|W00`, `\|Y0000`, `\|1M`, `\|*` | 0 | 0 |
| `\|#\|#\|#` (scene terminator) | 0 | 0 |
| `$RESET`, `BLUEFADE`, `MENU.`, `.RIP`, `.FN` | 0 | — |
| all `$…$` strings | only `$>menu.fn$`, `$DTW$` (all other matches are x86 opcodes) | only engine internals: `$OFF$`, `$TEXTDATA$`, `$RAND$`, `$&%s$` |

**Resource directory of RIPTEL.EXE** — no `RCDATA`, so nothing hidden as a raw resource blob:

| Type | Entries | Bytes |
|---|---:|---:|
| BITMAP | 20 | 169,710 |
| DIALOG | 34 | 25,894 |
| MENU | 2 | 4,100 |
| ICON | 1 | 744 |
| ACCELERATOR | 1 | 264 |
| GROUP_ICON | 1 | 20 |

A compressed/encoded scene cannot be ruled out by string search alone in principle, but there is
no reason to posit one: the `$>menu.fn$` path fully accounts for the observed screen, and
`ICONS\MENU.FN` on disk reproduces it exactly.

## 3. Where the screens actually live

`ICONS\` — 234 files, 869,746 bytes, installed next to the EXE. Path comes from `RIPTEL.INI`
(`IconPath`, defaulting to `<INSTALLDIR>\ICONS\`); the EXE holds the bare literals `ICONS\` and
`icons\` at `0x39a40` / `0x39d40` / `0x3a340` / `0x3cb3c`.

| Ext | Files | Bytes | Role |
|---|---:|---:|---|
| `.BMP` | 102 | 354,998 | button faces, backgrounds |
| `.FN` | 48 | 236,804 | scene scripts (the "functions" the menu system chains) |
| `.RIP` | 35 | 187,923 | demo scenes |
| `.JPG` | 7 | 42,760 | photos for the JPEG demos |
| `.TXT` | 4 | 11,338 | text pages |
| `.DEF` | 7 | 11,106 | variable definitions |
| `.MNU` | 4 | 7,281 | menu drawing |
| `.RET` | 6 | 4,975 | return/back handlers |
| `.MSE` | 5 | 4,787 | mouse-field definitions |
| `.BMH` | 5 | 3,586 | button press-highlight masks |
| `.COL` | 3 | 2,983 | column-text pages |
| `.ENT` | 4 | 798 | mouse-field entry handlers |
| `.EXT` | 4 | 407 | mouse-field exit handlers |

### The start-up screen, end to end

`MENU.FN` is 643 bytes and is the whole thing:

```
\x01|!
!|J10|n2000|M08|fZKQO           <- prologue: base math, coord size, world frame
!|1<ESC>0000$RESET$
!|1<ESC>0000$MCURSOR(6)$        <- hourglass
!|1R00000000<<IF $COLORS$<"256">>BLUEBACK.FN<<ELSE>>BLUEFADE.FN<<ENDIF>>
!|1R00000000MENU.DEF            <- variables (LAB1..9, CMD1..9, MSG1..9)
!|1R00000000MENU.MNU            <- draw the 3x3 TELBUT.BMP buttons
!|1R00000000MENU.MSE            <- create the nine 1M mouse fields
!|1<ESC>0000$MCURSOR(0)$        <- arrow
!|#|#|#
```

Companions: `BLUEBACK.FN` 151 B, `BLUEFADE.FN` 3,448 B, `MENU.DEF` 1,655 B, `MENU.MNU` 1,289 B,
`MENU.MSE` 1,274 B, `MENU.ENT` 197 B, `MENU.EXT` 98 B, `MENU.RET` 750 B, `TELPORT.FN` 1,105 B.
The `.ENT`/`.EXT` pair is the rollover status line — see the full-screen hint-bug analysis in
`../reverse-engineering.md`.

### File structure (what a future scanner should look for)

Surveyed across all 86 `.RIP`/`.FN`/`.COL` files:

- **Header:** 76 of them open with `\x01|!` + CRLF; 4 with `\x01|*|` (reset inline); a handful
  start straight into a command (`!|S0…`, `!|W0…`, `!|!…`, `\x01|J1…`).
- **Line endings:** CRLF, one command line per line, `!|!` for comments.
- **Footer:** 54 end exactly `\n!|#|#|#\r\n`; most of the rest are the same terminator with
  different trailing whitespace. A few end on `$COMPAT$` or a bare `!|#`.

So a scan for embedded scenes should key on `\x01|!` or `|#|#|#`, both of which are **absent from
both binaries**.

Largest demo scenes, for reference: `SHUTTLE.RIP` 24,862 B, `SAILBOAT.RIP` 19,799 B,
`FOUND.RIP` 17,524 B, `SPACSHUT.RIP` 11,590 B, `SEANITE.RIP` 10,117 B.

## 4. Consequences for this project

- **No patcher work is possible or needed here.** Changing the start-up screen means editing
  `ICONS\MENU.FN` (or the files it chains), not the binary. That is an ordinary content edit —
  drop a replacement into `_transform/_inner/ICONS/` and `run/stage` will overlay it.
- The only binary-side lever is the `$>menu.fn$` string itself: 10 characters plus NUL at
  `0x449dc8`, so a different start-up scene could be pointed at in place with any name of
  10 characters or fewer (`$>` + name + `$`). Not currently done.
- `ICONS\` must remain writable/readable next to the EXE — which is part of why the installer
  targets `%LOCALAPPDATA%\Programs\RIPtel` (see `../install-findings.md`).
