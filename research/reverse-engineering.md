# RIPtel 3.1 — Reverse-Engineering & Patch Reference

Durable RE findings for the RIPtel 3.1 patch project. This is the permanent record
(checked in). Session-transient state lives in `../WORKING.md` (NOT checked in); the
installer manifest lives in `./install-findings.md`.

The **canonical source of truth for every code patch is the two patcher scripts**:
`../_transform/scripts/patch_riptel.py` (RIPTEL.EXE) and `../_transform/scripts/patch_ripscrip.py` (Ripscrip.dll).
The addresses below document what those scripts do and why. If a script and this doc
disagree, the script wins — update this doc.

---

## What this project is

Reverse-engineer + binary-patch the 1997 RIPtel 3.1 Visual Telnet (a RIPscrip BBS
client) with no source, so it: runs on Windows 7+ per-user, is registered as
"RIPtel User", has no eval time-bomb, launches windowed/centered/resizable, is
DPI-aware, and **scales its RIP graphics cleanly to any window size** (supersampled).

- Original (unpatched-but-relocatable) payload: `../_original/files/` (**NEVER edit — see CLAUDE.md**)
- Original installer: `../_original/installer/` (**NEVER edit**)
- Deliverable: `../temp/staged/`
- The before/after Wine bottles used for the install analysis have been removed from the repo;
  their findings are captured in `./install-findings.md`.

## Toolchain / paths (recreate as needed)

- **Patchers:** `../_transform/scripts/patch_riptel.py`, `../_transform/scripts/patch_ripscrip.py` — need `keystone-engine`.
- **keystone venv:** `python3 -m venv <SCRATCH>/venv && <SCRATCH>/venv/bin/pip install keystone-engine`.
- **Disassembly:** `objdump -d` of the `_original/files/` binaries (AT&T). Note objdump misaligns in
  a few data-adjacent spots (e.g. around 0x10065431) — disassemble from the exact file
  offset there.
- **RIPscrip 3.x spec** (user's in-progress protocol RE; this app is the CANONICAL
  interpretation): `/home/tracker1/src/github.com/bbs-land/remote-imaging-protocol (original)/version/3.x/ripscrip/`.
  Cross-references HLP + demo corpus + SyncTERM. Most relevant:
  `11-level-1-commands.md` (RIP_MOUSE `1M`, RIP_BUTTON `1U`, RIP_BUTTON_STYLE),
  `12-level-2-commands.md` (`2C` RIP_PORT_COPY), `14-host-commands.md` (mouse-field
  entry/exit queries, `ID=n:`, `$FIELDID$`, status line).

## Build + test (Wine)

```
$SCRATCH/venv/bin/python _transform/scripts/patch_riptel.py   _original/files/RIPTEL.EXE   out/RIPTEL.EXE
$SCRATCH/venv/bin/python _transform/scripts/patch_ripscrip.py _original/files/Ripscrip.dll out/Ripscrip.dll
# Wine prefix (Windows 7, NO ctl3d32 in system32/syswow64), bottles runner soda-11.0-5:
R=~/.var/app/com.usebottles.bottles/data/bottles/runners/soda-11.0-5
export WINEPREFIX=$SCRATCH/wt3 WINEDLLOVERRIDES="ctl3d32=n" WINEDEBUG=-all
APP="$WINEPREFIX/drive_c/users/$USER/AppData/Local/Programs/RIPtel"
cp out/RIPTEL.EXE "$APP/"; cp out/Ripscrip.dll "$APP/"
cd "$APP"; setsid "$R/bin/wine" RIPTEL.EXE "telnet://vert.synchro.net" </dev/null &
```
- INIs must be seeded (path-substituted) into `$WINEPREFIX/drive_c/windows/RIPTEL.INI` &
  `RIPSCRIP.INI` — replace `{INSTALLDIR}` with **python str.replace, NOT sed** (backslashes).
- Prefer the `telnet://host` launch arg over typing (shared-display keystrokes collide).
- Headless-test caveats: `xdotool`/`wmctrl` are not installed (use `xwininfo`/`xprop`/`import`
  + XTEST helpers). `import -window` does NOT capture the OS mouse cursor. XResizeWindow
  triggers wine WM_KILLFOCUS (destroys the OS caret; unrecoverable synthetically) and does
  NOT go through the modal resize loop (so WM_ENTERSIZEMOVE/EXITSIZEMOVE-based behavior and
  real maximize must be verified by a human).

## Design decisions

- RIP virtual res = 640×480; engine native/max stage = **1280×960** (demo ICONS/*.RIP are
  1280×960; consts `0x500`/`0x3c0` at 0x10008eb2/0x10008ec3). Engine scales any content res
  to the 4:3 stage.
- Chose "pin the stage at 1280×960 + StretchBlt present to the window" over "render at window
  size" — keeps crispness, avoids losing live content on canvas realloc.
- Downscale = HALFTONE (crisp). Upscale = nearest-3× intermediate (3840×2880, ~44 MB) →
  HALFTONE downscale (supersample). **This makes the app want ~2012+ hardware.**
- The engine has 6 canvas→window blit paths (all use the window DC at instance+0x6a): the
  WM_PAINT present + 5 incremental. The present became a StretchBlt; the 5 incremental were
  redirected to InvalidateRect(whole window) so everything presents through the one scaled path.

---

## Patch reference — RIPTEL.EXE  (`_transform/scripts/patch_riptel.py`; .text VMA→file = VMA−0xC00)

Cracks & cosmetics:
- `isRegistered()`@0x40448a → always 1: NOP the 4 reject branches 0x404492/0x40449a/0x4044a2/0x4044b4 (`74 xx`→`90 90`). Removes registration AND the 60-day bomb (expiry is gated behind isReg at 33 sites).
- `evalDays()`@0x404689 → `mov eax,0x3c; ret` (belt-and-suspenders).
- Registered name: embed `"RIPtel User\0"`@0x447ca8 (over dead "Unregistered evaluation edition"); About @0x40a1c3 `74 1c`→`eb 1c`, name ptr @0x40a1e1 →0x447ca8.
- High-res perf nag: @0x409e07 `7c 4b`→`eb 4b`.
- DS_CENTER OR'd into 15 dialog templates (.rsrc walk).

Injected `.patch` section @ VMA **0x495000** (RVA 0x95000, chars 0x60000020):
- `create_stub` — prepended **DPI-aware injection** (`GetModuleHandleA("user32.dll")`@0x45b670 → `GetProcAddress("SetProcessDPIAware")`@0x45b72c → call), then window sizing (content 1280×960, fallback 800×600) / centering / style (WS_OVERLAPPEDWINDOW 0x00CF0000). Strings at section **+0xF00** "user32.dll", **+0xF20** "SetProcessDPIAware".
- `wndproc_hook` — dispatch on msg:
  - WM_ENTERSIZEMOVE(0x231) → set shared flag `[0x100a1814]=1` (DLL global; see below).
  - WM_EXITSIZEMOVE(0x232) → clear flag, `snap43`, `InvalidateRect`(0x45b9ec).
  - WM_SYSKEYDOWN(0x104) + VK_RETURN(0x0D), non-repeat → **Alt+Enter fullscreen toggle** via ShowWindow(0x45b91c) SW_MAXIMIZE(3)/SW_RESTORE(9) based on GetWindowLongA(0x45b9a0)&WS_MAXIMIZE(0x01000000).
  - WM_SIZE(5) → if resizing-flag set, pass to orig; else `snap43` (4:3 client snap).
  - mouse 0x200–0x209 → remap window→1280×960 stage (letterbox-aware).
  - else → jmp orig wndproc 0x407345.
  - `snap43` subroutine: GetClientRect(0x45b908)/GetWindowRect(0x45b8f8)/MoveWindow(0x45b94c) to make the CLIENT exactly 4:3.
- Redirects: CreateWindowExA call @0x409900 → create_stub; lpfnWndProc operand @0x40989f: 0x407345 → hook.
- Key IATs: GetSystemMetrics 0x45b904, CreateWindowExA 0x45b9ac, GetClientRect 0x45b908, GetWindowRect 0x45b8f8, MoveWindow 0x45b94c, GetWindowLongA 0x45b9a0, ShowWindow 0x45b91c, InvalidateRect 0x45b9ec, GetModuleHandleA 0x45b670, GetProcAddress 0x45b72c. Orig wndproc 0x407345; screen-dim globals 0x43e67c/0x43e680; class-style imm @0x409898 (kept 0x23 = CS_HREDRAW|VREDRAW).

## Embedded license / EULA text (RIPTEL.EXE) — for replacing the License modal

The text shown by the License modal (`TGMENU_LICENSE`) is **one NUL-terminated C string** in
`.data`, not a resource and not length-prefixed. It is a combined block:
`"RIPtel Visual Telnet v3.1, a RIPscrip-enabled Telnet Browser\r\nCopyright (c) 1997…"` +
contact info + `DISCLAIMER` + the full EULA (sections 1–18 + Exhibit A (a)–(l)).

| Item | Value |
|---|---|
| String start | file **0x3d7b4** → VMA **0x43ffb4** |
| String end (NUL) | file **0x45451** |
| Length | **31,901 bytes** (incl. header; the `DISCLAIMER…` EULA proper starts at file 0x3d99c / VMA 0x44019c) |
| Referenced by | a **single pointer** in `.data` at file **0x4545c** (VMA **0x447c5c**), value `0x43ffb4` |
| Encoding | pure 7-bit ASCII (⇒ identical as ASCII / UTF-8 / CP1252), **CRLF** line endings |
| Reads until | the NUL (C string); nothing hardcodes the length |

**Capture:** `_original/LICENSE.TXT` (the original TeleGrafix EULA © 1997 TeleGrafix
Communications Inc.), kept as the record of the stock license. It is the EULA proper
(`DISCLAIMER` … Exhibit A), i.e. from file 0x3d99c — it does **not** include the leading
title/copyright/contact header (0x3d7b4–0x3d99c) that shares the same C string. The repo copy
is stored **LF-terminated**, with **one line per paragraph** (same paragraph structure as the
binary, just LF instead of CRLF). Only the line endings differ from the embedded string.

### Replacing it
- **Shorter — in place (simplest).** Overwrite from file 0x3d7b4 with the new text + a `\0`; the
  modal stops at the NUL. **Zero the slack** from the new NUL up to 0x45451 so the old EULA
  doesn't linger. No pointer edit, no offset shifts, file size unchanged.
- **Longer / any length — relocate + repoint.** Put the new string in the appended `.patch`
  section (VMA 0x495000) and change the single pointer at file 0x4545c (VMA 0x447c5c) to the new
  VMA. Same repoint pattern as the About-name string (§ Cracks & cosmetics).
- **Do NOT grow in place:** only ~11 bytes of slack sit between the NUL (0x45451) and the pointer
  table at 0x4545c — writing past 0x45451 corrupts `.data`.

### ⚠ Line-ending requirement for any future replacement
`_original/LICENSE.TXT` is **LF**; the modal is a Windows control and expects **CRLF**. Any
replacement (this file, or an LF-authored notice) must be **converted LF→CRLF, then
NUL-terminated**, kept **7-bit ASCII** (equivalently CP1252) — **no BOM**. In the patcher, do it
in Python (not sed, which mishandles this):

```python
blob = text.replace('\r\n','\n').replace('\n','\r\n').encode('ascii') + b'\x00'
```

The current `LICENSE.TXT` keeps one line per paragraph, so no unwrapping is needed — only the
LF→CRLF conversion above. (If you ever hard-wrap it for readability, you must also unwrap the
soft breaks first — join adjacent non-blank lines, keeping blank lines as paragraph separators —
before the CRLF conversion.) Injection target: overwrite at file 0x3d99c (EULA proper) or
0x3d7b4 (incl. header), or relocate + repoint per above.

### Patch artifacts (dialog replacement)
- `_transform/patch/license.old.bin` — the **original** embedded EULA, byte-exact (file
  0x3d99c → NUL, 31,413 B, CRLF, no NUL). Reference / verification blob.
- `_transform/patch/license.new.bin` — the **replacement** dialog text (from
  `_transform/both/license.txt` = the combined ISC + rights notice), already dialog-ready:
  CRLF, one line per paragraph, 7-bit ASCII, **NUL-terminated**, ~1.3 KB. Fits the original
  slot with room to spare → in-place replacement works; relocate+repoint also fine.
- The `.new.bin` contains **no title/copyright/contact header**. To show only the new notice,
  inject at the full-string start **0x3d7b4** (where the pointer aims) or relocate+repoint; if
  injected at 0x3d99c the original title/copyright/contact lines remain above it.
- `.bin` is LFS-tracked, byte-exact (`.gitattributes`), so no line-ending drift.

## Patch reference — Ripscrip.dll  (`_transform/scripts/patch_ripscrip.py`; STAGE_W,STAGE_H=1280,960)

Injected `.patch` section @ VMA **0x100a1000** (RVA 0xa1000, chars 0xE0000020 RWX — globals written). Stub order: `gcr_hook`, `present_hook`, `inval_hook`, `invp_hook`, `xor_on_canvas`(0x100a11f4), `caret_hook`(0x100a122c), `caret_reset`(0x100a1348), `killfocus_hook`, `my_loadcursor`.

Section globals (offset from section base 0x100a1000):
- +0x800 interDC, +0x804 interBmp, +0x808 **g_hwnd**, +0x80c caretW, +0x810 caretH,
  +0x814 **G_RESIZING** (=0x100a1814; the EXE writes this directly — DLL loads at its
  preferred base 0x10000000, HARD contract with patch_riptel.py, asserted in the script),
  +0x818 G_LOADIMAGE, +0x81c G_CUR_IDC, +0x820 G_CUR_SIZE, +0x824 G_CUR_HANDLE.
  Strings: +0x830 "user32.dll", +0x840 "LoadImageA". blob padded to +0x860.

Stubs & redirects:
- `gcr_hook` — after GetClientRect at the display-resize site, force display RECT to 0,0,1280,960; capture g_hwnd=[esp+4] early. Redirect GetClientRect@0x10033ad8.
- `present_hook` — compute 4:3 dest in client; **always PatBlt(BLACKNESS) the whole client first** (fixes 1px letterbox white bar); SetStretchBltMode HALFTONE; StretchBlt canvas→dest; if dest>1280 use nearest-3× intermediate 3840×2880 (interDC/interBmp). **Skips entirely (`ret 36`) while G_RESIZING set** (deferred resize). Redirect present BitBlt@0x1000456f.
- `inval_hook` — InvalidateRect→NULL rect. Redirect @0x1000544d & 0x10005481.
- `invp_hook` — incremental blit → InvalidateRect(g_hwnd,NULL). Redirect the 5 incremental canvas→window BitBlts @0x100094bf,0x100095b4,0x10013caf,0x100334ca,0x100336e0.
  ⚠ **Re-audit these 5**: confirm each dest is the window DC [inst+0x6a] and NOT an offscreen port↔canvas copy (the status-line restore uses port copies — a mis-redirect there is the prime suspect for the full-screen hint accumulation; see TODO).
- `xor_on_canvas` — inverts on the canvas DC ([[inst+0x22]]+0x6c) then calls the engine's mirror helper 0x10013c69 (→invalidate→scaled present). Redirect reverse-video/cursor cell block @0x1002c40a (fn 0x1002c3f7; edi=inst,esi=rect).
- `caret_hook` — at the sole SetCaretPos site, scale caret position stage→window (4:3 dest) AND rescale caret SIZE (destroy+recreate a solid caret when the scaled cell size changes; native cell = font-table entry `base=[inst+0x12]+2*movsx[[inst+0x46]+0x35]`, charW `[base+0x4c]`, charH `[base+0x56]`). Redirect SetCaretPos@0x10018cd8 (`ff15c8660910`).
- `caret_reset` — transparent CreateCaret thunk: zero G_CARETW then jmp real CreateCaret, so a WM_SETFOCUS recreate while resized re-scales next SetCaretPos. Redirect the 4 CreateCaret sites 0x100043ca/0x10007ac7/0x10007fe4/0x10008384 (`ff154c660910`).
- `killfocus_hook` — on WM_KILLFOCUS clear the stuck rollover hint: point hover hit-test 0x10004035 at off-field coords (clears every field's highlight+hint) then destroy the caret. Redirect the WM_KILLFOCUS dispatch je @0x10004457 (RIP_ProcessEvent case).
- `my_loadcursor` — LoadCursorA wrapper: for SYSTEM cursors (hInst==0) size to track the canvas scale (size = 32·dw/1280 = dw/40 from the 4:3 dest, clamp [8,256]) via LoadImageA (resolved through GetProcAddress@0x100965ac / GetModuleHandleA@0x1009659c / LoadLibraryA@0x100965f8), cached by (idc,size); app cursors pass through. Redirect the 6 standard LoadCursorA sites 0x10006523,0x10034549,0x10034558,0x100345d3,0x1003460f,0x1003467a (`ff1580660910`). Client-arrow set fn: 0x10034635 (via WM_SETCURSOR case 0x100045bd).

Engine facts:
- Instance struct: hwnd=[inst+0x66]; window DC=[inst+0x6a]; canvas DC=[[inst+0x22]]+0x6c; field container=[inst+0x1e] (fields at [container], count [container+0x16], mouse XY [container+0x44]/[+0x48], hovered idx [container+0x4e]).
- RIP_ProcessEvent 0x100043f5 (esi=arg0 context, magic word 0x9df3; edi=[esi+0x1e]=field container set @0x1000442b). Cases: WM_PAINT 0xf→0x10004537 (present blit 0x1000456f), WM_SETFOCUS 0x07→0x10004512 (caret create 0x1000438c), WM_KILLFOCUS 0x08→0x10004529 (caret destroy 0x10004340), WM_MOUSEMOVE 0x200→0x10005283 (hover hit-test 0x10004035), WM_LBUTTONDOWN 0x201→0x100052e7, WM_LBUTTONUP 0x202→0x1000537d.
- Hover status line (rollover hint) = mouse-field entry/exit queries doing a `RIP_PORT_COPY` (`2C`) backup/restore of the status region. Hint draw path 0x10013ed0 (strcpy 0x10065431→0x10068910; draw 0x1004ab3e). Hover hit-test 0x10004035 (first loop clears/erases non-hovered fields via 0x10013ed0 + 0x10013ed0's draw; erase label 0x10013ed0→0x1004ab3e).
- Hot-icon button press mask = pre-rendered `.BMH` highlight-state bitmaps auto-shown while depressed (paired by filename convention, never named in script).
- Caret IATs: CreateCaret 0x1009664c, DestroyCaret 0x10096650, GetCaretBlinkTime 0x10096654, ShowCaret 0x100966c4, SetCaretPos 0x100966c8, HideCaret 0x100966cc.
- GDI IATs: GetClientRect 0x10096644, BitBlt 0x100963e4, StretchBlt 0x10096488, SetStretchBltMode 0x10096458, PatBlt 0x100963ec, CreateCompatibleDC 0x100964a0, CreateCompatibleBitmap 0x10096460, SelectObject 0x100963c0, InvalidateRect 0x1009665c, GetDC 0x10096678, ReleaseDC 0x10096674, InvertRect 0x100966dc, Rectangle 0x10096468, LoadCursorA 0x10096680, SetCursor 0x10096670.
- RIP exports of interest: RIP_ProcessEvent 0x100043f5, RIP_Redisplay 0x100055f9 (re-BLITS the canvas — does NOT re-render), ripGetDisplayRect 0x1003280a, RIP_GetScreenDC 0x100070e0.

## Ctl3d32.dll

Not patched by a script — the fix is **baked into `../_original/files/Ctl3d32.dll`** (md5 656243be…):
1-byte at file offset **0x1674** (`74 3c`→`EB 3c`) defeats the "must be in the Windows system
directory" self-location check so it loads app-local. Verified in a win7 prefix with no
ctl3d32 in system32/syswow64.
