# CP437 in the terminal text window

Measured 2026-09-07 against the patched build (`RIPTEL.EXE` `a9cfc5fa`,
`Ripscrip.dll` `4c121fa5`) under Wine, prompted by DigitalMan's report that
"RIPtel doesn't seem to be rendering CP437 chars correctly".

**The report is correct, and it is not a Synchronet detection problem.** No BBS is
involved in the repro: the probe is a local listener.

Harness: `research/assets/tncp437.py` (see "Reproducing" below).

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

This was a regression this project introduced — `run/portable` shipped the font but never made
it available, so the portable copy rendered CP1252 where the original install rendered CP437.
Anyone testing the portable zip saw exactly the reported bug. `INSTALL.txt`'s "nothing to
register" is now accurate rather than wrong, because the font is loaded privately instead.

## 3. Still wrong even with the font registered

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
