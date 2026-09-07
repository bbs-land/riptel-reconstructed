# The start-up screen — how `ICONS\MENU.*` loads and fits together

Reference for **modifying the home screen**. Companion to [`demos.md`](demos.md), which establishes
that nothing is compiled into the binaries — every pixel of this screen comes off disk, so all of
it can be changed without touching a patcher.

Everything below is from the pristine `_original/files/ICONS/`. Command semantics are cited to the
RIPscrip 3.0 spec (`~/src/github.com/bbs-land/remote-imaging-protocol/version/3.0/ripscrip/`);
byte-level facts were read out of the files.

---

## 1. Load sequence

`RIPTEL.EXE` contributes one 10-byte string, `$>menu.fn$` (`.data` VMA `0x449dc8`), handed to
`RIP_QueryCommand`. Everything after that is file-driven:

```
RIPTEL.EXE                     RIP_ResetEnvironment, then $DTW$, then $>menu.fn$
  └── MENU.FN            643 B  entry point
        ├── $RESET$             clear the RIP environment
        ├── $MCURSOR(6)$        hourglass
        ├── BLUEBACK.FN  151 B  <<IF $COLORS$<"256">>   solid blue
        │   BLUEFADE.FN 3448 B  <<ELSE>>                dithered blue gradient
        ├── MENU.DEF    1655 B  define LAB1-9, CMD1-10, MSG1-10
        ├── MENU.MNU    1289 B  draw title, copyright, nine buttons
        │     └── REGISTER.FN  369 B   <<IF $TGMENU_ISREG$=0>>  (now dead — see §7)
        ├── MENU.MSE    1274 B  create nine mouse fields + entry/exit queries
        │     ├── REGISTER.MSE  64 B   <<IF $TGMENU_ISREG$="0">>  (now dead)
        │     ├── MENU.ENT     197 B   hover: draw status line
        │     └── MENU.EXT      98 B   un-hover: restore status line
        └── $MCURSOR(0)$        arrow
```

### Where the brief black frame at launch comes from

`$RESET$` clears the RIP environment to black, and nothing repaints until `BLUEBACK.FN` /
`BLUEFADE.FN` finishes. The window is therefore genuinely black from `$RESET$` until the
background scene completes — this is content-driven, not a bug in the windowed-launch or scaling
patches, and stock RIPtel does it too. `BLUEFADE.FN` (3,448 B of dithered gradient) takes
measurably longer than `BLUEBACK.FN` (151 B), so the black frame is *more* visible on the
high-colour path.

**Returning to the menu** (after a demo, or on disconnect) does not re-run `MENU.FN` — it runs
`MENU.RET` (750 B), which first calls `TELKILL.FN` (226 B) to tear down the previous screen's
mouse fields and queries, then `TELPORT.FN` (1105 B) to repaint the background, and only then
re-runs `MENU.DEF` → `MENU.MNU` → `MENU.MSE`. **If you add state in `MENU.FN`, `MENU.RET` will not
set it up.** Anything the menu needs must live in the `.DEF`/`.MNU`/`.MSE` trio that both paths
share.

`MENU.RET` also honours `<<IF $TGMENU_WIPES$="1">>$>WIPE01.FN$` (782 B) for the transition wipe.

## 2. File roles

| File | Bytes | Role |
|---|---:|---|
| `MENU.FN` | 643 | first-load entry point; chains everything below |
| `MENU.RET` | 750 | **return** path (post-demo / post-disconnect); teardown + rebuild |
| `MENU.DEF` | 1,655 | all user-visible strings: `LAB1-9`, `CMD1-10`, `MSG1-10` |
| `MENU.MNU` | 1,289 | draws the title, the copyright line and the nine button bitmaps |
| `MENU.MSE` | 1,274 | nine `1M` mouse fields; creates status-line backup port #1; wires hover queries |
| `MENU.ENT` | 197 | mouse-field **entry** — paste port #1 back, then draw `$&MSG<n>$` |
| `MENU.EXT` | 98 | mouse-field **exit** — paste port #1 back (erases the status line) |
| `BLUEBACK.FN` | 151 | flat blue background, <256-colour path |
| `BLUEFADE.FN` | 3,448 | dithered blue gradient; **works in 640×350 space** |
| `TELPORT.FN` | 1,105 | background repaint for the return path; re-asserts the prologue afterwards |
| `TELKILL.FN` | 226 | `1K` kill all mouse fields; `$OFF$` both entry/exit queries |
| `REGISTER.FN` | 369 | "Unregistered Evaluation Edition" banner — now unreachable |
| `REGISTER.MSE` | 64 | its mouse field (`ID=10`) — now unreachable |
| `TELBUT.BMP` | 8,982 | the button face, **151×52, 8 bpp** — one bitmap reused nine times |

## 3. The variable system

`MENU.DEF` defines nothing visual. It sets three families of text variables, and everything else
references them, so **strings live in exactly one place**:

```
!|1<ESC>0000$-=LAB1=Bookmarks$      ... LAB2=Demos  LAB3=Help  LAB4=Macros  LAB5=Questions
                                        LAB6=Quit   LAB7=Scrollback  LAB8=Setup  LAB9=Web
!|1<ESC>0000$-=CMD1=TGMENU_DIALDIR$ ... CMD2=>TELDEMOS.FN   CMD3=TGMENU_HELP(CONTENTS)
                                        CMD4=TGMENU_MACROS  CMD5=>TELQUEST.FN
                                        CMD6=TGMENU_EXIT    CMD7=TGMENU_SCROLLBACK
                                        CMD8=TGMENU_SETUP   CMD9=TGMENU_WEB
                                        CMD10=TGMENU_REGISTER
!|1<ESC>0000$=-MSG1=Visit your favorite Telnet sites$   ... MSG2-MSG10
```

Note the two different sigils — `$-=NAME=value$` for LAB/CMD and `$=-NAME=value$` for MSG. They
are not interchangeable; copy the form used by the family you are extending.

Consumers substitute with `<<NAME>>`:

- `MENU.MNU`: `…TELBUT.BMP|@809U<<LAB1>>` — bitmap, then the label drawn over it
- `MENU.MSE`: `…1000000ID=1:$<<CMD1>>$` — the field's host command
- `MENU.ENT`: `|@HSKA$&MSG<<FIELDID>>$` — indirect: `FIELDID` is the hovered field's `ID=n`, so
  one handler serves all nine buttons

**Consequence for editing:** to rename a button you change `MENU.DEF` only. To add a tenth button
you must touch `MENU.DEF` (LAB/CMD/MSG), `MENU.MNU` (a `1b` draw line) and `MENU.MSE` (a `1M`
field with a new `ID=`) — and pick an `ID` that does not collide with 10, which `REGISTER.MSE`
uses.

## 4. Geometry

World coordinates are **1280×960** (set by the `|fZKQO` prologue). Button 1 in `MENU.MNU`:

```
!|1b 3Y 7Y CC AY 0000000000 TELBUT.BMP |@809U<<LAB1>>
     x0 y0 x1 y1
```

`RIP_LOAD_BITMAP` (level 1, `b`) takes `x0 y0 x1 y1 duplicate_port:1 mode:1 flags:2 trans_color:2
res:4 filename`. Arguments are 2-digit **MegaNum** (base 36, `0-9A-Z`), so:

| MegaNum | `3Y` | `7Y` | `CC` | `AY` |
|---|---:|---:|---:|---:|
| decimal | 142 | 286 | 444 | 394 |

That is a 302×108 destination for a 151×52 source — **exactly 2× width**, and ~2.08× height. The
bitmaps are authored for the 640×480 RIP virtual space and scaled up by the command into the
1280×960 world. Keep that in mind when authoring replacements: a crisper button means a larger
`.BMP`, not a different rectangle.

The three columns start at MegaNum `3Y`/`DE`/`MU` and the three rows at `7Y`/`BS`/`FM`.

## 5. The status line, and why it is fragile

`MENU.MSE` builds a save/restore mechanism before wiring the hover handlers:

```
!|2p1000                        delete port #1 if it exists
!|2P10000NO1800010000           define port #1
!|2C05KJJT8KR10000NO18000000    copy that screen region into port #1
```

Then:

```
!|1<ESC>5000$MCURSOR(4)$$>menu.ent$      mode 5 = field ENTRY
!|1<ESC>6000$MCURSOR(0)$$>menu.ext$      mode 6 = field EXIT
```

`MENU.ENT` pastes port #1 back (erasing whatever was there), selects the **Dixon RFF outline
font**, and draws `$&MSG<<FIELDID>>$`. `MENU.EXT` just pastes port #1 back.

⚠ **This is a fixed-size restore.** The erase is a port paste of a fixed rectangle, so if the
status text ever renders larger than that rectangle the overflow can never be erased and
accumulates. That is exactly the full-screen bug documented in
[`../reverse-engineering.md`](../reverse-engineering.md) (the RFF font sizer was reading the real
client rect instead of the pinned stage). **If you change the status-line font, position or point
size, re-check it maximized** — the backup rectangle in `MENU.MSE` must still cover the text.

## 6. Coordinate prologue — required, and easy to get wrong

Every one of these files opens with:

```
!|J10      base math = MegaNum (base 36)
!|n2000    X/Y coordinate size = 2 bytes
!|M08      colour palette mapping mode
!|fZKQO    world coordinates = 1280×960
```

`ZKQO` is two MegaNum pairs: `ZK` = 35×36+20 = **1280**, `QO` = 26×36+24 = **960**. Useful as a
worked example of the encoding — every coordinate in these files reads the same way.

`TELPORT.FN` re-asserts it after calling `BLUEFADE.FN`, with the reason in a comment: *"Bluefade
does things at 640x350, so we need to reset our environment back to 1280x960 world coordinates."*

Any scene reached after a `!|*` reset, or after any script that changes the world frame, must
re-send the prologue or its 2-digit MegaNum arguments are misparsed and the command is silently
ignored. This is the single most common way to make an edit "do nothing".

## 7. Registration gating is now dead code

Two conditionals reference registration state:

```
MENU.MNU : !|1<ESC>0000<<IF $TGMENU_ISREG$=0>>$>register.fn$<<ELSE>>$NULL$<<ENDIF>>
MENU.MSE : !|1<ESC>0000<<IF $TGMENU_ISREG$="0">>$>register.mse$<<ELSE>>$NULL$<<ENDIF>>
```

`REGISTER.FN` draws the *"Unregistered Evaluation Edition"* banner (or *"Evaluation Edition from
&lt;origin&gt;"* when `$TGMENU_ORIGIN$` is set); `REGISTER.MSE` puts an `ID=10` field on it bound to
`CMD10 = TGMENU_REGISTER`.

Since `isRegistered()` is patched to return 1, both branches take `$NULL$` and the banner never
draws — which is why the home screen has no notice on it. The files are still installed and
harmless. Note the two conditionals compare differently (`=0` vs `="0"`); if you ever repurpose
that space, match the form already in the file rather than assuming either works.

`CMD10`/`MSG10` are likewise defined in `MENU.DEF` but unreachable.

## 8. `$COLORS$` overflow — the flat-vs-gradient background bug

**Symptom:** on any modern display the home screen draws the flat `BLUEBACK.FN` blue instead of the
`BLUEFADE.FN` gradient, even though the machine has far more than 256 colours.

Every scene picks the background the same way — 15 files, one identical line:

```
!|1R00000000<<IF $COLORS$<"256">>BLUEBACK.FN<<ELSE>>BLUEFADE.FN<<ENDIF>>
```

**Root cause, verified live** (`tncolors.py`, RIP_QUERY mode 0):

| Probe | Reply |
|---|---|
| `$COLORS$` | `4294967296` — 2³² |
| `<<IF $COLORS$<"256">>LOW<<ELSE>>HIGH<<ENDIF>>` | `LOW` |
| `<<IF $COLORS$="4294967296">>SEQ<<ELSE>>SNE<<ENDIF>>` | `SEQ` |
| `<<IF $COLORS$="0">>ZERO<<ELSE>>NONZERO<<ENDIF>>` | `ZERO` |
| `<<IF $COLORS$<"1">>LT1<<ELSE>>GE1<<ENDIF>>` | `LT1` |

`$COLORS$` equals **both** `"4294967296"` and `"0"`, and is less than `"1"` — so `<<IF>>` compares
**numerically after parsing operands into 32-bit integers**, and 2³² wraps to 0. `0 < 256` is true,
hence the low-colour branch.

The handler is `0x100180ff`: `GetDeviceCaps(PLANES) * GetDeviceCaps(BITSPIXEL)` gives an index
0..32 into a jump table at `0x10018278`; each case loads a pre-baked decimal string equal to 2^bits
(`"2"`, `"4"`, … `"16777216"`, `"2147483648"`, `"4294967296"`). A 32-bpp display lands on index 32.

**Fix (patch N in `patch_ripscrip.py`):** repoint the index-32 slot at the index-24 case, so 32-bpp
reports `16777216`. Data-only — one DWORD, no code change. It is also the more truthful answer:
32-bpp is 24 bits of colour plus 8 of alpha/padding, so there really are 2²⁴ distinct colours. And
it stays inside signed 32-bit, so the comparison behaves. Verified after patching:
`$COLORS$` → `16777216`, conditional → `HIGH` → `BLUEFADE.FN`.

Index 31 (`"2147483648"`) overflows signed 32-bit too, but `PLANES*BITSPIXEL == 31` is not a real
configuration, so it is left alone.

> **Resolves an open question in the spec.** `5.2-templates-and-conditionals.md` notes that for the
> values seen in the corpus (16/256/65536) lexical and numeric comparison agree, so which the
> driver performs was untestable. It is **numeric, with 32-bit truncation** — `"4294967296"`
> compares equal to `"0"`, which no lexical comparison would do.

### ⚠ `<<IF>>` requires a *variable* on the left-hand side

`<<IF "16777216"<"256">>` — a literal on the left — raises a **modal error dialog**,
*"Invalid variable name in IF pre-processor expression"* (`Ripscrip.dll` `.data` `0x82010`), and
**blocks the engine** until dismissed. Only `<<IF $VAR$ op "literal">>` is valid. Worth knowing
twice over: it is easy to introduce while editing a `MENU.*` conditional, and because the modal
stalls processing it looks like the script silently stopped rather than errored.

## 9. Character encoding

> See [`../fonts.md`](../fonts.md) for the full picture: which font file drives which half of the
> display, and why the same byte means different characters in each.


The scripts are 8-bit, single-byte, CRLF-terminated. High bytes appear only in the drawn text.

The copyright line in `MENU.MNU` (offset `0x11e`, and identically in `TEL3X2.MNU`, `TEL3X3.MNU`
and `TELLISTS.MNU` — **four files**) is:

```
!|@HI4QCopyright \xa8 1997  TeleGrafix Communications, Inc.  All Rights Reserved
```

Byte `0xA8` renders on screen as **©**, but is not © in any standard code page:

| Code page | `0xA8` decodes as | byte for © |
|---|---|---|
| CP437 | `¿` U+00BF | **no © exists in CP437** |
| CP850 | `¿` U+00BF | `0xB8` |
| CP1252 | `¨` U+00A8 | `0xA9` |
| Latin-1 | `¨` U+00A8 | `0xA9` |

⚠ **Corrected 2026-09-07 — measured, superseding the working model below.** The RFF outline
fonts are **not CP437 at all.** Probed through RIPscrip over telnet (`!|y` once, then `!|@` per
line — harness `research/assets/tnrff.py`), **Marin** and **Dixon** give an *identical*
Latin/typographic high range with **no box drawing, no shade ramp and no Greek block anywhere**
in `0x80`-`0xFF`:

| | | | | | | | |
|---|---|---|---|---|---|---|---|
| `A0` „ | `A1` À | `A2` Â | `A3` È | `A4` Ê | `A5` Ë | `A6` Î | `A7` Ï |
| `A8` **©** | `A9` **®** | `AA` ™ | `AB` ‹ | `AC` › | `AD` Ù | `AE` Û | `AF` ↵ |

- **`0xA8` = © is confirmed**, so the corpus copyright line renders as intended and the warning
  below still stands. `0xA9` = ®.
- The table is **shared, not per-font**: Marin and Dixon agree byte for byte. (Symbol is the
  exception — it is a symbol font and renders Greek.)
- It is **not** CP437, **not** CP1252 (© would be at `0xA9`), and **not** Mac Roman (which has
  ® at `0xA8` and © at `0xA9` — transposed relative to this). The exact encoding is still
  unidentified; naming it needs the `.RFF` format parsed.
- ⚠ This is the *graphics* side only. The **terminal** text area is a separate font system
  entirely — the MicroANSI bitmap container, which **is** true CP437. See
  `research/cp437-terminal-font.md`.
- ⚠ Harness note: the engine allows only a handful of outline-style changes per session.
  Exceeding it raises *"Graphics style has been locked too many times"* and **drawing stops** —
  set `!|y` once per font and keep it to about four per run.

<details><summary>Superseded working model (kept for provenance)</summary>

**Working model** (maintainer's, from rendering tests): the graphics-side **RFF fonts** are
essentially CP437 — box-drawing characters do appear in the high range — with **one or two
codepoints swapped**, `0xA8` → © being one of them. This is a hypothesis, not a decoded fact:
`FONTS/MARIN.RFF` (56,526 B) has not been parsed, and this applies to the *visual* fonts, not the
terminal text area.

</details>

⚠ **Do not "correct" `0xA8` to `0xA9` or to a UTF-8 `©`.** It works as-is; changing it will render
something else. If you need certainty before editing, render bytes `0xA0`–`0xAF` in Marin through
the app and read off the actual mapping. Keep new text ASCII where you can.

Fonts referenced by the start-up screen: **Marin** (title + copyright, `MENU.MNU`) and **Dixon**
(button labels and the status line, `MENU.MNU` / `MENU.ENT`). Both are RFF outline fonts in
`FONTS\`; there are 7 `.RFF` and 9 legacy BGI `.CHR` files.

## 10. How to modify the screen in this project

`ICONS\` files are ordinary content, so no patcher work is involved. Drop replacements into
**`_transform/_inner/ICONS/`** and `./run/stage` overlays them onto the payload — subdirectories are
preserved, `_inner/` wins over the stock file, and each overlay is logged with
`(REPLACES staged file)` so a shadow is never silent. See the overlay table in
[`../reverse-engineering.md`](../reverse-engineering.md).

Line endings and encoding: `run/stage` converts `.txt .md .ini .nfo .diz .bat .cmd` to CRLF and
copies everything else **byte-exact** — so `.FN`, `.DEF`, `.MNU`, `.MSE`, `.ENT`, `.EXT`, `.RET`
and `.RIP` ship exactly as authored, deliberately. A real RIPscrip tool (RIPaint and friends)
already emits CRLF and 8-bit bytes, so this is a non-issue for tool-authored files; it only
matters if a file is hand-edited in a general-purpose text editor that silently converts to LF or
re-encodes to UTF-8.

Checklist for a change:

1. Text only → `MENU.DEF` alone.
2. Layout → `MENU.MNU` (draw) **and** `MENU.MSE` (hit rectangles) must stay in sync; nothing
   validates that they agree.
3. New button → `MENU.DEF` + `MENU.MNU` + `MENU.MSE`, with an unused `ID=` (10 is taken).
4. Anything reached from the return path → verify via a demo round-trip, since `MENU.RET`, not
   `MENU.FN`, rebuilds it.
5. Status-line changes → re-check **maximized** (§5).
6. After any `!|*` or world-frame change → re-send the prologue (§6).
