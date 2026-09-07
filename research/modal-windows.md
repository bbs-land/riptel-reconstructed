# Modal & secondary windows — what exists outside the main window

Inventory of every window the app can put on screen besides the main `riptel` window, with **who
owns it** and **whether it is actually modal**. Built for the two open modal bugs in `TODO.md`
(input leaking to the window behind an engine message box; modals not centred), but it is a
general map.

Addresses are from the **stock** `_original/files/` binaries (RIPTEL.EXE base `0x400000`,
Ripscrip.dll base `0x10000000`). Method: enumerate `RT_DIALOG` resources, then decode the pushed
arguments at every `DialogBoxParamA` / `CreateDialogParamA` / `DialogBoxIndirectParamA` /
`CreateDialogIndirectParamA` / `MessageBoxA` / `WinHelpA` call site.

## The short version

| | |
|---|---|
| Main window | class `riptel`, created once @`0x409900` (title starts as `RIPtel (Initializing)`) |
| Modal dialogs (EXE) | 25 `DialogBoxParamA` sites, 34 `RT_DIALOG` templates |
| **Modeless** dialogs (EXE) | **4** `CreateDialogParamA` sites — **two pass a NULL owner** |
| Dialogs (DLL) | 2 modal + 1 modeless, all `*IndirectParam` (template pointer, not an id) |
| `MessageBoxA` | **173** sites in the EXE, **272** in the DLL |
| WinHelp | 51 `WinHelpA` sites, all on `riptel.hlp` |
| Common dialogs | file open/save + print, reached through `ff25` import thunks |

⚠ **Two corrections to earlier notes, both load-bearing:**

1. `research/reverse-engineering.md` said *"`DialogBoxParamA(hInst, 490, NULL, 0x40a012, 0)`
   @0x40a374 means **only id 490 is ever shown**; id 2 is a near-identical older twin"*. That is
   **backwards**. The two are different windows on different paths, and they share dlgproc
   `0x40a012`:
   - **id 490** is shown by **`CreateDialogParamA`** @`0x40a37a` — **modeless, owner NULL**. This is
     the **startup splash**.
   - **id 2** is shown by **`DialogBoxParamA`** @`0x40a003` — properly modal. This is
     **Help ▸ About**.
   Neither is dead. (It also explains the splash sitting on screen while the main window still
   said "(Initializing)" during the portable-build testing.)
2. `TODO.md` guesses the "Cannot Continue" box is *"a message box created with a NULL owner"*.
   **It is not** — it passes `hWnd = [inst+0x66]`, the engine instance's window handle, i.e. the
   main window. See "Engine message boxes" below. Whatever breaks input routing there, a missing
   owner is not it.

## Main window

| | |
|---|---|
| Class / title | `riptel` / `RIPtel (Initializing)` → `RIPtel (No Connection)` → `RIPtel (…)` |
| Created | `CreateWindowExA` @`0x409900` (patched builds route this through `create_stub`) |
| Handle cached at | `[0x44f55c]` (used as the owner for many message boxes) |
| Engine's copy | `[inst+0x66]` inside Ripscrip.dll — the same HWND |

Child windows (not modal, listed for completeness): the status bar and its fields —
`CreateWindowExA` @`0x420d02` and @`0x420e50` (class `StatusField`, parent `[0x44c340]`).

## EXE dialogs — modal (`DialogBoxParamA`)

All owned; the owner is whatever the caller had (`[ebp+8]`, `[esp+…]`, or `eax`), which is the
main window or the invoking dialog. Templates are `MODALFRAME|POPUP`; ✔ in **Ctr** = the template
already carries `DS_CENTER` (the patcher adds it to the rest — see `patch_riptel.py`,
"DS_CENTER added to 15 dialog templates").

| id | Caption | Items | Ctr | Shown at |
|---|---|---|---|---|
| 1 | RIPtel Setup | 40 | ✔ | `0x40de95` |
| 2 | About RIPtel Visual Telnet | 28 | | `0x40a003` (Help ▸ About) |
| 4 | Keystroke Macro Editor | 9 | | `0x40b999` |
| 5 | Auto-Executing Keystroke Macros | 30 | | `0x40bd5a` |
| 6 | Define a Keystroke Macro | 8 | | `0x40c131` |
| 7 | Scrollback (Review) | 9 | ✔ | `0x41349e` |
| 8 | Search Through Scrollback | 6 | ✔ | `0x413e73` |
| 13 | Your Evaluation Period Has Expired | 8 | ✔ | `0x404238` — dead in patched builds |
| 14 | Unregistered Version of RIPtel… | 11 | ✔ | `0x4040b3` — dead in patched builds |
| 15 | Feature No Longer Available | 9 | ✔ | `0x404373` — dead in patched builds |
| 16 | Enter a World Wide Web Address | 4 | | `0x419857` |
| 99 | Enter a RIPscrip Command Expression | 4 | | `0x4065f8` |
| 101 | Purchase RIPtel Visual Telnet | 41 | | `0x402a4f` — dead in patched builds |
| 102 / 103 | Buying or Registering RIPtel… / Win31 variant | 9 / 12 | | `0x403f87` — **id chosen at
runtime**: `push 0x66` (102) or `push 0x67` (103) at `0x403f7b`/`0x403f7f`. Dead in patched builds |
| 300 | **Bookmarks** (the dialling directory) | 10 | ✔ | `0x415392` |
| 301 | Sort Bookmarks | 12 | ✔ | `0x415996` |
| 302 | Bookmark Editor | 26 | ✔ | `0x416367` |
| 304 | Connect With Which System? | 7 | ✔ | `0x417cb0` |
| 491 | RIPtel 3.1 Software Licensing Agreement | 4 | ✔ | `0x40a4f3` — **suppressed** in patched builds (gate @0x4099da) |
| 591 | **Did You Know?** | 4 | | `0x41924d` — **suppressed at startup** in patched builds (@0x409d64) |
| 998 | Register RIPtel Visual Telnet | 38 | | `0x403517` — dead in patched builds |
| 2069 | Add New Bookmark | 16 | ✔ | `0x418394` |
| 104 | Toolbench | 6 | | `0x41b05d` |
| 105 | Toolbench Editor | 16 | | `0x41a42a` |
| — | (template id in `eax`, computed) | | | `0x418cc7` |

Templates present but with no decoded `DialogBoxParamA` site: **9**, **11**, **306**, **307**
(all untitled 200×58, 3–5 items — almost certainly the shared small prompt/confirm boxes reached
through the computed-id site `0x418cc7`), **10** "RIPtel Registration", and **305** (untitled,
1 item — see modeless below).
⚠ Sites whose template id is not a literal — `0x403f87` (102/103, branch above) and `0x418cc7`
(id in `eax`) — mean a plain "which ids are reachable" scan under-reports. Check the branch.

## EXE dialogs — modeless (`CreateDialogParamA`) ⚠

**This is where the modal bugs most likely live.** A modeless dialog does not disable its owner,
and with a **NULL owner** it is not even kept in front of the main window.

| id | Caption | Owner passed | Shown at |
|---|---|---|---|
| **490** | About RIPtel Visual Telnet (**startup splash**) | **`0x0` — NULL** | `0x40a37a` |
| **303** | **Connecting to System** | **`0x0` — NULL** | `0x417261` |
| 199 | Printing | `[ebp+8]` | `0x40c9b8` |
| 305 | (untitled, 1 item) | `[esp+0x10]` | `0x418ac5` |

The **connecting dialog (303)** and the **startup splash (490)** are therefore *not* modal to the
app and are *not* owned by it. Note this contradicts the working assumption in `CLAUDE.md` that
Alt+Enter is "swallowed while the connecting modal is up" — worth re-testing, because whatever is
eating the keystroke, it is not modality.

## DLL dialogs (`*IndirectParamA`)

The engine builds/loads templates and passes a **pointer**, so there is no resource id at the call
site. Its own `RT_DIALOG` resources are ids **204**, **205** ("Select one of the following"),
**600–607** (untitled, 282 units wide — the RIP query/prompt family) and **608**
("Extracting Resources").

| API | Site | Owner passed |
|---|---|---|
| `DialogBoxIndirectParamA` (modal) | `0x10003464` | `[ebp+0xc]` |
| `DialogBoxIndirectParamA` (modal) | `0x100187f0` | `[esi+0x66]` — main window ✔ |
| `CreateDialogIndirectParamA` (**modeless**) | `0x10044edd` | `[ebx+0x66]` — main window |

## Message boxes

### Engine message boxes (Ripscrip.dll) — the "Cannot Continue" family

These are the ones `TODO.md` is chasing. **All five pass the main window as owner:**

| Site | Text | Caption | Owner |
|---|---|---|---|
| `0x10028a98` | End of document. | Cannot Continue | `[eax+0x66]` |
| `0x10028c4f` | Beginning of document. | Cannot Continue | `[eax+0x66]` |
| `0x1004b030` | You must select one of these buttons first | Cannot Continue | `[esi+0x66]` |
| `0x1004b248` | You must select one of these buttons first | Cannot Continue | `[ebx+0x66]` |
| `0x1004cfa3` | You must select one of these buttons first | Cannot Continue | `[eax+0x66]` |

So the owner is correct and `MessageBoxA` should be disabling the main window for the duration.
⚠ **Next thing to suspect instead:** the DLL **pumps the message queue itself** between draw steps
(`PeekMessageA` ×2 @IAT `0x100966a8`, `DispatchMessageA` @`0x10096694` — see
`research/reverse-engineering.md`, the `paint_now` notes). A nested pump running while a message
box is up is a much better fit for "input still reaches the app behind the box" than a missing
owner. Check what runs on the engine side while `MessageBoxA` is blocking.

### Owner census

| Binary | Sites | NULL owner | Owned |
|---|---|---|---|
| RIPTEL.EXE | 173 | **7** | 166 |
| Ripscrip.dll | 272 | **223** | 49 |

The DLL's 223 NULL-owner boxes are overwhelmingly internal diagnostics with a function name as the
caption (`bgiSetFontStyle( hRip,)`, `dibBitmapToDIB()`, `ripMessage() Error!`, …) — they should
never fire in normal use, but each one is an un-owned popup if it does. Same for the EXE's seven
(`0x4174b2` "Telnet Async Host Lookup Error!", `0x41bbf0`/`0x41bdba`/`0x41be35`/`0x41bec2`/
`0x41bf96` DIB helpers, `0x42b78e` Zmodem time conversion).

User-facing EXE message boxes worth knowing (all owned): "Download Confirmation" `0x407c78`;
"Warning! You Are Currently Online!" `0x408182`; "System Menu Notification" `0x40df34`;
"Connection Error" `0x417829`/`0x418065`/`0x4180b8`; "Can't Add Bookmark" `0x4181c6`;
"Add Bookmark Warning" `0x418208`/`0x41827c`/`0x418369`; "Macro Error" (13 sites, `0x40a78b`…
`0x40b12e`); "Scrollback Error"/"Search Results" `0x411cea`…`0x41311f`; "Clipboard Error"
`0x412e74`…`0x412ee3`; "Zmodem Error"/"Zmodem Message" `0x4202ff`/`0x420318`;
"Tool Execution Confirmation" `0x41b025`; "User Confirmation" `0x41b437`;
"RIPTel Dialing Window" `0x417069`; "Invalid RIPscrip Driver DLL" `0x4092b9`.
The "Video Configuration Suggestion" pair (`0x409def`, `0x409e43`) is the performance nag the
patcher already suppresses (`video-nag jl->jmp` @`0x409e07`).

## Help windows (WinHelp)

51 `WinHelpA` sites, **every one** on `riptel.hlp` — the only real WinHelp file in the payload
(`RIPSCRIP.HLP` and `MESSAGES.HLP` are TeleGrafix string tables, not WinHelp; see `TODO.md`).
Owner is `[ebp+8]` (the invoking dialog) or `[0x44f55c]` (the main window). The `data` argument is
the context id; commands seen are `1` (HELP_CONTEXT, 46 sites), `2` (HELP_QUIT, `0x4060c4`),
`3` (HELP_INDEX, `0x406e31`/`0x407b6f`), `4` (`0x407cf8`) and `0x101` (`0x407b95`).
WinHelp opens a **separate top-level window owned by winhlp32.exe**, so it is outside this app's
modality entirely — and on modern Windows `winhlp32.exe` may not be installed at all.

## Common dialogs (comdlg32)

Reached through `ff25` import thunks, so they do not show up in an `ff15` scan:

| Function | Thunk | Called from |
|---|---|---|
| `PrintDlgA` | `0x41ba04` | `0x40cf51` |
| `GetOpenFileNameA` | `0x41ba0a` | `0x418a66` |
| `GetSaveFileNameA` | `0x41ba10` | `0x418a5f` |

System-owned modal dialogs; their placement follows the `OPENFILENAME`/`PRINTDLG` owner field, not
`DS_CENTER`, so the centring task cannot fix these the same way.

## Measured behaviour of an engine/error message box (2026-09-07)

Maintainer's report: *"I can select the main window, the modal is hidden from view … unable to do
anything, but the visible modal is lost … appears in the upper right corner … you can't interact
and no indication why."* Reproduced and measured, and it refines the diagnosis again.

**Harness** (repeatable, no mouse needed — synthetic mouse input does not reach the engine):
point the app at a dead port, `RIPTEL.EXE "telnet://127.0.0.1:9"`, and the winsock error path
raises an owned `MessageBoxA` within a second. A listener that *accepts and holds*
(`telnet://127.0.0.1:<port>`) instead keeps dialog **303 "Connecting to System"** on screen for
measuring. ⚠ `<<IF "literal"<"x">>` does **not** raise its modal when sent as plain stream text —
that path is the RIP_QUERY evaluator, not the text stream; don't waste time on it as a trigger.

### It IS modal — the bug is z-order, not modality

| step | stacking (bottom → top) |
|---|---|
| box appears | `RIPtel (No Connection)`, **`TelnetProcessEvent() - Main`** |
| after activating the main window | **`TelnetProcessEvent() - Main`**, `RIPtel (No Connection)` |

The main window **can be raised above its own modal**. `MessageBoxA` correctly disables the owner
(hence "unable to do anything"), but nothing keeps the box in front, so the user is left with a
dead window and no visible reason. This is the whole defect — not input leaking, and not a missing
owner.

### Placement and z-order: it is the **window manager**, not RIPtel, and not DPI

Measured on `:1` (COSMIC desktop), main window 1280×998 at +1080+250:

| what | box size | box position | box **right** edge |
|---|---|---|---|
| 192 DPI | 533×133 | +1888+310 | **2421** |
| 96 DPI | 265×76 | +2155+310 | **2420** |

⚠ **DPI is not the cause** — it was the obvious suspect and it is wrong. At 96 DPI the box is
still in the upper right; only its *size* changes. Both land with the same **right** edge (~2420)
and the same top (310) — i.e. pinned to the main window's top-right corner (+60,+60), which is
`DS_CENTER` not being applied at all.

**But USER32/Wine is doing the right thing.** Run the identical build on a bare `Xephyr :3
-screen 1600x1200` with **no window manager**: main window 1280×997 at +5+56, box 532×132 at
**+534+559** — box centre (800, 625) against screen centre (800, 600), i.e. correctly centred
(the 25 px is the WM-less frame difference). So the misplacement appears only once a WM is in
play.

**The X-level hints are already correct.** On the real desktop the message box carries:

```
WM_TRANSIENT_FOR(WINDOW): window id # <the main window>
_NET_WM_WINDOW_TYPE(ATOM) = _NET_WM_WINDOW_TYPE_DIALOG
```

so the app, Wine, and the protocol are all saying "this is a modal dialog owned by that window".

**The WM ignores it.** WM is `_NET_WM_NAME = "Smithay X WM"` (COSMIC's XWayland WM). Measured:

| action | result |
|---|---|
| baseline stacking | main, **box** (box on top ✔) |
| activate the main window | **box**, main — *the parent is raised over its own modal* ✘ |
| request `_NET_WM_STATE_ABOVE` on the box | **rejected** — property stays `SKIP_TASKBAR` only |
| request `_NET_WM_STATE_MODAL` on the box | **rejected** — property stays `SKIP_TASKBAR` only |

…even though the WM **advertises both** `_NET_WM_STATE_MODAL` and `_NET_WM_STATE_ABOVE` in
`_NET_SUPPORTED`. It claims support and does not implement them, and it does not keep a
`WM_TRANSIENT_FOR` dialog above its parent.

⚠ **This is the same WM behaviour that defeated the `snap43` Y pull-up** (see
`research/reverse-engineering.md` — app-initiated position changes are ignored on this desktop).
Two independent symptoms, one cause.

### What this means for the two TODO items

- **"Input should go to an open modal"** — there is nothing to fix in the binary. `MessageBoxA`
  already gets the right owner, already disables the main window (which is exactly why the app
  feels dead), and Wine already sets `WM_TRANSIENT_FOR` + `_NET_WM_WINDOW_TYPE_DIALOG`. The defect
  is that COSMIC's XWM raises the parent over its transient child.
- **The `MB_TOPMOST` / `MB_SETFOREGROUND` idea will not work here.** `MB_TOPMOST` is Wine asking
  for `_NET_WM_STATE_ABOVE`, which this WM **rejects** (measured above). Do not spend a patch on
  it on the strength of the API docs.
- Forcing the main window as owner where NULL is passed (7 EXE / 223 DLL sites) is still worth
  doing on its own merits — un-owned popups are wrong regardless — but it will not change this
  symptom, because the boxes the user actually hits are already owned.
- **Verify on real Windows before treating any of this as a RIPtel bug.** On Windows, clicking a
  disabled owner flashes its modal and keeps it in front; this failure mode most likely does not
  exist there at all. Per `README.md` ("Why this exists"), Wine-only misbehaviour is **deferred by
  default** — the project bar is "usable as a RIPscrip 2/3 reference implementation", not
  correctness of the 1997 application, so this is recorded rather than patched.
- **Still worth doing on its own merits** (tracked in `TODO.md`): give the genuinely un-owned
  windows an owner — dialogs **303** and **490**, plus the one user-facing NULL-owner message box
  `0x10028237` "Session Paused". Un-owned top-level popups are wrong regardless of WM. The other
  ~229 NULL-owner boxes are developer diagnostics (captions like `dibBitmapToDIB()`, and seven that
  are literal build paths such as `C:\src\rip3\dll32\Images\DibShow.cpp`) — deliberately left
  alone.
- If a mitigation is wanted anyway, it has to be something the WM cannot override — e.g. not using
  `MessageBoxA` at all and drawing the notice into the RIP canvas — which is a much larger change
  than either TODO item assumes.

## Reproducing this inventory

No checked-in tool yet — it was done with a throwaway script that: enumerates `RT_DIALOG` via
`pefile`, then for each `ff15 <iat>` call site disassembles backwards with capstone and keeps the
last *n* `push` instructions (the stdcall arguments, in reverse). `_transform/scripts/dump_dialog.py`
already decodes a single template control-by-control (`--list`, `--id N`).
⚠ Two traps if it gets rebuilt: the `DLGTEMPLATE` header is **18** bytes before the
menu/class/title strings (not 16), and a byte-pattern scan for `ff15 <iat>` **must** be bounded to
`.text` or it also matches injected `.patch` stubs.
