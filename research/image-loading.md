# Image loading behaviour — BMP, JPEG, PNG

Live behaviour testing of RIPtel 3.1's raster paths: `RIP_LOAD_BITMAP` (`!|1b`) and
`RIP_IMAGE` (`!|1p` + `RIP_IMAGE_STYLE` `!|1i`), across world-frame ("stage") sizes,
colour depths, source sizes and decoder edge cases.

Companion to [color-palettes.md](color-palettes.md), which this document **corrects** on one
point — see [Bitmaps do *not* carry their own colours](#correction-to-color-palettesmd).

Test assets and their generator: [`research/assets/make_imgtests.py`](assets/make_imgtests.py)
→ `research/assets/imgtests/`. Method notes at the end.

---

## The one rule

> **Every raster path except a 24-bit BMP is quantised to the active RIP 256-colour palette
> at load time.**

That is the whole story. Everything below is a consequence of it.

| Source | Colour handling | Measured fidelity |
|---|---|---|
| **24-bit BMP** | drawn directly, no palette involved | **100.0 % pixel-exact**, max delta 0 |
| **8-bpp BMP**, no flags | nearest-RGB match into the active RIP palette | 8.6 % exact, max delta 28 |
| **8-bpp BMP**, flag 2 | file's palette committed first, then indexed | **94.8 %** exact (see the 236-entry limit) |
| **4-bpp BMP**, no flags | nearest-RGB match into the active RIP palette | 6.7 % exact, max delta 16 |
| **4-bpp BMP**, flag 2 | file's palette committed first | **100.0 % pixel-exact**, max delta 0 |
| **JPEG** (any quality) | always nearest-matched; no opt-out exists | 7.2 % exact, max delta 38 |

Fidelity is measured against a reference the test harness builds itself: the source file
decoded and scaled to the destination rectangle with nearest-neighbour, which is exactly what
the client does (see [Scaling](#scaling-is-nearest-neighbour-and-exact)).

The tell is that all three quantising paths land on the *same* wrong values. The 16 EGA bars
in the test pattern come back as `170 → 168`, `85 → 84`, and the flat background `(40,40,48)`
comes back as `(52,52,52)` — identically from an 8-bpp BMP and from a quality-95 JPEG. Those
are entries of the default RIP 256-colour palette documented in
[color-palettes.md §7](color-palettes.md).

**This happens even though the device is 32-bit colour and `$COLORS$` reports 16777216.**
The display depth does not disable the palette stage.

### JPEG consults the *live* palette too — it is not exempt for lacking one

Matching default-palette values is suggestive but not proof; the driver could have been using a
fixed internal table. So: load the same file twice, once with the default palette and once
after changing the palette with `!|D`, and diff. With a positive and a negative control:

| Case | pixels changed | max delta | Verdict |
|---|---|---|---|
| **JPEG** | **88.6 %** | 58 | **consults the active palette** |
| 8-bpp BMP *(positive control)* | 93.2 % | 35 | consults — as expected |
| 24-bit BMP *(negative control)* | **0** | **0** | bypasses it entirely — as expected |

Renders are **bit-identical across repeated loads** (0.00 % differing, whether reloaded after a
reset or without one), so these figures are real palette influence and not dither noise.

So the answer to "is JPEG exempt because it has no palette?" is **no**. Having no palette of its
own is exactly why it cannot escape: the decoded 24-bit RGB is nearest-matched into the live
palette, and unlike `RIP_LOAD_BITMAP` there is no flag 2 to commit something better.
`RIP_IMAGE_STYLE` flag 8 (commit the image's palette) is documented as **ignored for JPEGs**, so
**a host has no way to obtain a full-fidelity JPEG at all.**

> ⚠ **But the influence is bounded, because `!|D` can only write the low 64 entries.**
> See [The 64-entry write ceiling](#the-64-entry-write-ceiling) below. A host therefore cannot
> force an image into an arbitrary gamut — setting all 256 entries to greys still renders a
> photograph in colour, because 192 of those entries never changed.

### Nearest-RGB match, not index passthrough — settled

Every other paletted test file here carries a palette *unlike* the engine's, so a remap always
had something to do and two mechanisms stayed indistinguishable: does the loader match each
pixel's **RGB** into the active palette, or pass the file's **indices** through untouched?

`VGA256.BMP` separates them: 1280×900, 8 bpp, a 16×16 grid where cell *i* is filled with
palette index *i*, and whose colour table is byte-identical to the engine's own default 256
(read off the live client, `research/assets/riptel_default_palette.json`). Loaded into world
rect `0,60 – 1280,960` it lands **1:1 in device pixels**, so nothing is resampled. Then grey
entries 0–63 and reload:

- **index passthrough** ⇒ cells 0–63 come out **grey**
- **RGB nearest-match** ⇒ they re-match to the nearest *surviving* colour, **not grey**

The control bars in the strip above the image read **16/16 neutral**, so the palette provably
applied in the same screenshot.

| Result | |
|---|---|
| cells 0–63 rendered grey | **8 / 64** |
| cells 64–255 changed at all | 20 / 192 |

**It is nearest-RGB match.** The 8 that came out grey are cells whose engine entry was already
neutral. What the rest did is the giveaway:

| index | engine entry | rendered after greying 0–63 |
|---|---|---|
| 1 | `0000a8` | `2800a8` — nearest surviving blue |
| 2 | `00a800` | `28b400` — nearest surviving green |
| 40 | `004800` | `284800` |
| 60 | `00ff00` | `28ff00` |
| 4 | `a80000` | `a80000` — unchanged; that colour still exists in the 64+ cube |

Entries 32–63 are the cube's red = 0 slice, so greying them removes every pure-red-free colour
below 64; the matcher then lands on the red = `0x28` slice at 64+. Index 4's `a80000` survives
untouched because an exact match still exists higher up. That is precisely the signature of a
colour search, and it is incompatible with indices being passed through.

Flag 2 makes the image **immune** to the palette state, as it should:

| Load | cells matching their engine entry |
|---|---|
| default palette, no flags | 238 / 256 |
| **greyed 0–63, no flags** | **182 / 256** |
| greyed 0–63, **flag 2** | **238 / 256** — same as default |
| default palette, flag 2 | 238 / 256 |

⚠ **Residual, not chased:** even at the default palette the match is 238/256, not 256/256 — and
one of the misses is index 255 (`ffffff`), which renders `d0ffff` despite an exact match
existing. The engine palette contains **12 duplicate colours**, which makes nearest-match
ambiguous, and the matcher may not scan the whole table. Not isolated; it does not affect the
conclusion above.

### The 64-entry write ceiling

Setting a 256-shade grey palette and loading the sailboat photo produced a **still-colourful**
image — which looked like it refuted the whole model. It did not; the palette had never fully
applied. Reading all 256 entries back off the screen (256 RIP-drawn bars, one per index, since
primitives resolve against the palette at draw time) shows why:

| How the grey palette was sent | Entries that actually changed |
|---|---|
| one `!\|D` num=32 start=0 | 0–31 |
| one `!\|D` num=32 **start=128** | **none at all** |
| 8 × `!\|D` num=32 (start 0…224) | **0–63 only** |
| 8 × `!\|D` num=32, paced 1.5 s apart | **0–63 only** — not a timing problem |
| 16 × `!\|D` num=16 | 0–47 |

**`!|D` does not write palette entries at or above 64.** A write with `start=128` is accepted
and silently does nothing. This is not pacing, framing or chunk size — the slow-paced run
behaves identically to the fast one, and `|#|#|#`-terminated and CRLF-terminated framings give
the same result.

The number is not a coincidence: 64 is the size of the EGA master palette that `!|Q`
(RIP_SET_PALETTE) selects its 16 from, and that `!|a` (RIP_ONE_PALETTE) indexes with its
`value` argument. The 3.0 driver appears to have kept a 64-entry writable palette underneath
the 256-entry `RIP_SET_DRAWING_PALETTE` interface.

⚠ **This is a lesson about controls, not just about the driver.** The first two runs of this
test had no way to verify the palette had applied, and both produced confident-looking numbers
that meant something other than what they appeared to. The fix — draw RIP primitives in the
same scene and read the palette back off the screen — should be standard in any palette test.

The asymmetry is worth stating plainly, because it is counter-intuitive:

> A **24-bit BMP** and a **JPEG** carry the same kind of colour data — 24-bit RGB, no palette.
> The BMP is drawn pixel-exact. The JPEG is quantised to 256 colours. The difference is the
> code path, not the data.

Practical consequence: **for full-fidelity photographic artwork, ship a 24-bit BMP, not a
JPEG** — at a large cost in file size, which is presumably why nobody noticed in 1997 over a
modem.

---

## Correction to color-palettes.md

`color-palettes.md` §6 concluded *"bitmaps carry their own colours — they never consult the RIP
palette."* **That is wrong, and this is how the earlier test fooled itself:**

- `TESTEGA.BMP` was built with the 16 colours of the RIP default palette. Nearest-matching it
  into that same palette is a no-op, so it rendered perfectly — looking like "the file's own
  colours" when it was really "a remap that happened to be the identity".
- `TESTPTN.BMP` used a 256-entry adaptive rainbow, and it *did* shift — which the old document
  recorded as an unexplained open question ("why did TESTPTN shift slightly on reload after
  `!|D` when TESTEGA does not shift at all"). It shifted because it was being remapped, and
  `!|D` had changed the palette it was being remapped *into*.

**Both open questions in that document are now answered.** The corrected statement:

> A bitmap's pixels are resolved to RGB once, at load time, by nearest-match into the palette
> that is active at that moment. Changing the palette afterwards does not touch them (the
> draw-time rule still holds) — but the palette that was active *when the image loaded* fully
> determines its colours.

This also explains why the effect is invisible in the shipped product. The census of shipped
artwork:

| Depth | Count | Consequence |
|---|---|---|
| 4 bpp (16 colour) | 90 | palette is the RIP default 16 → remap is the identity |
| 8 bpp (256 colour) | 12 | remap is near-identity |
| 24 bpp | 0 | — |

TeleGrafix's own scenes never use flag 2 and never need it. The behaviour only becomes
visible with artwork that has a palette of its own — which is exactly what a modern author
would produce.

---

## Bitmap flags

### Flag 2 (commit the file's palette) — works, but only 236 entries

Probe: `IDX256.BMP`, a 16×16 grid where cell *i* is filled with palette index *i*, entries
spread over the 6×6×6 web-safe cube plus 40 greys so every one is far from its neighbours.
Any cell that does not render as its own entry was remapped.

| Load | Indices rendered exactly |
|---|---|
| no flags | **9 / 256** — only pure black/white and the saturated R/G/B/C/M/Y primaries, i.e. the handful of colours the default RIP palette already contains |
| flag 2 | **237 / 256** — indices 0–235 all exact; 236–255 remapped |
| flag 4 | 9 / 256 — *byte-identical to no flags* |
| flags 2+4 | 237 / 256 — *byte-identical to flag 2 alone* |

The cutoff is sharp and reproducible: **the driver commits only the first 236 palette
entries.** 236 = 256 − 20, the number of static system colours Windows reserves in a logical
palette, which is almost certainly where the number comes from.

Indices past the cutoff are then nearest-matched *into the committed 0–235 set* — verified
entry by entry:

| index | file entry | rendered as | nearest in committed set |
|---|---|---|---|
| 236 | (126,126,126) | (120,120,120) | 120 (d=6) beats 153 (d=33) ✓ |
| 238 | (138,138,138) | (153,153,153) | 153 (d=15) beats 120 (d=18) ✓ |
| 245 | (180,180,180) | (204,204,204) | 204 (d=24) beats 153 (d=27) ✓ |
| 249 | (204,204,204) | (204,204,204) | exact — it is itself a committed entry ✓ |
| 254 | (234,234,234) | (255,255,255) | 255 (d=21) beats 204 (d=30) ✓ |

Note the targets are drawn from the *file's* committed entries, not from the Windows static
colours — (126,126,126) goes to 120, not to the static (128,128,128) two units away.

**Practical rule:** a bitmap with more than 236 palette entries cannot be displayed exactly.
Keep authored art at **≤ 236 colours** (or ship it as 24-bit), and pass flag 2.

### Flag 4 (auto-dither) — a no-op

Pixel-identical output with and without it, on both 8-bpp and 24-bit sources. Consistent with
the specification's own logic: dithering is only invoked when the device has fewer colours
than the image, and the device is 32-bit. It costs nothing and does nothing.

### `!|1i` flag 1 (maintain aspect ratio) — works

Into a deliberately wrong-shaped area (a 1280×320 band, source 1280×900), the image is drawn
at ~476×320, centred — pillarboxed, aspect preserved to within a pixel (1280/900 = 1.422,
476/320 = 1.4875 ≈ the same after the canvas's own 1280×960 mapping). Without the flag it
stretches to fill.

⚠ An earlier run of this test appeared to show the flag doing nothing. It was the test's
fault: a 640×480 source into a 1280×960 area already has matching aspect, so there was
nothing for the flag to correct.

---

## Geometry

### The world frame ("stage") does not affect a full-stage image at all

Load the same 640×480 image scaled to the full world frame, under five different world
frames — the default after `!|*`, then 640×480, 800×600, 1024×768, 1280×960:

**All five renders are byte-identical.** Zero differing pixels, for JPEG, for BMP, and for
PNG (all black — see below).

This is the expected consequence of `RIP_SET_WORLD_FRAME` being a pure coordinate mapping:
"the whole stage" maps to the whole device rectangle whatever number you chose. The world
frame matters for *where* things land, never for *how big the canvas is*.

### The default world frame after `!|*` is 640×350 — confirmed

Queried live via `RIP_QUERY` mode 0 immediately after a reset:

```
[worldw=640][worldh=350][resx=1280][resy=960][colors=16777216]
```

Matches the specification (§1.3: "after a RIP_RESET_WINDOWS command is received, the World
Coordinate Frame is defined as having the dimensions 640x350"). `$RESX$`/`$RESY$` report the
*device* frame, which in this build is the 1280×960 supersampled stage.

### Destination rectangle is in world units; "verbatim" is in device pixels

`RIP_LOAD_BITMAP` with `(x1,y1)` non-zero takes **world** coordinates:

- world 640×480, destination `0,0 → 320,240` ⇒ image occupies the top-left quarter of the
  canvas (640×480 device px). ✓

`(x1,y1) = 0,0` ("verbatim") is **device pixels, and ignores the world frame entirely**:

- a 1280×900 source under world 640×480 ⇒ drawn 1280×900 device px
- the same source under world 2560×1920 ⇒ **also** drawn 1280×900 device px

If verbatim were in world units these two would differ by 4×. They are identical. The
specification says the bitmap "is shown verbatim in whatever resolution of the disk based
file" without stating which coordinate space that resolution lives in; it is the device.

### Oversized images are clipped, not scaled, in verbatim mode

A 1920×1440 source with `(x1,y1)=0,0` into the 1280×960 canvas draws its **top-left 1280×960
region 1:1** and discards the rest — no scaling, no error, no warning. With an explicit
destination rectangle it scales down normally.

**Why it clips, since the coordinates were in range.** The load was
`!|1b 00 00 00 00 …BIG.BMP` — origin `(0,0)`, well inside the stage. Nothing was placed out of
bounds. The clipping happens because in verbatim mode **the destination extent is not given by
the command at all** — it comes from the file's own pixel dimensions, applied in *device*
space. So the effective destination rectangle is `(0,0)–(1920,1440)` on a 1280×960 canvas, and
the 640 columns and 480 rows past the edge fall outside the viewport. The specification covers
this for both bitmap commands ("if the width or height of the Icon would make it go off the
right or bottom edge of the viewport, the bitmap will be clipped"); what it does not say is
that the extent is in device pixels, so a host that sized its art against the world frame gets
a surprise.

Verified: the render is pixel-identical to the source's top-left 1280×960 crop — 608 differing
pixels out of 1,228,800, all of them inside a 16×38 box at the origin, which is the mouse
cursor the screenshot picked up. Against the rival hypothesis (scaled to fit) it is only 74.5 %.

**This is the most likely cause of a "large image won't load" report**: it did load, the part
you were looking for was off-canvas. The symptom is indistinguishable from a broken decoder if
the interesting content is not in the top-left corner.

The two fixes are to pass an explicit `(x1,y1)`, or to author the art at the device size.

### Always pass a destination rectangle

Verbatim mode is **resolution-dependent placement**, which is the exact problem the 2.0 world
frame was introduced to solve. Because the extent is in device pixels, the same file covers a
different fraction of the screen on every terminal — and on a device smaller than the image it
is silently cropped rather than fitted. An explicit `(x1,y1)` is in world units, so it lands in
the same relative place at any device resolution.

The shipped corpus agrees, unanimously:

| `!\|1b` placement in `_original/files` | count |
|---|---|
| explicit destination rectangle | **69** |
| verbatim (`x1=y1=0`) | **0** |

TeleGrafix never used verbatim mode in their own content. Treat it as a special case for
pixel-exact placement where the host already knows the device size (via `$RESX$`/`$RESY$`), not
as the convenient short form it looks like.

> ⚠ **This contradicts the current 3.0 spec text.**
> [4.0 Icons & Bitmaps](../../remote-imaging-protocol/version/3.0/ripscrip/4.0-icons-and-bitmaps.md)
> states that "menu scenes place TELBUT.BMP button skins with `(x1,y1)` zero for verbatim size".
> They do not — e.g. `MENU.MNU` uses `!\|1b3Y7YCCAY0000000000TELBUT.BMP`, whose `x1,y1` is
> `CCAY`, not zero. No shipped file places a bitmap verbatim.

### Scaling is nearest-neighbour, and exact

A 24-bit BMP stretched from 1280×900 to the full canvas matches a nearest-neighbour resize
**100.0 %, max delta 0**. The client is doing `StretchBlt` in `COLORONCOLOR` mode with no
filtering and no colour adjustment whatsoever. (Canvas established by best-match search as
exactly 1280×960 device px starting 37 px below the window top.)

The JPEG path is noisier when downscaling — a flat background patch yields 2 distinct colours
from a 24-bit BMP, 8 from a JPEG at full size, and 18–20 from a JPEG squeezed into a
1280×320 band.

---

## Format support

### PNG is not supported — and fails completely silently

| Attempt | Result |
|---|---|
| `!|1p` (RIP_IMAGE, the JPEG path) | nothing drawn, black canvas |
| `!|1b` (RIP_LOAD_BITMAP) | nothing drawn, black canvas |

No error box, no modal, no status message, nothing on the wire. This matches the record —
PNG was announced as JPEG's successor but never shipped — but the *silence* is the part worth
documenting.

### Missing files also fail silently

`!|1p0000NOPE.JPG` and `!|1b...NOPE.BMP` both leave a black canvas with no dialog and no
drawn box.

This **contradicts the specification**, which says for both commands that "if the bitmap
cannot be located or an error occurs on the disk, then a box should be displayed on screen
indicating that the given bitmap could not be loaded… This visual prompt indicates that
something is amiss to the end-user." The shipping 3.0 driver does not do this. A host cannot
distinguish "asset missing" from "asset is black".

### 1-component (grayscale) JPEG renders as colour garbage

The headline decoder bug, and the best candidate for what breaks JPEGs in other RIP tooling.

| File | Encoding | Result |
|---|---|---|
| `JGRAY.JPG` | 3-component, R=G=B | **renders correctly** (max delta 20) |
| `JGRAY8.JPG` | 1-component baseline (true grayscale / "GrayPEG") | **badly corrupted** (2.5 % exact, max delta 255) |
| `JPROG.JPG` | progressive | renders correctly |

Both files are the same picture at the same quality; the only difference is the component
count. The corruption is not subtle — a dark grey background comes out teal, a red corner
comes out blue, and text areas become RGB noise:

| source grey | rendered |
|---|---|
| 0 | (0,0,0) |
| 41 | (0,72,84) |
| 76 | (40,72,255) |
| 92 | (40,255,84) |
| 150 | (124,180,168) |
| 159 | (124,255,255) |

The rendered values sit on the same `0/84/168/255` and `0/36/72/108/144` ladders the palette
path produces elsewhere, so the single luminance byte is evidently being consumed as packed
colour data and pushed through the palette rather than replicated across R, G and B.

Two supporting facts: **none of the 7 JPEGs shipped with RIPtel is grayscale** (all are
3-component baseline RGB), so the product never exercised this path; and the white paper
advertises "GrayPEG" support, which is therefore advertised-but-broken.

**Workaround for hosts:** convert grayscale JPEGs to 3-component before serving. `R=G=B`
renders correctly and costs only a little file size.

**Progressive JPEG works.** That was the a-priori suspect and it is not the problem.

---

## Confirmed on stock binaries

Re-run on 100 % unpatched `RIPTEL.EXE` + `Ripscrip.dll` (nag dialogs dismissed, then the same
scenes over the same local listener):

- the grayscale-JPEG corruption reproduces **identically** — same teal background, same wrong
  corner colour, same RGB-noise text
- flag 2 commits the file's palette; without it almost nothing survives (4/256 vs 96/256 on
  the measurable rows)

⚠ The stock build renders to a full-screen non-4:3 canvas, so its cell geometry is not
directly comparable and the index counts above are *not* the cutoff measurement — the 236
figure comes from the patched build's known 1280×960 canvas. The stock run establishes
presence/absence only. That is enough: **none of this is caused by this project's patches.**

---

## Summary table

| Question | Answer |
|---|---|
| Default stage after `!|*`? | 640×350 (confirmed by live `$WORLDW$`/`$WORLDH$` query) |
| Does stage size change a full-stage image? | No — byte-identical across 5 stage sizes |
| Destination rectangle coordinate space? | World units |
| "Verbatim" (`x1=y1=0`) coordinate space? | **Device pixels**, world frame ignored |
| Oversized image, verbatim? | Clipped to the canvas, silently |
| Oversized image, explicit rectangle? | Scaled down normally |
| Should authors ever use verbatim? | **Practically, no** — always pass a destination rectangle. 69/69 shipped uses do |
| Scaling filter? | Nearest-neighbour, provably exact |
| 24-bit BMP fidelity? | Pixel-exact |
| Paletted BMP fidelity? | Remapped to the RIP palette unless flag 2 |
| Remap mechanism? | **Nearest-RGB match**, not index passthrough — proven with a file whose palette is the engine's own |
| Can a host force an image into a chosen gamut? | **No** — `!\|D` writes only entries 0–63 |
| Flag 2 limit? | First **236** entries only |
| Flag 4 (dither)? | No-op on this device |
| `!|1i` flag 1 (aspect)? | Works |
| JPEG fidelity? | Always remapped to the **live** RIP palette (88.6 % of pixels move when the palette changes); no opt-out exists |
| Full-fidelity photo, then? | 24-bit BMP — a JPEG cannot be shown unquantised |
| Progressive JPEG? | Works |
| Grayscale (1-component) JPEG? | **Corrupted** — use 3-component |
| PNG? | **Not supported**, fails silently |
| Missing file? | Fails silently (spec says a box should be drawn) |

---

## Method notes

- Every test does `!|*` first, then an all-zero `RIP_TEXT_WINDOW` to disable the TTY text
  window — otherwise the text caret sits on the canvas and pollutes pixel comparisons. Seven
  shipped `.RIP` files use this same all-zeros form.
  When inlining it in a stream that also carries ANSI/text, introduce with SOH and terminate
  with `|#|#|#` so it cannot bleed into the text: `\x01|w0000000000|#|#|#\r`. The bare
  `!|`-at-line-start form is only safe in a pure-RIP stream.
- The stage is set with `!|f` *after* the reset (the reset restores 640×350).
- Each test takes two screenshots: a clean one for the reference diff, then a second after
  painting the test name onto the canvas with `RIP_TEXT_XY` so a live viewer can tell what is
  on screen. Text coordinates are world units, so the label visibly shrinks under a large
  world frame — an incidental confirmation of the coordinate mapping.
- Commands are sent with the SOH (0x01) introducer, valid anywhere in the stream, so no
  line-framing rule can silently no-op a command.
- Every step checks for a modal and dismisses it. A modal blocks the engine and every
  subsequent test would silently no-op. **No modal fired in any of these runs** — which is
  itself a finding, given how many failure cases were tested.
- ⚠ On **stock** binaries the registration nag appears first. Dismiss with **Cancel/Escape**,
  not Enter — Enter takes the default "Register" button.
- Harnesses: `tnimg.py`, `tnimg2.py`, `tnimg3.py`, `tnstock2.py`, `imgcmp.py` (reference
  diff). Disposable; rebuild from the descriptions here.
- ⚠ Pillow writes mode-P BMPs at 8 bpp regardless of palette size. The 4-bpp test file is
  written by hand (`save_bmp4` in the generator) — otherwise the "16-colour BMP" case is not
  actually being tested.
- ⚠ Get the canvas rectangle right before diffing, and derive it **per run**. It is 1280×960
  device px, but the top offset depends on the Windows DPI setting and the resulting menu-bar
  height — `y=37` is what this prefix's 192 DPI produces, not a constant. Found by best-match
  search over candidate offsets, not assumed. A wrong origin turns a 100 %-exact render into an
  83 % one and invites a wrong conclusion.
- ⚠ `import -window` captures the mouse pointer when it is over the window — a ~16×38 block of
  differing pixels at the origin and nothing else. Check the difference bounding box before
  explaining stray pixels.
- ⚠ Test images copied into the prefix's `ICONS/` are removed again afterwards so the prefix
  keeps matching the shipped payload.
