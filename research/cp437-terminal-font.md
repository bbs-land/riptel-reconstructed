# CP437 in the terminal text window

Measured 2026-09-07 against the patched build (`RIPTEL.EXE` `a9cfc5fa`,
`Ripscrip.dll` `4c121fa5`) under Wine, prompted by DigitalMan's report that
"RIPtel doesn't seem to be rendering CP437 chars correctly".

**The report is correct, and it is not a Synchronet detection problem.** No BBS is
involved in the repro: the probe is a local listener.

Harness: `research/assets/tncp437.py` (see "Reproducing" below).

> Orientation first: [`fonts.md`](fonts.md) covers what each font file is and which half of the
> display it draws — three unrelated systems that do not share an encoding above `0x7F`.

## 1. Headline

The app ships a **complete and correct** CP437 terminal font and does not use it.

| | glyph source | CP437 coverage |
|---|---|---|
| `FONTS/RIPscrip.maf` | MicroANSI bitmap, 30 fonts | **all 256 correct**, control range included |
| `Ripscrip.ttf` | TrueType, installed to `%WINDIR%\Fonts` | **~110 codepoints have no outline** |

What actually reaches the screen is the TrueType font. Wine's `+font` channel shows
`font_SelectFont L"RIPScrip"`, and the glyphs land in the engine's offscreen canvas
(hence "it's in the app framebuffer" — it is GDI text drawn into the engine's own DIB,
so both descriptions are true at once).

## 2. Font availability decides the byte->glyph mapping — FIXED

**Fixed 2026-09-07** by `load_font` in `_transform/scripts/patch_riptel.py`:
`AddFontResourceExA(<exe dir>\Ripscrip.ttf, FR_PRIVATE, 0)`, resolved via
`GetModuleHandleA("gdi32.dll")`/`GetProcAddress` (the `Ex` variant is Win2000+ and not in the
IAT), called from `build_ini` right after `ensure_dirs` — i.e. when settings are first read,
before the main window exists and before the engine creates any font. `FONTPATH_BUF`
(`0x446400`, `.data` slack) holds the built path and its first byte doubles as the done-flag.

Verified with `%WINDIR%\Fonts` **empty** and **no** registry entry: the character grid is
**0 px** different from the font-installed render, and 22,277 px different from the broken one.
Nothing is written outside the program folder; the font is process-scoped and released on exit.

⚠ The operative variable is the font being **available to GDI**, not the registry. Proven
before the fix: file in `%WINDIR%\Fonts` with the registry value **deleted** still rendered
CP437 (138 px from the good run — cursor blink). That is why a private load is sufficient.

### The original symptom

| `Ripscrip.ttf` registered as a Windows font? | high range renders as |
|---|---|
| no | **CP1252 / Latin-1** — `0xE0`-`0xFF` come out `à á â ã …`, `0xB0` as `°` |
| yes | **CP437** — `0xE0` = `α`, `0xB0` = `░`, box drawing joins up |

Measured in both directions with the font as the **only** variable (same INIs, same
unpatched DLL): **40,871 pixels** differ. Registering it is what the original Wise
installer did — `%WINDIR%\Fonts\Ripscrip.ttf` plus
`HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Fonts` -> `ripscrip` = `ripscrip.ttf`
(`install-findings.md` §5, §7.5). Neither binary calls `AddFontResourceA`, so the font
**must** be system-registered; shipping the file in the program folder does nothing.

This was a regression this project introduced — the build shipped the font but never made
it available, so the portable copy rendered CP1252 where the original install rendered CP437.
Anyone testing the portable zip saw exactly the reported bug. `INSTALL.txt`'s "nothing to
register" is now accurate rather than wrong, because the font is loaded privately instead.

## 3. Still wrong with the TrueType font (superseded by §4b — the real fix is not to use it)

Because the TrueType font simply has no artwork for them. Rasterised directly from
`Ripscrip.ttf` (PIL) and cross-checked against the `loca`/`glyf` tables — both agree:

- **`0x01`-`0x13`, `0x16`-`0x1F`** — the smileys, card suits, arrows, note glyphs.
  Only `0x14` (`¶`) and `0x15` (`§`) have outlines. On screen they are empty boxes.
- **`0x7F`** (`⌂`), **`0x9E`** (`₧`), **`0xA9`** (`⌐`)
- **`0xE7`** renders `ç` instead of `τ`, **`0xED`** renders `ø` instead of `φ`
- `0xB0`-`0xDF` (box drawing/blocks) and most of `0xE0`-`0xFE` also have **no outline**
  in the TTF, yet they do appear — so a fallback face supplies them. That is why their
  vertical metrics do not match the surrounding text and box corners can look
  misaligned.

`RIPscrip.maf` has correct artwork for **every one** of these, `0x01`-`0x1F` included,
with `τ` and `φ` in the right cells. Rendered proof: the 16x16 chart produced by the
snippet in "Reproducing".

## 4. What was ruled out

- **Not the requested GDI charset.** `Ripscrip.dll` has two `CreateFontA(…, "RIPScrip")`
  sites: `0x100476b6` passes `iCharSet = 0` (ANSI_CHARSET, file `0x046aa1`) and
  `0x100487fa` passes `2` (SYMBOL_CHARSET, file `0x047be4`). Patching **either** to
  `255` (OEM_CHARSET) changed **zero pixels** — the three screenshots are md5-identical.
  Wine derives the code page from the *resolved* font, not from the request
  (`update_font_code_page charset 0 => cp 1252`), which is why the registration state
  wins and the argument does not.
  ⚠ Recorded because it is the obvious first patch to reach for. It does not work.
- **Not the MAF being absent or unreadable.** It parses cleanly, all 30 fonts in range.
- **Not `Ripscrip.ttf` lacking the code points.** Its `cmap` maps all 256 CP437
  code points at their proper Unicode values — the *outlines* are what is missing, so
  the font looks complete to any cmap-only inspection.

## 4b. Why the TrueType font is used at all — the 1280x960 stage (ROOT CAUSE)

**Measured 2026-09-07.** The engine picks its terminal font from `RIPscrip.maf` by matching the
**display resolution**. The container only holds fonts for six of them:

    640x480   800x600   1024x768   639x479   799x599   1023x767

Our supersampling patch pins the stage to **1280x960**, which matches **none** of them. With no
MicroANSI font for that resolution the engine falls back to GDI and the incomplete TrueType
font — which is the whole bug.

**Proof:** rebuild `Ripscrip.dll` with `STAGE_W, STAGE_H = 1024, 768` (an exact MAF entry),
change nothing else, and the terminal switches to the bitmap font:

| byte range | 1280x960 stage (TTF) | 1024x768 stage (MAF) |
|---|---|---|
| `0x01`-`0x1F` | empty boxes | **correct** — `►◄↕‼¶§▬↨↑↓→∟↔▲▼`, notes, sun |
| `0x7F` | empty box | **correct** `⌂` |
| `0x80`-`0x9F` | mangled, mixed CP1252 | **correct** `Çüéâäàåç…` / `Éæ Æôöòûùÿ ÖÜ¢£¥₧ƒ` |
| `0xA0`-`0xAF` | `0xA0 0xA6 0xA7 0xAD` wrong | **correct** `áíóúñÑªº¿⌐¬½¼¡«»` |
| `0xE7` / `0xED` | `ç` / `ø` | **correct** `τ` / `φ` |
| typeface | outline, mismatched metrics | bitmap, correct cell metrics |

`0x0D` (CR), `0x1B` (ESC) and `0x0C` (FF) stay blank at 1024x768 — correct, they are consumed as
control codes, which the probe's page 5 labels.

⇒ **This is a regression this project introduced**, not a 1997 defect. Stock RIPtel ran at real
video resolutions, all of which had a MicroANSI font.

⚠ Note `1024x768` is **exactly 4:3**, the same as `1280x960` — switching the stage costs
resolution on the RIP graphics (~20% linear) but nothing in aspect or layout.

### SOLVED — both halves together (2026-09-07)

Keeping the 1280x960 stage **and** getting correct CP437 needs two changes, and neither
works alone:

1. **`_transform/scripts/make_maf.py`** adds a 1280x960 resolution to `RIPscrip.maf`.
2. **`patch_ripscrip.py`** repurposes the exact 640x480 arm of the engine's resolution
   whitelist to match the stage.

Result at 1280x960 with **no** Windows-installed font: the full 256-glyph CP437 set from the
bitmap font — control range, box drawing, `τ` and `φ` all correct.

**The gate, found by disassembly.** `0x10047145` sets `[ebp-0x38] = 1`; the whitelist at
`0x1004716b`-`0x10047253` compares the display size against six hardcoded resolutions and
`0x10047253` sets `[ebp-0x38] = 0` on no match. That zero makes `0x1004750e` skip the MAF
loader call at `0x10047536`, falling through to `CreateFontA(..., ANSI_CHARSET, "RIPScrip")`
at `0x100476b6`. Four 2-byte immediates change the first arm:

| VA | file | stock | patched |
|---|---|---|---|
| `0x1004716f` | `0x04656f` | `cmp bx, 0x280` (640) | `0x500` (1280) |
| `0x10047176` | `0x046576` | `cmp [ebp+0x14], 0x1e0` (480) | `0x3c0` (960) |
| `0x1004717e` | `0x04657e` | `mov [ebp-2], 0x280` | `0x500` |
| `0x10047184` | `0x046584` | `mov [ebp-4], 0x1e0` | `0x3c0` |

Safe because the `GetClientRect` hook pins the display to the stage, so the 640x480 arm can
never fire on its own in this build.

**Control proving both halves are needed:** same patched DLL + the **stock** container →
67,073 px different, i.e. straight back to the TrueType fallback. The patch finds no matching
entry; the container alone is never read.

### The `FR_PRIVATE` font load is now a latent safety net, not the fix

`load_font` in `patch_riptel.py` (`AddFontResourceExA(<exe dir>\Ripscrip.ttf, FR_PRIVATE, 0)`)
was written when the TrueType face was still what rendered the terminal. With the MicroANSI path
working it is **no longer exercised at all**: `WINEDEBUG=+font` on the shipped build selects only
`System`, `Tahoma`, `MS Sans Serif` and `Marlett` — the Windows UI chrome — and never `RIPScrip`.

Kept deliberately, but judge it as insurance rather than a feature: the engine's fallback to
`CreateFontA(..., "RIPScrip")` still exists for any mode or resolution the whitelist patch does
not cover, and if it ever fires, having the font loaded makes it render CP437 instead of CP1252.
It writes nothing outside the program folder, so it costs nothing to keep. It is **not** in the
user-facing changelog, because with the current build a user cannot observe any difference.

### Why the container alone was not enough

`make_maf.py` builds it correctly: 1280x960 is exactly 2x 640x480, so all five grids land with
no remainder and pixel-doubling a 1bpp glyph is lossless.

    8x11 -> 16x22 (80x43)   7x11 -> 14x22 (91x43)   8x19 -> 16x38 (80x25)
    7x19 -> 14x38 (91x25)  16x19 -> 32x38 (40x25)

Container rebuilt to 7 resolutions, 371,215 bytes, round-trip verified. On its own **the engine
ignored it** — `WINEDEBUG=+file` says why:

| stage | `FONTS\RIPSCRIP.MAF` |
|---|---|
| 1024x768 | **`CreateFileW` — opened and read** (33 log mentions) |
| 1280x960 | **never opened** (3 mentions, all `FindNextFile` directory enumeration) |

The engine decides *before* it touches the container. Note there is **no literal resolution
table** to find by byte search — the six sizes are compare-immediates in code, which is why
scanning for `640,480` / `800,600` / `1024,768` as u16/u32 pairs finds nothing.

### Where the fallback actually lives (localised, not yet solved)

- **MAF loader `0x1002d744`.** Builds the path from `"%s\FONTS\%s"` (`0x100790f8`) +
  `"RIPSCRIP.MAF"` (`0x1007f234`, the only standalone occurrence — the other 11 are tails of
  error messages). Gates on `cmp word ptr [ebp+0x14], 5` — that is the **font index 0-4**, not a
  resolution. Called from exactly one place.
- **The one caller, `0x10047536`.** If the loader returns 0, control reaches
  `CreateFontA(..., ANSI_CHARSET, "RIPScrip")` at `0x100476b6` — **this is the fallback we hit**,
  and it explains §4's negative result: patching that charset was patching the *fallback*, which
  is reached only because the real path already failed.
- **The precondition is upstream of the call:** `0x1004750e cmp dword ptr [ebp-0x38], 0` /
  `je 0x10047561` skips the loader entirely, and at 1280x960 that is the branch taken. What sets
  `[ebp-0x38]` has not been traced. That is the next thing to look at for anyone attempting to
  keep the 1280x960 stage.

### Options, current standing


1. **Stage -> 1024x768.** One constant in `patch_ripscrip.py`. Verified working. Costs RIP
   supersampling headroom.
2. ~~Synthesise a MAF entry for 1280x960~~ — **ruled out above.** Built and tested; the
   engine never opens the container at that stage size.
3. **Keep 1280x960, patch the engine gate.** Now localised to `[ebp-0x38]` at `0x1004750e`;
   the fallback path and the loader are both identified. Still requires tracing one more
   value, then a patch. `make_maf.py` already exists to supply the glyphs if it succeeds.

## 5. Open

- Which code path picks the TTF over the MAF, and whether the MAF is used at all in 3.1.
  The engine has `ripDefaultAnsiFont`, `ripCacheAnsiFonts`, `ripAnsiEmulation` and an
  "Illegal character set" error (`0x1001795a`, the default arm of a switch); RIPTEL.EXE
  imports `RIP_GetFontData`. Not yet traced.
- `$TERMINFO(CHARSET)$` exists (keyword table at `0x1007e1ac`, alongside `COLORMODE`,
  `COORDSIZE`, `BAUDEMUL`, `BSMODE`, `BSXMIT`, `CURX`, `CURY`, `BASEMATH`). What it
  reports has not been probed.
- The "US/EU" character-set distinction is **VT-102 G0/G1** (`ESC ( A|B|0` = UK/US/line
  drawing), not a code page — see the spec's `baseline/techspecs/ansi-vt-support.md`.
  Unrelated to this bug, but it is what the phrase refers to.

## 6. MAF container format (confirmed against the shipped file)

`FONTS/RIPscrip.maf`, 270,945 bytes. Matches the 2.0 techspec
(`remote-imaging-protocol` `version/2.0/techspecs/3.3-microansi-fonts.md`).

```
0x00        0x04, " RIPterm v2.0 MicroANSI Font File ", 0x04 0x0A 0x0D 0x00 0x1A
0x28        uint16  resolution count      = 6
0x2A        uint16  directory entry size  = 60
0x3C        directory: <count> entries, <entry size> bytes each
              uint16 width, uint16 height, uint32 offset[5], char name[36]
each font:  uint16 cellW, uint16 cellH, char name[16], … (50-byte header)
            then glyphs for chars 1..255, char c at offset + 50 + (c-1)*bytesPerGlyph
            bytesPerGlyph = ceil(cellW/8) * cellH; row-major, MSB leftmost
```

Six resolutions x five cell sizes = 30 fonts; every one ends exactly where the next
begins. The 800x600 and 1024x768 entries name their grids — `(80x43)`, `(91x43)`,
`(80x25)`, `(91x25)`, `(40x25)` — matching the five selectable System Fonts.

| resolution | cells |
|---|---|
| 640x480 VGA | 8x11, 7x11, 8x19, 7x19, 16x19 |
| 800x600 - VGA | 10x13, 8x13, 10x24, 8x24, 20x24 |
| 1024x768 - VGA | 12x17, 11x17, 12x30, 11x30, 20x24 |
| Small 640x480 (639x479) | 7x10, 6x10, 7x18, 6x18, 14x18 |
| 799x599 | 9x12, 8x12, 9x21, 8x21, 18x21 |
| 1023x767 | 12x16, 11x16, 12x28, 11x28, 24x28 |

## 7. Reproducing

```sh
temp/venv/bin/python research/assets/tncp437.py 2323 --html /tmp/cp437.html
# then launch RIPtel with  telnet://127.0.0.1:2323
```

Five pages, any keypress advances: full 16x16 map, `0x80`-`0xBF` and `0xC0`-`0xFF` with
decimal+hex, a line-drawing/shading torture test, and the control range with the seven
legitimately-consumed codes marked. `--html` writes a browser reference in the same grid
layout with `Ripscrip.ttf` embedded, for side-by-side comparison.

Wire-level details that otherwise look like font bugs, all handled by the harness:
`0xFF` must be doubled (IAC IAC), `0x0D` must be followed by NUL (RFC 854) to stay data,
a literal `0x1B` swallows the next escape sequence unless terminated, and **every cell is
cursor-addressed** so a control byte cannot shift the rest of the grid.

⚠ RIPtel volunteers data shortly after connect, which reads as a keypress and races
through the pages; the harness ignores input for the first 4 s of each page (`SETTLE`).
