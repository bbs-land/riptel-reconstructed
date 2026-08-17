# Colour palettes — observed behaviour in the RIPtel 3.0 driver

Live behavioural testing of the 1.54 16-colour Desktop Palette and the 2.x/3.x 256-entry
Drawing Palette, against the canonical binary (patched build, `Ripscrip.dll` md5 `eed4206a`).

**Rough results — first pass.** Everything below was observed on screen; nothing here is
derived from disassembly. Where a result contradicts the spec it is called out.

### Assets (checked in, `research/assets/`)

| File | What |
|---|---|
| `TESTPTN.BMP` | the test pattern — 256×256, 8 bpp, 16×16 grid of 16×16 blocks, index = row×16+col so position identifies the entry. Palette is entries 0–15 = the EGA-ish 16 (top row), 16–255 = a rainbow ramp, so it is instantly obvious whether a viewer honours the file's own palette or remaps it. |
| `make_testptn.py` | regenerates it byte-identically (md5 `cf1943e3`), so the binary never has to be trusted blind |
| `tnpal2.py` | the main probe: draws each pattern, changes the palette, **redraws**, screenshotting every stage |
| `tnpal3.py` | the focused 256-colour follow-up (`M08` reset? `!\|*` reset?) |

To use the bitmap, drop it in the app's `ICONS\` directory (or `_transform/inner/ICONS/` so
`run/stage` installs it) and load it with `!\|1b …TESTPTN.BMP`.

The probes drive the app over local telnet using the **SOH introducer**, so no line-framing
rules apply and a mis-framed scene cannot silently no-op.

---

## The commands

| Command | Lvl | Args | Purpose |
|---|:-:|---|---|
| `RIP_SET_PALETTE` | 0 | `Q c1:2 … c16:2` | 16-colour Desktop Palette from the 64-colour EGA master |
| `RIP_ONE_PALETTE` | 0 | `a color:2 value:2` | one Desktop Palette entry |
| `RIP_SET_DRAWING_PALETTE` | 0 | `D num:2 start:2 bits:1 c:4 …` | block of the 256-entry Drawing Palette, RGB |
| `RIP_ONE_DRAWING_PALETTE` | 0 | `d entry:2 bits:1 rgb:4` | one Drawing Palette entry |
| `RIP_SET_COLOR_MODE` | 0 | `M mode:1 bits:1` | palette-mapped vs direct RGB |

Encoding gotcha: palette **indices** are MegaNums (base 36) under the current base math, but
the **colour values** for `D`/`d` are *always* UltraNums (base 64, digits `0-9 A-Z a-z # &`),
4 digits = 24 bits, MSB=Red, LSB=Blue — regardless of base math. So
`rgb(255,0,0)` = `&m00`, `rgb(0,255,0)` = `0#m0`, `rgb(0,0,255)` = `003#`.

---

## 1. Palette changes resolve at DRAW TIME — nothing recolours retroactively

**This is the headline result, and it contradicts the 1.54 spec.**

| Test | Result |
|---|---|
| draw 16 boxes → `!|Q` (reversed palette) → **no redraw** | screen **byte-identical** |
| … then redraw the same pattern | **changed**, exactly matching the new palette |
| draw 256 lines → `!|D` (banded palette) → **no redraw** | screen **byte-identical** |
| … then redraw | **changed** |

Verified by md5 of the framebuffer, not by eye.

### Can it be made instant? No — verified

The obvious idea is "the palette applies at present time, so just force a repaint when a
palette command arrives." **Tested, and it does not work.** Change the palette, then force a
full repaint *without* redrawing the content — Alt+Enter to maximise (3440×1393) and back
(1280×998), which re-presents the whole canvas at two different scales:

```
A_drawn                    0000A8 00A800 00A8A8 A80000 … FFFFFF   default palette
B_pal_changed              0000A8 00A800 00A8A8 A80000 … FFFFFF   unchanged
C_after_repaint_max        0000A8 00A800 00A8A8 A80000 … FFFFFF   unchanged
D_after_repaint_restore    0000A8 00A800 00A8A8 A80000 … FFFFFF   unchanged
E_redrawn                  FFFFFF FFFF54 FF54FF FF5454 … 0000A8   new palette
```

So the canvas stores **already-resolved RGB**, not palette indices — the index is discarded
when the primitive is rasterised, and no repaint can recover it. Harness: `tnrepaint.py`.

Consequences:
- Hooking palette commands to `InvalidateRect` would be pointless; it would re-blit identical
  pixels. **There is nothing to fix at the present layer.**
- The only real fixes are (1) rasterise into a palettised 8-bpp DIB and re-realise the palette
  on change — a change to how the engine draws, not a patchable detail, and incompatible with
  the supersampled-scaling design; or (2) have the host re-send the scene, since the engine
  keeps no display list to replay.
- This is stock behaviour, not something this project's patches introduced: nothing in the
  patch set alters how primitives are rasterised. _(Reasoned, not tested against stock.)_

> **Spec correction — `1.54/2.0-colors-and-attributes.md`, RIP_SET_PALETTE.** The text says:
> *"Once a Set Palette command is processed, any colors on the screen that had their
> corresponding palette entries changed will instantly switch to the new color set. You may
> obtain color cycling effects by using this command."*
>
> That is **not true of the RIPtel 3.0 driver.** Colours are resolved to RGB when a primitive
> is drawn; the palette is a draw-time lookup, not a hardware register. **Palette-cycling
> animation does not work** — the classic 1.x technique of animating by rewriting palette
> entries produces no visible change at all. Anything relying on it silently does nothing.
> This is exactly what you would expect once rendering moved from EGA planes to a Windows DIB,
> but the spec still describes the hardware behaviour.

## 2. `!|Q` (16-colour Desktop Palette) works

Sending `Q` with the default order reversed
(`[63,62,61,60,59,58,57,56,20,7,5,4,3,2,1,0]`) and redrawing produced exactly the reversed
sequence — sampled swatch colours:

```
default   0000A8 00A800 00A8A8 A80000 A800A8 A85400 A8A8A8 … 5454FF 54FF54 54FFFF FF5454 FF54FF FFFF54 FFFFFF
reversed  FFFFFF FFFF54 FF54FF FF5454 54FFFF 54FF54 5454FF … A85400 A8A8A8 A800A8 A80000 00A8A8 00A800 0000A8
```

So the 64-colour EGA master mapping is implemented and correct.

## 3. `!|D` (256-entry Drawing Palette) works

A three-band replacement (red ramp 0–84, green 85–169, blue 170–255) applied on redraw.
Sent in 32-entry chunks, which is the shape `BLUEFADE.FN` uses; HLP caps a single command at
256 entries.

## 4. There is only ONE palette — the "16-colour" set is its low 16 entries

Drawing a **1.54-style** pattern (no `M`/`J`/`n`/`f` prologue, plain `|c` 0–15), then sending a
**3.0** `!|D` that sets entries 0–15 all to magenta, then redrawing → **every box magenta**.

So the Desktop Palette and the Drawing Palette are not separate tables: `!|Q`/`!|a` and
`!|D`/`!|d` write the same 256-entry structure, and 1.x content is coloured through it. A 3.x
command can therefore recolour 1.x content, and vice versa.

## 5. `!|*` restores the default palette; `M08` does not reset it

| Action | Palette after |
|---|---|
| `!|D` … then re-send `M08` and redraw | **unchanged** — `M08` does not reset |
| `!|*` (RIP_RESET_WINDOWS) then redraw | **back to default** |

This matches the 1.54 spec's note that RIP_RESET_WINDOWS restores the default 16-colour
palette, and extends it: the reset restores the 256-entry palette too. Practical consequence
for scene authors: a palette set up before a `!|*` is gone after it, which is the same trap as
the coordinate prologue (see `rip-startup/startup.md` §6).

## 6. Bitmaps carry their own colours — the RIP palette does not touch them

Tested with **`TESTEGA.BMP`**: 16 colours, palette set to *exactly* the live RIP default 16, so
every colour in the image coincides with a palette entry. Drawn beside 16 native bars using
the same indices, as a control. Compared index-by-index, all 16.

| Step | BMP | Bars (control) |
|---|---|---|
| loaded, default palette | — | **16/16 identical to the BMP** |
| `!\|Q` reversed palette, no redraw | unchanged | unchanged |
| forced full repaint (maximise 3440×1393, restore 1280×998) | **unchanged** | unchanged |
| **reloaded** with the new palette in force | **unchanged** | **0/16** — follows the new palette |
| `!\|a` entry 15 → master 4 (red), then reload | **unchanged** | index 15 → red |

The control is what makes this airtight: the bars prove the palette change really took effect,
while the bitmap beside them does not move — not on change, not on repaint, not on reload.

**Why the control matters:** every shipped `ICONS/*.BMP` uses the EGA 16 at indices 0–15 in the
same order as the engine default (see §7), so an image *looking* correct proves nothing on its
own — it would look identical whether it used its own palette or was indexed through the
engine's. Only the reload-after-change test separates them.

> **Correction to an earlier note in this file.** A first pass using `TESTPTN.BMP` (256 colours,
> its own rainbow palette) reported that reloading after `!\|D` gave a "slightly different"
> result. The 16-colour test shows no change at all. The earlier difference is unexplained —
> plausibly dithering in the loader for images with more than 16 colours — and should not be
> read as the palette affecting the bitmap.

### The coherent model

Putting §1 and §6 together, one rule explains every observation:

> **The RIP palette is an input to RIP *drawing commands* only, consumed at the moment a
> primitive is rasterised. Bitmaps never consult it. The canvas holds resolved RGB either way.**

So the difference between the two is *not* "RIP pixels recolour and image pixels don't" —
**neither recolours.** The difference is what each re-reads when the content is re-issued:

| | colour source | palette change alone | re-issue the command |
|---|---|---|---|
| RIP primitive (`\|B`, `\|L`, `\|c` …) | RIP palette, at draw time | no effect | **new palette applied** |
| Bitmap (`\|1b` …) | the file's own embedded palette | no effect | **still the file's colours** |

This is exactly how a Windows DIB implementation behaves: a palette index becomes a GDI
pen/brush RGB when the primitive is drawn, and a BMP is a DIB carrying its own colour table
that is blitted as-is. Nothing retains index information after rasterisation, which is why no
repaint can help (§1) and why bitmaps are wholly independent of the palette (§6).

Practical rules for scene authors:
- set the palette **before** drawing anything that should use it;
- to recolour, re-send the drawing commands — there is no display list to replay;
- to recolour artwork, ship a differently-paletted bitmap; palette commands will never do it;
- palette-cycling animation is unavailable, for both primitives and images.

## 7. The engine's default 256-entry palette

Sampled off screen by drawing one line per index:

| Range | Contents |
|---|---|
| 0–15 | the EGA/RIP 16, standard order (black, blue, green, cyan, red, magenta, brown, ltgray, dkgray, ltblue, ltgreen, ltcyan, ltred, ltmagenta, yellow, white) |
| 16–~31 | greyscale ramp (`000000 101010 202020 343434 444444 545454 646464 747474` …) |
| rest | an RGB colour cube; the tail runs `… FFD800 FFD854 FFD8A8 FFD8FF FFFF00 FFFF54 FFFFA8 FFFFFF` |

i.e. the classic VGA 256 layout. **The EGA set is at the START (0–15), not at the end** — worth
stating because the last entries being white/yellow can give the opposite impression.

All 102 shipped `ICONS/*.BMP` follow the same convention: `TELBUT.BMP`'s palette is the EGA 16
at 0–15, exactly matching the engine default, then the cube.

## 8. Baseline — this is stock behaviour, not a patch artefact

Re-run on **100% stock binaries** (`RIPTEL.EXE` `3e343f33`, `Ripscrip.dll` `bade8b1f`), no
scaling patch, no windowed patch:

| Step | Result |
|---|---|
| draw, then `!\|Q`, **no redraw** | framebuffer md5 **identical** |
| redraw | **changed** |
| BMP throughout | unchanged |

Identical to the patched build, so the draw-time rule is **inherent to the engine**. The canvas
pinning and StretchBlt present are not responsible.

⚠ Caveat: absolute RGB values sampled in the stock run differ from the patched run (`000054`,
`2A2A80` … vs `0000A8`, `00A800` …). Stock scales the world into a 3428×1274 window with its own
dithering, so single-pixel samples land on blended pixels. The within-run comparison above is
unaffected, but the absolute difference is **not explained**.

---

## Summary table

| Question | Answer |
|---|---|
| Does `!|Q` work? | **Yes** |
| Does `!|a` work? | Presumed yes (same table as `Q`); not isolated separately |
| Does `!|D` work? | **Yes** |
| Do palette changes recolour existing pixels? | **No** — draw-time only |
| Would forcing a repaint make them apply? | **No** — canvas holds resolved RGB (verified) |
| Does palette cycling animate? | **No** |
| Separate 16-colour and 256-colour palettes? | **No** — one table, 16-colour set = entries 0–15 |
| Does a 3.x `!|D` affect 1.x content? | **Yes** |
| Does `!|*` restore defaults? | **Yes** |
| Does `M08` reset the palette? | **No** |
| Do BMPs use their own palette? | **Yes** — verified index-by-index; unaffected by change, repaint *or* reload |
| Where is the EGA 16 in the default 256? | **Entries 0–15**, not at the end |
| Is any of this caused by our patches? | **No** — reproduced on 100% stock binaries |

## Open questions / not yet tested

- `!|a` (RIP_ONE_PALETTE) not isolated on its own — the first-pass run bundled it with `Q`
  and the no-redraw flaw masked it. Should be re-run with a redraw.
- Why `TESTPTN.BMP` (256-colour) shifted slightly on reload after `!|D` when the 16-colour
  `TESTEGA.BMP` does not shift at all. Suspect loader dithering; not isolated.
- Why the stock run samples different absolute RGB values than the patched run (§8).
- `RIP_SWITCH_PALETTE` (level 2, `A`, one of 36 palette data-table entries) — untested.
- Direct-RGB colour mode (`M` with a non-zero mode) vs palette-mapped — untested; every corpus
  prologue sends `M08`.
- Whether `$RESET(PAL)$` (the text variable) behaves like `!|*` for the palette. The original
  1997 readme lists a `$RESET(PAL)$` bug fix, so it is a distinct path worth checking.

## Method notes

- **Always redraw after a palette change.** The first pass of this test changed palettes without
  redrawing and produced five byte-identical screenshots, which reads as "the command is a
  no-op". It is not — that is the draw-time rule of §1. Two earlier findings in this project
  were retracted for the same class of mistake.
- Compare framebuffer **hashes**, not impressions; then extract swatch RGB values to say *what*
  changed.
- Use the SOH (`\x01|`) introducer for probes — accepted anywhere in the stream, so no framing
  rules and no silent no-ops.
