#!/usr/bin/env python3
"""
Ripscrip.dll patcher — supersampled scaling.

Makes the RIP engine render its whole display into a fixed 3840x2880 (4:3, 6x the
640x480 virtual space) offscreen canvas, then StretchBlt-downscales that to the
actual window on present. Rendering is therefore always downscale = crisp.

Patches:
  A. display-resize (0x10033ad8): after GetClientRect, force the engine's display
     RECT to 0,0,3840,2880 so the canvas + all engine coords are 3840x2880.
  B. present (0x1000456f): BitBlt -> StretchBlt(dest=paint rect, src=0,0,3840,2880)
     with SetStretchBltMode(HALFTONE).

Requires keystone-engine.  Usage: patch_ripscrip.py <in> <out>
"""
import sys, os, shutil, struct

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import buildversion

STAGE_W, STAGE_H = 1280, 960

# RIPscrip version reply, .data @0x100803b0: "RIPSCRIP" + MMmmrr.
#
# This is the RIPscrip **language level**, NOT the application version -- do not wire it to
# version.json. Stock 03.00.01 declares "RIPscrip 3.0, revision 1"; we ship 03.00.02, still
# RIPscrip 3.0 but one revision up, purely so a host can tell this patched client from a stock
# one. The language level itself is unchanged, so anything a stock RIPtel understands, this
# understands. Bump the last two digits again if a future patch needs to be distinguishable.
STOCK_RIPVER = b'RIPSCRIP030001'
RIPVER       = b'RIPSCRIP030002'

def build(src, dst):
    print("[patch_ripscrip] build %s, RIPscrip reply %s (language level, not the app version)"
          % (buildversion.load()['version'], RIPVER.decode()))
    shutil.copyfile(src, dst)
    d = bytearray(open(dst, 'rb').read())
    pe = struct.unpack('<I', d[0x3c:0x40])[0]
    IMAGEBASE = struct.unpack('<I', d[pe+24+28:pe+24+32])[0]
    T = lambda va: file_off(d, va)   # VA -> file offset
    align4 = lambda v: (v + 3) & ~3

    def patch(off, old, new, label):
        assert bytes(d[off:off+len(old)]) == bytes(old), \
            "%s: want %s @0x%x got %s" % (label, bytes(old).hex(), off, bytes(d[off:off+len(old)]).hex())
        d[off:off+len(new)] = new
        print("  [ok] %-30s @0x%06x %s->%s" % (label, off, bytes(old).hex(), bytes(new).hex()))

    from keystone import Ks, KS_ARCH_X86, KS_MODE_32
    ks = Ks(KS_ARCH_X86, KS_MODE_32)

    # placement of the injected .patch section
    def align(v, a): return (v + a - 1) & ~(a - 1)
    nsec = struct.unpack('<H', d[pe+6:pe+8])[0]
    optsz = struct.unpack('<H', d[pe+20:pe+22])[0]
    sectab = pe + 24 + optsz
    SECT_ALIGN = struct.unpack('<I', d[pe+24+32:pe+24+36])[0]
    FILE_ALIGN = struct.unpack('<I', d[pe+24+36:pe+24+40])[0]
    lva = lv = 0
    for i in range(nsec):
        o = sectab + 40*i
        va = struct.unpack('<I', d[o+12:o+16])[0]; vs = struct.unpack('<I', d[o+8:o+12])[0]
        if va > lva: lva, lv = va, vs
    SECT_RVA = align(lva + lv, SECT_ALIGN)
    SECT_VA = IMAGEBASE + SECT_RVA

    # globals (interDC, interBmp, hwnd) live at a fixed offset in the section, past the code
    G_INTERDC = SECT_VA + 0x800
    G_INTERBMP = SECT_VA + 0x804
    G_HWND = SECT_VA + 0x808
    # paint_now (stub P) runs before the later global block, so its symbols are defined here too;
    # the values are repeated below with their full commentary.
    G_DIRTY = SECT_VA + 0x82c
    G_TICK = SECT_VA + 0x860
    G_UPDWIN = SECT_VA + 0x864
    G_LASTPAINT = SECT_VA + 0x868
    K32_STR = SECT_VA + 0x870
    GTC_STR = SECT_VA + 0x880
    UPD_STR = SECT_VA + 0x890
    FRAME_MS = 12
    TW, TH = STAGE_W*3, STAGE_H*3   # nearest-triple intermediate size for upscale supersampling

    # ---- stub A: GetClientRect hook -> force display RECT to 0,0,STAGE_W,STAGE_H,
    #      and capture the hwnd early (before any content render) for the invalidate stubs ----
    gcr_hook = """
        mov  eax, [esp+4]
        mov  [0x%x], eax
        push dword ptr [esp+8]
        push dword ptr [esp+8]
        call dword ptr [0x10096644]
        mov  eax, [esp+8]
        mov  dword ptr [eax], 0
        mov  dword ptr [eax+4], 0
        mov  dword ptr [eax+8], %d
        mov  dword ptr [eax+12], %d
        ret  8
    """ % (G_HWND, STAGE_W, STAGE_H)
    a = bytes(ks.asm(gcr_hook, SECT_VA)[0])
    PAINT_VA = align(SECT_VA + len(a), 4)
    pad_p = b'\x90' * (PAINT_VA - (SECT_VA + len(a)))

    # ---- stub P: paint_now -- throttled SYNCHRONOUS present ----------------------------------
    #   Called from inval_hook/invp_hook, i.e. wherever the engine used to blit the canvas to the
    #   window itself. If at least FRAME_MS has passed since the last present: InvalidateRect +
    #   **UpdateWindow**, which paints immediately. Otherwise just raise G_DIRTY and return, and
    #   RIPTEL.EXE's WM_TIMER flushes it later.
    #
    #   UpdateWindow (not just InvalidateRect) is the whole point. Stock RIPtel painted
    #   SYNCHRONOUSLY -- the engine blitted canvas->window inside each draw step -- and the
    #   corpus paces animation with `$D(1)$` (1/60 s), which per spec "stops everything": it
    #   BLOCKS THE MESSAGE LOOP. Deferring paints to a WM_TIMER therefore cannot work during a
    #   paced animation: no message pump runs, so no timer fires, and the whole wipe renders as a
    #   frozen screen followed by one jump (measured: 2 distinct frames across 5.34 s).
    #   Painting synchronously restores stock behaviour while keeping the throttle that stops one
    #   present per draw op (which is what made a 332-step wipe cost ~13 s at full screen).
    #   GetTickCount/UpdateWindow are not in the DLL's imports, so both are resolved once through
    #   GetModuleHandleA@0x1009659c / GetProcAddress@0x100965ac. Any failure degrades to
    #   flag-only, i.e. the previous behaviour, never to a crash.
    paint_now = """
        push ebp
        mov  ebp, esp
        push esi
        mov  eax, [0x%x]
        test eax, eax
        jnz  pn_havetick
        push %d
        call dword ptr [0x1009659c]
        test eax, eax
        jz   pn_dirty
        push %d
        push eax
        call dword ptr [0x100965ac]
        test eax, eax
        jz   pn_dirty
        mov  [0x%x], eax
    pn_havetick:
        mov  eax, [0x%x]
        test eax, eax
        jnz  pn_haveupd
        push %d
        call dword ptr [0x1009659c]
        test eax, eax
        jz   pn_dirty
        push %d
        push eax
        call dword ptr [0x100965ac]
        test eax, eax
        jz   pn_dirty
        mov  [0x%x], eax
    pn_haveupd:
        call dword ptr [0x%x]
        sub  eax, [0x%x]
        cmp  eax, %d
        jb   pn_dirty
        mov  dword ptr [0x%x], 0
        push 0
        push 0
        push dword ptr [0x%x]
        call dword ptr [0x1009665c]
        push dword ptr [0x%x]
        call dword ptr [0x%x]
        call dword ptr [0x%x]
        mov  [0x%x], eax
        jmp  pn_ret
    pn_dirty:
        mov  dword ptr [0x%x], 1
    pn_ret:
        pop  esi
        mov  esp, ebp
        pop  ebp
        ret
    """ % (G_TICK, K32_STR, GTC_STR, G_TICK,
           G_UPDWIN, SECT_VA + 0x830, UPD_STR, G_UPDWIN,   # +0x830 == U32_STR
           G_TICK, G_LASTPAINT, FRAME_MS, G_DIRTY,
           G_HWND, G_HWND, G_UPDWIN, G_TICK, G_LASTPAINT, G_DIRTY)
    p = bytes(ks.asm(paint_now, PAINT_VA)[0])
    HOOK_B = align(PAINT_VA + len(p), 4)
    pad = b'\x90' * (HOOK_B - (PAINT_VA + len(p)))

    # globals (interDC, interBmp, hwnd) live at a fixed offset in the section, past the code
    G_INTERDC = SECT_VA + 0x800
    G_INTERBMP = SECT_VA + 0x804
    G_HWND = SECT_VA + 0x808
    # G_CARETW @+0x80c, G_CARETH @+0x810 (defined near caret_hook)
    # G_RESIZING @+0x814: set to 1 by RIPTEL.EXE's wndproc between WM_ENTERSIZEMOVE and
    #   WM_EXITSIZEMOVE so we SKIP the (expensive) scaled present during an interactive resize
    #   drag, then repaint once cleanly on release. The EXE writes this absolute address directly
    #   (the DLL loads at its preferred base 0x10000000), so this offset is a HARD contract with
    #   patch_riptel.py — keep SECT_VA == 0x100a1000 (asserted below).
    G_RESIZING = SECT_VA + 0x814
    assert G_RESIZING == 0x100a1814, "G_RESIZING moved; update RIPTEL.EXE wndproc_hook to match"
    # G_DIRTY @+0x82c: raised by inval_hook/invp_hook, consumed by RIPTEL.EXE's 33 ms WM_TIMER.
    # Also an absolute-address contract with patch_riptel.py.
    G_DIRTY = SECT_VA + 0x82c
    assert G_DIRTY == 0x100a182c, "G_DIRTY moved; update RIPTEL.EXE wndproc_hook to match"
    # Frame pacing (paint_now): resolved-once function pointers + the last-paint timestamp.
    G_TICK = SECT_VA + 0x860        # GetTickCount
    G_UPDWIN = SECT_VA + 0x864      # UpdateWindow
    G_LASTPAINT = SECT_VA + 0x868
    K32_STR = SECT_VA + 0x870       # "kernel32.dll\0"
    GTC_STR = SECT_VA + 0x880       # "GetTickCount\0"
    UPD_STR = SECT_VA + 0x890       # "UpdateWindow\0"
    G_EXEDIR = SECT_VA + 0x8a0      # <dir of RIPTEL.EXE>, filled lazily by ensure_exedir (288 B)
    # Synchronous presents are the EXPENSIVE path (a full canvas->window StretchBlt each time),
    # so the DLL throttles them to ~30 fps. RIPTEL.EXE's WM_TIMER stays at 16 ms and flushes
    # G_DIRTY whenever the message pump IS running, so interactive repaints still land at ~60 fps;
    # this ceiling only bounds the in-engine synchronous path used while $D() blocks the pump.
    #   G_LASTPAINT is stamped AFTER UpdateWindow returns, not before. Stamping it before means
    #   that whenever a present takes longer than the interval the next call instantly qualifies
    #   again -- the throttle fails open exactly when painting is slow, and the engine repaints
    #   per draw op (observed as text appearing "a character at a time"). Measuring from the END
    #   of the previous paint bounds the paint DUTY CYCLE instead of its start-to-start rate.
    FRAME_MS = 12                   # min gap BETWEEN synchronous presents (~80 fps ceiling)
    TW, TH = STAGE_W*3, STAGE_H*3   # nearest-triple intermediate size for upscale supersampling

    # SUPERSAMPLE=False (the default) presents the 1280x960 canvas straight to the window with one
    # HALFTONE StretchBlt, skipping the nearest-2x/3x intermediate entirely. The intermediate is up
    # to 3840x2880 = 11 Mpx of extra pixel traffic on EVERY repaint, and it buys very little: at a
    # typical full-screen 4:3 dest the upscale is only ~1.45x (1280 -> ~1857), which is the ratio
    # supersampling helps least at.
    #
    # Measured (3440x1393 full screen, dest 1857x1393, 5x ICONS/MENU.FN render, median of the time
    # from last scene byte to first stable frame):
    #     supersampled  4.296 s        direct  3.468 s        -0.828 s, 19.3% faster
    # Note that only the 2x intermediate was active there (3x engages above 2560 dest width), and
    # that this is whole-render time — parse + draw + present — so the present-only saving is a
    # much larger fraction than 19%. On a 4K/5K display the 3x path would engage and the gap widens.
    #
    # Flip to True to restore supersampling if upscale quality is ever reported as a problem on a
    # very large display; the intermediate-DC setup code stays in the stub either way (it simply
    # becomes unreachable when False). Below 1280 dest width the two are identical — the `direct`
    # branch already handled downscale/1:1.
    SUPERSAMPLE = False
    upscale_branch = ("        cmp  dword ptr [ebp-28], %d\n        jle  direct\n" % STAGE_W
                      if SUPERSAMPLE else "        jmp  direct\n")

    # ---- stub B: present -> 4:3-letterboxed StretchBlt, nearest-3x supersample on upscale ----
    # esi = RIP instance at the call site; hwnd=[esi+0x66]; hdcDest=arg1(+8), hdcSrc=arg6(+0x1c)
    #   Skip entirely while a resize drag is in progress (G_RESIZING) — the window is repainted
    #   once when the drag ends.
    #   Canvas edge fix-up (the two 1px BitBlts after the PatBlt): a RIP scene's background fill
    #   covers device rows/cols 1..N-1, never 0 — on a fresh canvas (an uninitialized DDB, i.e.
    #   white) that leaves a 1px WHITE line down the left edge and across the top of the stage.
    #   Stock it sat at the very screen edge at 640x480; here it lands inside the letterbox and
    #   reads as a glitch. (ANSI/terminal clears do cover row/col 0, which is why it only shows on
    #   RIP scenes.) Cheapest exact fix: replicate col 1 -> col 0 and row 1 -> row 0 on the canvas
    #   before presenting — no coordinate transform changes, so the mouse-remap and caret hooks
    #   keep their exact 1280x960 -> dest mapping.
    present_hook = """
        cmp  dword ptr [0x%x], 0
        jz   pres_go
        ret  36
    pres_go:
        push ebp
        mov  ebp, esp
        sub  esp, 48
        push ebx
        push edi
        mov  eax, [esi+0x66]
        mov  [0x%x], eax
        lea  eax, [ebp-16]
        push eax
        push dword ptr [esi+0x66]
        call dword ptr [0x10096644]
        mov  ecx, [ebp-8]
        mov  edx, [ebp-4]
        mov  eax, ecx
        lea  eax, [eax+eax*2]
        mov  ebx, edx
        shl  ebx, 2
        cmp  eax, ebx
        jl   letterbox
        mov  [ebp-32], edx
        mov  eax, edx
        shl  eax, 2
        cdq
        mov  ebx, 3
        idiv ebx
        mov  [ebp-28], eax
        mov  ebx, ecx
        sub  ebx, eax
        sar  ebx, 1
        mov  [ebp-20], ebx
        mov  dword ptr [ebp-24], 0
        jmp  havedest
    letterbox:
        mov  [ebp-28], ecx
        mov  eax, ecx
        lea  eax, [eax+eax*2]
        sar  eax, 2
        mov  [ebp-32], eax
        mov  ebx, edx
        sub  ebx, eax
        sar  ebx, 1
        mov  [ebp-24], ebx
        mov  dword ptr [ebp-20], 0
    havedest:
        mov  eax, [ebp-20]
        add  eax, [ebp-28]
        mov  [ebp-36], eax
        mov  eax, [ebp-24]
        add  eax, [ebp-32]
        mov  [ebp-40], eax
        push 0x42
        push dword ptr [ebp-4]
        push dword ptr [ebp-20]
        push 0
        push 0
        push dword ptr [ebp+8]
        call dword ptr [0x100963ec]
        mov  eax, [ebp-8]
        sub  eax, [ebp-36]
        push 0x42
        push dword ptr [ebp-4]
        push eax
        push 0
        push dword ptr [ebp-36]
        push dword ptr [ebp+8]
        call dword ptr [0x100963ec]
        push 0x42
        push dword ptr [ebp-24]
        push dword ptr [ebp-28]
        push 0
        push dword ptr [ebp-20]
        push dword ptr [ebp+8]
        call dword ptr [0x100963ec]
        mov  eax, [ebp-4]
        sub  eax, [ebp-40]
        push 0x42
        push eax
        push dword ptr [ebp-28]
        push dword ptr [ebp-40]
        push dword ptr [ebp-20]
        push dword ptr [ebp+8]
        call dword ptr [0x100963ec]
        push 0x00cc0020
        push 0
        push 1
        push dword ptr [ebp+0x1c]
        push %d
        push 1
        push 0
        push 0
        push dword ptr [ebp+0x1c]
        call dword ptr [0x100963e4]
        push 0x00cc0020
        push 1
        push 0
        push dword ptr [ebp+0x1c]
        push 1
        push %d
        push 0
        push 0
        push dword ptr [ebp+0x1c]
        call dword ptr [0x100963e4]
    nofill:
        push 4
        push dword ptr [ebp+8]
        call dword ptr [0x10096458]
%s        mov  eax, [0x%x]
        test eax, eax
        jnz  haveinter
        push dword ptr [ebp+8]
        call dword ptr [0x100964a0]
        mov  [0x%x], eax
        push %d
        push %d
        push dword ptr [ebp+8]
        call dword ptr [0x10096460]
        mov  [0x%x], eax
        push eax
        push dword ptr [0x%x]
        call dword ptr [0x100963c0]
        push 3
        push dword ptr [0x%x]
        call dword ptr [0x10096458]
    haveinter:
        mov  dword ptr [ebp-44], %d
        mov  dword ptr [ebp-48], %d
        cmp  dword ptr [ebp-28], %d
        jle  havemult
        mov  dword ptr [ebp-44], %d
        mov  dword ptr [ebp-48], %d
    havemult:
        push 0x00cc0020
        push %d
        push %d
        push 0
        push 0
        push dword ptr [ebp+0x1c]
        push dword ptr [ebp-48]
        push dword ptr [ebp-44]
        push 0
        push 0
        push dword ptr [0x%x]
        call dword ptr [0x10096488]
        push 0x00cc0020
        push dword ptr [ebp-48]
        push dword ptr [ebp-44]
        push 0
        push 0
        push dword ptr [0x%x]
        push dword ptr [ebp-32]
        push dword ptr [ebp-28]
        push dword ptr [ebp-24]
        push dword ptr [ebp-20]
        push dword ptr [ebp+8]
        call dword ptr [0x10096488]
        jmp  presentdone
    direct:
        push 0x00cc0020
        push %d
        push %d
        push 0
        push 0
        push dword ptr [ebp+0x1c]
        push dword ptr [ebp-32]
        push dword ptr [ebp-28]
        push dword ptr [ebp-24]
        push dword ptr [ebp-20]
        push dword ptr [ebp+8]
        call dword ptr [0x10096488]
    presentdone:
        pop  edi
        pop  ebx
        mov  esp, ebp
        pop  ebp
        ret  36
    """ % (G_RESIZING, G_HWND, STAGE_H, STAGE_W, upscale_branch,
           G_INTERDC, G_INTERDC, TH, TW, G_INTERBMP, G_INTERDC, G_INTERDC,
           STAGE_W*2, STAGE_H*2, STAGE_W*2, TW, TH,
           STAGE_H, STAGE_W, G_INTERDC,
           G_INTERDC,
           STAGE_H, STAGE_W)
    b = bytes(ks.asm(present_hook, HOOK_B)[0])
    INVAL_VA = align(HOOK_B + len(b), 4)
    pad2 = b'\x90' * (INVAL_VA - (HOOK_B + len(b)))

    # ---- stub C: InvalidateRect -> force whole-window (NULL rect) so partial engine
    #      invalidations (in 1280x960 coords) don't land mis-scaled in the window ----
    # Frame throttling: these hooks no longer invalidate directly, they just raise G_DIRTY.
    # RIPTEL.EXE owns a 33 ms WM_TIMER that turns a raised flag into ONE InvalidateRect, so the
    # window repaints at ~30 fps instead of once per engine draw op.
    #   Why this matters: Windows would normally coalesce many InvalidateRect calls into a single
    #   WM_PAINT, but Ripscrip.dll pumps the queue itself between draw steps (PeekMessageA x2 /
    #   DispatchMessageA x1), so that coalescing never gets a chance and every step forces a full
    #   scaled present. A 332-step wipe therefore costs 332 full-screen StretchBlts.
    #   The flag is polled, so the last frame is never lost -- it just lands on the next tick.
    #   G_DIRTY's absolute address is a HARD contract with patch_riptel.py, like G_RESIZING.
    inval_hook = """
        call 0x%x
        ret  12
    """ % PAINT_VA
    c = bytes(ks.asm(inval_hook, INVAL_VA)[0])
    INVP_VA = align(INVAL_VA + len(c), 4)
    pad3 = b'\x90' * (INVP_VA - (INVAL_VA + len(c)))

    # ---- stub D: incremental canvas->window blit -> invalidate whole window instead,
    #      so live/incremental content is presented (scaled) by the WM_PAINT StretchBlt hook ----
    invp_hook = """
        call 0x%x
        ret  36
    """ % PAINT_VA
    e = bytes(ks.asm(invp_hook, INVP_VA)[0])
    XOC_VA = align(INVP_VA + len(e), 4)
    pad4 = b'\x90' * (XOC_VA - (INVP_VA + len(e)))

    # ---- stub F: XOR overlay (cursor / selection) -> invert on the CANVAS DC, then run the
    #      engine's own canvas->window mirror helper (0x10013c69), whose blit we redirected to
    #      InvalidateRect. Net effect: the overlay is drawn into the 1280x960 canvas and reaches
    #      the window through the scaled StretchBlt present, so it stays put/visible at any size.
    #      Called as: push <rect>; push <instance>; call xor_on_canvas   (=> [esp+4]=inst, [esp+8]=rect)
    #      canvas DC = [[inst+0x22]]+0x6c ; InvertRect IAT 0x100966dc ; mirror helper 0x10013c69.
    xor_on_canvas = """
        mov  edx, [esp+4]
        mov  ecx, [esp+8]
        mov  eax, [edx+0x22]
        mov  eax, [eax]
        mov  eax, [eax+0x6c]
        push ecx
        push eax
        call dword ptr [0x100966dc]
        mov  edx, [esp+4]
        mov  ecx, [esp+8]
        mov  eax, [edx+0x22]
        mov  eax, [eax]
        mov  eax, [eax+0x6c]
        push ecx
        push eax
        push edx
        call 0x10013c69
        add  esp, 12
        ret  8
    """
    f = bytes(ks.asm(xor_on_canvas, XOC_VA)[0])
    CARET_VA = align(XOC_VA + len(f), 4)
    pad5 = b'\x90' * (CARET_VA - (XOC_VA + len(f)))

    # ---- stub G: SetCaretPos scaler + size scaler. The engine positions the caret in 1280x960
    #      stage coords and (via CreateCaret) sizes it to one native cell in stage px, but the OS
    #      draws the caret in window client coords at fixed pixel size — so after a resize it lands
    #      off the client AND is the wrong size. This hook (called in place of SetCaretPos, with
    #      edi=RIP instance still live from fn 0x10018c90) remaps X,Y through the present's 4:3 dest
    #      transform, and — only when the scaled cell size changes (i.e. after a resize) — destroys
    #      the caret and recreates it as a SOLID block at the scaled size (no bitmap => Windows honors
    #      w/h). Skipping when unchanged means no per-keystroke flicker and the native reverse-video
    #      bitmap caret is kept at 1:1.  native cell = [[edi+0x46]+0x4c] x [[edi+0x46]+0x56].
    #      IATs: GetClientRect 0x10096644, DestroyCaret 0x10096650, CreateCaret 0x1009664c,
    #      SetCaretPos 0x100966c8.  dest: dx=[ebp-20] dy=[ebp-24] dw=[ebp-28] dh=[ebp-32];
    #      scaledW=[ebp-36] scaledH=[ebp-40].  args (stdcall): [ebp+8]=X_stage, [ebp+12]=Y_stage.
    G_CARETW = SECT_VA + 0x80c
    G_CARETH = SECT_VA + 0x810
    caret_hook = """
        push ebp
        mov  ebp, esp
        sub  esp, 48
        push ebx
        push esi
        lea  eax, [ebp-16]
        push eax
        push dword ptr [0x%x]
        call dword ptr [0x10096644]
        mov  ecx, [ebp-8]
        mov  edx, [ebp-4]
        mov  eax, ecx
        lea  eax, [eax+eax*2]
        mov  ebx, edx
        shl  ebx, 2
        cmp  eax, ebx
        jl   caret_fitw
        mov  [ebp-32], edx
        mov  eax, edx
        shl  eax, 2
        cdq
        mov  ebx, 3
        idiv ebx
        mov  [ebp-28], eax
        mov  ebx, ecx
        sub  ebx, eax
        sar  ebx, 1
        mov  [ebp-20], ebx
        mov  dword ptr [ebp-24], 0
        jmp  caret_have
    caret_fitw:
        mov  [ebp-28], ecx
        mov  eax, ecx
        lea  eax, [eax+eax*2]
        sar  eax, 2
        mov  [ebp-32], eax
        mov  ebx, edx
        sub  ebx, eax
        sar  ebx, 1
        mov  [ebp-24], ebx
        mov  dword ptr [ebp-20], 0
    caret_have:
        mov  ecx, [edi+0x12]
        mov  eax, [edi+0x46]
        movsx edx, word ptr [eax+0x35]
        lea  eax, [ecx+edx*2]
        movzx ebx, word ptr [eax+0x4c]
        movzx esi, word ptr [eax+0x56]
        mov  eax, ebx
        imul eax, [ebp-28]
        cdq
        mov  ecx, %d
        idiv ecx
        test eax, eax
        jnz  caret_cwok
        mov  eax, 1
    caret_cwok:
        mov  [ebp-36], eax
        mov  eax, esi
        imul eax, [ebp-32]
        cdq
        mov  ecx, %d
        idiv ecx
        test eax, eax
        jnz  caret_chok
        mov  eax, 1
    caret_chok:
        mov  [ebp-40], eax
        mov  eax, [ebp-36]
        mov  ecx, [ebp-40]
        cmp  eax, [0x%x]
        jne  caret_recreate
        cmp  ecx, [0x%x]
        je   caret_pos
    caret_recreate:
        mov  [0x%x], eax
        mov  [0x%x], ecx
        call dword ptr [0x10096650]
        push dword ptr [ebp-40]
        push dword ptr [ebp-36]
        push 0
        push dword ptr [edi+0x66]
        call dword ptr [0x1009664c]
    caret_pos:
        mov  eax, [ebp+8]
        imul eax, [ebp-28]
        cdq
        mov  ecx, %d
        idiv ecx
        add  eax, [ebp-20]
        mov  ebx, eax
        mov  eax, [ebp+12]
        imul eax, [ebp-32]
        cdq
        mov  ecx, %d
        idiv ecx
        add  eax, [ebp-24]
        push eax
        push ebx
        call dword ptr [0x100966c8]
        pop  esi
        pop  ebx
        mov  esp, ebp
        pop  ebp
        ret  8
    """ % (G_HWND, STAGE_W, STAGE_H, G_CARETW, G_CARETH, G_CARETW, G_CARETH, STAGE_W, STAGE_H)
    g = bytes(ks.asm(caret_hook, CARET_VA)[0])
    RESET_VA = align(CARET_VA + len(g), 4)
    pad6 = b'\x90' * (RESET_VA - (CARET_VA + len(g)))

    # ---- stub H: transparent CreateCaret thunk — zero the tracked caret size so the next
    #      SetCaretPos re-scales. Handles the engine recreating its own (native-size bitmap) caret
    #      on WM_SETFOCUS while the window is currently resized.  tail-jumps the real CreateCaret.
    caret_reset = """
        mov  dword ptr [0x%x], 0
        jmp  dword ptr [0x1009664c]
    """ % G_CARETW
    h = bytes(ks.asm(caret_reset, RESET_VA)[0])
    KF_VA = align(RESET_VA + len(h), 4)
    pad7 = b'\x90' * (KF_VA - (RESET_VA + len(h)))

    # ---- stub J: WM_KILLFOCUS handler — clear the button rollover/hover hint before destroying
    #      the caret. When a modal dialog (Bookmarks/Help/demo RIPs/etc.) steals focus, the parent
    #      never gets the mouse-leave, so the per-button hint text below the buttons stays stuck.
    #      Fix: force a "mouse-out" by pointing the hover hit-test (0x10004035) at off-field coords,
    #      which un-highlights every field and erases its hint label. Then run the original caret
    #      destroy (0x10004340) and return to the RIP_ProcessEvent tail (0x1000445d).
    #      At the WM_KILLFOCUS case esi=RIP context, edi=[esi+0x1e]=field container (mouse XY at
    #      +0x44/+0x48). Both are already live.
    killfocus_hook = """
        test edi, edi
        jz   kf_caret
        mov  dword ptr [edi+0x44], 2000
        mov  dword ptr [edi+0x48], 2000
        lea  eax, [edi+0x44]
        push eax
        push esi
        call 0x10004035
        add  esp, 8
    kf_caret:
        push esi
        call 0x10004340
        add  esp, 4
        jmp  0x1000445d
    """
    j = bytes(ks.asm(killfocus_hook, KF_VA)[0])
    LC_VA = align(KF_VA + len(j), 4)
    pad8 = b'\x90' * (LC_VA - (KF_VA + len(j)))

    # ---- stub K: LoadCursorA wrapper that pins every mouse cursor to CURSOR_PX device pixels.
    #
    #      LoadCursorA has no size argument: it hands back the cursor at the system metric
    #      (SM_CXCURSOR), which is DPI-scaled, so at 192 DPI everything arrives at 64x64 -- twice
    #      the size the artwork was drawn for. LoadImageA takes an explicit cx/cy, so we route
    #      every call through it instead. The size is ABSOLUTE DEVICE PIXELS; no DPI arithmetic
    #      is wanted or needed -- asking for 32 gives 32 at any DPI.
    #
    #      This must cover APP cursors too, not just system ones. Ripscrip.dll ships 14 RT_CURSOR
    #      resources of its own (ids 1-14, all authored 32x32) -- the RIP arrow, the hand/pointer
    #      used over mouse fields, and so on -- loaded at 0x100345d3 as LoadCursorA(hInst, id).
    #      Those are the cursors actually seen over the canvas, so an hInst!=0 early-out would
    #      miss the entire visible problem; hInst is forwarded to LoadImageA verbatim instead.
    #
    #      LR_SHARED keeps the system from handing back a fresh handle per call (the RIP cursor
    #      flips arrow<->pointer on every mouse-field crossing, which would otherwise leak one
    #      cursor each time). It is safe ONLY because every request uses the same CURSOR_PX --
    #      the shared cache is keyed by resource, not size. A size that varied at runtime would
    #      have to drop LR_SHARED and DestroyCursor on replace instead.
    #
    #      The (hInst,name,size) cache short-circuits the common repeat call.
    #      IATs: GetModuleHandleA 0x1009659c, GetProcAddress 0x100965ac, LoadCursorA 0x10096680.
    #      Globals: G_LOADIMAGE, G_CUR_IDC, G_CUR_SIZE, G_CUR_HANDLE, G_CUR_INST.
    CURSOR_PX = 32                  # what the 1997 artwork was drawn at; Windows' classic default
    G_LOADIMAGE = SECT_VA + 0x818
    G_CUR_IDC = SECT_VA + 0x81c
    G_CUR_SIZE = SECT_VA + 0x820
    G_CUR_HANDLE = SECT_VA + 0x824
    G_CUR_INST = SECT_VA + 0x828
    U32_STR = SECT_VA + 0x830       # "user32.dll\0"
    LI_STR = SECT_VA + 0x840        # "LoadImageA\0"
    my_loadcursor = """
        push ebp
        mov  ebp, esp
        sub  esp, 16
        push ebx
        push esi
        mov  eax, [0x%x]
        test eax, eax
        jnz  ml_haveimg
        push %d
        call dword ptr [0x1009659c]
        test eax, eax
        jz   ml_real
        push %d
        push eax
        call dword ptr [0x100965ac]
        test eax, eax
        jz   ml_real
        mov  [0x%x], eax
    ml_haveimg:
        mov  esi, %d
        mov  eax, [ebp+12]
        cmp  eax, [0x%x]
        jne  ml_reload
        mov  eax, [ebp+8]
        cmp  eax, [0x%x]
        jne  ml_reload
        cmp  esi, [0x%x]
        jne  ml_reload
        mov  eax, [0x%x]
        test eax, eax
        jnz  ml_ret
    ml_reload:
        push 0x8000
        push esi
        push esi
        push 2
        push dword ptr [ebp+12]
        push dword ptr [ebp+8]
        call dword ptr [0x%x]
        test eax, eax
        jz   ml_real
        mov  [0x%x], eax
        mov  ecx, [ebp+12]
        mov  [0x%x], ecx
        mov  ecx, [ebp+8]
        mov  [0x%x], ecx
        mov  [0x%x], esi
    ml_ret:
        pop  esi
        pop  ebx
        mov  esp, ebp
        pop  ebp
        ret  8
    ml_real:
        pop  esi
        pop  ebx
        mov  esp, ebp
        pop  ebp
        push dword ptr [esp+8]
        push dword ptr [esp+8]
        call dword ptr [0x10096680]
        ret  8
    """ % (G_LOADIMAGE, U32_STR, LI_STR, G_LOADIMAGE, CURSOR_PX,
           G_CUR_IDC, G_CUR_INST, G_CUR_SIZE, G_CUR_HANDLE,
           G_LOADIMAGE, G_CUR_HANDLE, G_CUR_IDC, G_CUR_INST, G_CUR_SIZE)
    k = bytes(ks.asm(my_loadcursor, LC_VA)[0])

    # ---- stubs I: profile-API wrappers -> keep RIPSCRIP.INI next to RIPTEL.EXE ---------------
    #   Same fix as in patch_riptel.py: the DLL reads RIPSCRIP.INI by BARE name, so Windows
    #   resolves it to %WINDIR% instead of the install directory. These wrappers rewrite the
    #   lpFileName argument to <dir of the EXE>\<name> and call the real API through the
    #   untouched IAT. GetModuleFileNameA(NULL, ...) reports the EXE's path even from inside a
    #   DLL, so the DLL and the EXE anchor to exactly the same directory.
    #   Stateless (path built in the caller's stack frame). Genuine full paths pass through.
    INI_BUF = 416

    # ensure_exedir: fill G_EXEDIR once with the directory of RIPTEL.EXE.
    #   Called from build_ini, so it always runs before the real profile API can dereference
    #   lpDefault -- which is what lets the two DLLPATH reads fall back to the install directory.
    #   Buffer starts zeroed, so byte 0 doubles as the "filled yet?" flag.
    ED_VA = align4(LC_VA + len(k))
    ensure_exedir = """
        cmp  byte ptr [%d], 0
        jne  ee_ret
        push ecx
        push 260
        push %d
        push 0
        call dword ptr [0x10096540]
        test eax, eax
        jz   ee_pop
        cmp  eax, 260
        jae  ee_pop
        mov  ecx, eax
    ee_scan:
        test ecx, ecx
        jz   ee_pop
        dec  ecx
        cmp  byte ptr [ecx + %d], 0x5C
        jne  ee_scan
        mov  byte ptr [ecx + %d], 0
    ee_pop:
        pop  ecx
    ee_ret:
        ret
    """ % (G_EXEDIR, G_EXEDIR, G_EXEDIR, G_EXEDIR)
    ee = bytes(ks.asm(ensure_exedir, ED_VA)[0])

    BI_VA = align4(ED_VA + len(ee))
    build_ini = ("""
        push ebp
        mov  ebp, esp
        push ebx
        push esi
        push edi
        call %d
        mov  edi, [ebp+8]""" % ED_VA) + """
        mov  esi, [ebp+12]
        test esi, esi
        jz   bi_src
        mov  al, [esi]
        test al, al
        jz   bi_src
        cmp  al, 0x5C
        je   bi_src
        mov  al, [esi+1]
        cmp  al, 0x3A
        je   bi_src
        push 260
        push edi
        push 0
        call dword ptr [0x%x]
        test eax, eax
        jz   bi_src
        cmp  eax, 260
        jae  bi_src
        mov  ecx, eax
    bi_scan:
        test ecx, ecx
        jz   bi_src
        dec  ecx
        cmp  byte ptr [edi+ecx], 0x5C
        jne  bi_scan
        inc  ecx
        add  edi, ecx
    bi_copy:
        mov  al, [esi]
        mov  [edi], al
        inc  esi
        inc  edi
        test al, al
        jnz  bi_copy
        mov  eax, [ebp+8]
        jmp  bi_done
    bi_src:
        mov  eax, esi
    bi_done:
        pop  edi
        pop  esi
        pop  ebx
        pop  ebp
        ret
    """ % 0x10096540
    m = bytes(ks.asm(build_ini, BI_VA)[0])

    def prof_wrap(nargs, iat, base):
        fileoff = 8 + 4 * (nargs - 1)
        pushes = "\n".join("        push dword ptr [ebp+%d]" % (8 + 4 * i)
                            for i in range(nargs - 2, -1, -1))
        src = """
        push ebp
        mov  ebp, esp
        sub  esp, %d
        push esi
        push dword ptr [ebp+%d]
        lea  eax, [ebp-%d]
        push eax
        call %d
        add  esp, 8
        mov  esi, eax
        push esi
%s
        call dword ptr [0x%x]
        pop  esi
        mov  esp, ebp
        pop  ebp
        ret  %d
    """ % (INI_BUF, fileoff, INI_BUF, BI_VA, pushes, iat, 4 * nargs)
        return bytes(ks.asm(src, base)[0])

    GPI_VA = align4(BI_VA + len(m))
    n_ = prof_wrap(4, 0x10096500, GPI_VA)          # GetPrivateProfileIntA
    GPS_VA = align4(GPI_VA + len(n_))
    o_ = prof_wrap(6, 0x10096508, GPS_VA)          # GetPrivateProfileStringA
    WPS_VA = align4(GPS_VA + len(o_))
    q_ = prof_wrap(4, 0x100964f8, WPS_VA)          # WritePrivateProfileStringA

    pad9 = b'\x90' * (ED_VA - (LC_VA + len(k)))
    pad9b = b'\x90' * (BI_VA - (ED_VA + len(ee)))
    pad10 = b'\x90' * (GPI_VA - (BI_VA + len(m)))
    pad11 = b'\x90' * (GPS_VA - (GPI_VA + len(n_)))
    pad12 = b'\x90' * (WPS_VA - (GPS_VA + len(o_)))

    body = (a + pad_p + p + pad + b + pad2 + c + pad3 + e + pad4 + f + pad5 + g + pad6 + h
            + pad7 + j + pad8 + k + pad9 + ee + pad9b + m + pad10 + n_ + pad11 + o_ + pad12 + q_)
    assert (WPS_VA - SECT_VA) + len(q_) <= 0x800, "code overflows into globals"
    blob = body + b'\x00' * (0x830 - len(body))
    blob += b'user32.dll\x00';  blob += b'\x00' * (0x840 - len(blob))
    blob += b'LoadImageA\x00';   blob += b'\x00' * (0x870 - len(blob))
    blob += b'kernel32.dll\x00'; blob += b'\x00' * (0x880 - len(blob))
    blob += b'GetTickCount\x00'; blob += b'\x00' * (0x890 - len(blob))
    blob += b'UpdateWindow\x00'; blob += b'\x00' * (0x9c0 - len(blob))  # +0x8a0 G_EXEDIR (288 B)

    # append the section
    new_rawoff = align(len(d), FILE_ALIGN)
    new_rawsz = align(len(blob), FILE_ALIGN)
    hdr = b'.patch\x00\x00' + len(blob).to_bytes(4,'little') + SECT_RVA.to_bytes(4,'little') + \
          new_rawsz.to_bytes(4,'little') + new_rawoff.to_bytes(4,'little') + \
          (0).to_bytes(12,'little') + (0xE0000020).to_bytes(4,"little")
    newhdr = sectab + 40*nsec
    assert all(x == 0 for x in d[newhdr:newhdr+40]), "no room for section header"
    d[newhdr:newhdr+40] = hdr
    d[pe+6:pe+8] = (nsec+1).to_bytes(2,'little')
    d[pe+24+56:pe+24+60] = align(SECT_RVA + len(blob), SECT_ALIGN).to_bytes(4,'little')  # SizeOfImage
    d.extend(b'\x00' * (new_rawoff - len(d)))
    d.extend(blob + b'\x00' * (new_rawsz - len(blob)))
    print("  [ok] .patch section: gcr@0x%x present@0x%x rawoff 0x%x" % (SECT_VA, HOOK_B, new_rawoff))

    # A: redirect GetClientRect call in display-resize (0x10033ad8) -> gcr hook
    #    ...and in the scalable-font sizer (0x100410fb). Fn 0x10040ed0 derives the point size
    #    of RIP scalable text as clientW*72/refW, clientH*72/refH -- from the REAL window client
    #    rect, while the very same function scales other metrics off the engine's display rect
    #    ([inst+0x22]+0x3a/0x3e), which we pin to the 1280x960 stage. In a 1280-wide window the
    #    two agree by luck; maximized (e.g. 3440 wide) the font comes out ~2.7x too big, so the
    #    button rollover status line renders huge and clipped to the canvas edges -- the
    #    "full-screen-only garbled rollover status line". Pinning this rect to the stage makes
    #    both bases agree at every window size; the present's StretchBlt does the scaling.
    #    ...and in RIP_InstanceInit's two remaining reads of the real client rect:
    #    0x100060b4 (the resolution-MODE ladder, writes [[inst+0x22]]+0x46: <=640x350 -> 0,
    #    640x480 -> 1, 800x600 -> 2, 1024x768 -> 3, bigger -> 4) and 0x10006395 (the engine's
    #    ACTUAL resolution, [[inst+0xe]]+0x2c/+0x30, paired with the reference 640x350 at
    #    +0x24/+0x28). Those two fields ARE the RIPscrip virtual->physical scaler: fns 0x10031084
    #    (32-bit) and 0x100310b8 (16-bit) compute `coord * actual / ref` for every RIP coordinate.
    #    Both sites run right AFTER 0x10006078 calls the (hooked) display-resize 0x10033a1a, so the
    #    canvas is already the 1280x960 stage while these still read the window — the same
    #    "engine sees the real window instead of the stage" bug as the font sizer, and never
    #    corrected later (0x1003106b has exactly one call site, this one).
    #    Harmless while the initial client IS 1280x960, which is why it hid for so long. But
    #    create_stub falls back to an 800x600 client whenever 1280x960 + chrome does not fit the
    #    screen (small/low-res displays, high DPI), and then actual=800x600 vs a 1280x960 canvas
    #    scales every RIP coordinate by 0.625: the scene renders into the top-left 500x375 of the
    #    window while the (hooked) font sizer still draws text at full stage size, so labels
    #    overflow their buttons and the copyright line is clipped off the left edge. Verified on a
    #    1024x768 Xephyr display. Pinning also removes a standing 961-vs-960 off-by-one on normal
    #    displays (the initial client is 1280x961, so RIP geometry was stretched by 1/960).
    #    ...and 0x10027aef in fn 0x10027a90 (the scratch-surface builder, callers 0x10027a65 and
    #    0x10046b8e). Decoded: it converts a rect to 640x350 VIRTUAL units as `w*640/clientW` and
    #    `h*350/clientH` (the *350 is the `lea/shl/sub` chain at 0x10027b6c-0x10027b78) and
    #    CreateCompatibleBitmaps that size. The source rect is stage-space, so the divisor must be
    #    the stage too; using the real client under-allocates the scratch surface at every window
    #    size except 1280x960 (maximized at 3440 wide, ~2.7x too small). Near-no-op at the default
    #    1280 window -- it only changes the divisor 961 -> 960 there.
    #    ⚠ This one is NOT machine-verifiable in the dev harness: its path is the Demos/port-capture
    #    transition machinery, and synthetic XTEST input does not reach the engine at all (the
    #    pointer moves, but a hover over a menu button renders a pixel-identical frame -- no
    #    rollover hint, no clicks). It is verified by hand: Demos -> Commands -> Buttons, windowed
    #    and maximized. Hooking it does NOT fix the "resize during a transition corrupts the
    #    canvas" bug -- a separate, still-open defect (see TODO).
    #    NOT hooked, deliberately (all verified window-space, correct as-is): 0x100034f9 and
    #    0x100188a2 (dialog centering over the parent: GetWindowRect(dlg) + GetClientRect(parent)
    #    + ClientToScreen, 0xFFFF/-1 meaning "centre"), 0x10012bdd (CreateRectRgn for the window
    #    DC's clip), 0x10005f8b (PatBlt BLACKNESS over the whole window at init) and 0x10005f5d
    #    (its rect is overwritten at 0x100060b4 before any use — dead).
    for site, what in ((0x10033ad8, "display"), (0x100410fb, "font-sizer"),
                       (0x100060b4, "init-mode"), (0x10006395, "init-actual-res"),
                       (0x10027aef, "scratch-surface")):
        rel = (SECT_VA - (site + 5)) & 0xffffffff
        patch(T(site), bytes([0xFF,0x15,0x44,0x66,0x09,0x10]),
              bytes([0xE8]) + rel.to_bytes(4,'little') + b'\x90',
              "%s GetClientRect->hook @0x%x" % (what, site))
    # I: redirect every profile-API call site -> the INI wrappers, so RIPSCRIP.INI resolves next
    #    to RIPTEL.EXE instead of %WINDIR%. This is a BYTE-PATTERN scan, so it is confined to
    #    .text: otherwise it also matches the `call dword ptr [<iat>]` inside the wrappers we
    #    inject into .patch and turns each wrapper's call to the real API into a call to itself
    #    (infinite recursion on the first settings read).
    _tlo = _thi = None
    for _i in range(nsec):
        _h = pe + 24 + optsz + 40 * _i
        if bytes(d[_h:_h+5]).rstrip(b'\x00') == b'.text':
            _tlo = struct.unpack('<I', d[_h+20:_h+24])[0]
            _thi = _tlo + struct.unpack('<I', d[_h+16:_h+20])[0]
    assert _tlo is not None, "no .text section?"
    _t2v = lambda o: file_off_inv(d, o)
    for iat, stub, what in ((0x10096500, GPI_VA, "GetPrivateProfileIntA"),
                            (0x10096508, GPS_VA, "GetPrivateProfileStringA"),
                            (0x100964f8, WPS_VA, "WritePrivateProfileStringA")):
        old_bytes = b'\xff\x15' + iat.to_bytes(4, 'little')
        n2, pos = 0, _tlo
        while True:
            pos = bytes(d).find(old_bytes, pos, _thi)
            if pos < 0:
                break
            rel = (stub - (_t2v(pos) + 5)) & 0xffffffff
            d[pos:pos+6] = b'\xe8' + rel.to_bytes(4, 'little') + b'\x90'
            n2 += 1
            pos += 6
        assert n2, "no call sites found for %s" % what
        print("  [ok] %-28s -> ini wrapper @0x%x  (%d call sites)" % (what, stub, n2))

    # J: default [PATHS] DLLPATH to the EXE's directory instead of the 1997 literal "C:\\RIPSCRIP".
    #    Both reads (lpDefault pushed at 0x1000591f and 0x10005ac3, for the
    #    GetPrivateProfileStringA at 0x1000592e / 0x10005ad2) bail out when the returned length is
    #    0, so with no RIPSCRIP.INI the engine cannot find its resources and startup stalls with
    #    the window stuck on "(Initializing)". G_EXEDIR is filled by ensure_exedir before the real
    #    API ever looks at lpDefault.
    for site in (0x1000591f, 0x10005ac3):
        patch(T(site), b'\x68' + (0x100797e8).to_bytes(4, 'little'),
              b'\x68' + G_EXEDIR.to_bytes(4, 'little'),
              "DLLPATH default -> exe dir @0x%x" % site)

    # B: redirect present BitBlt (0x1000456f) -> StretchBlt hook
    rel = (HOOK_B - (0x1000456f + 5)) & 0xffffffff
    patch(T(0x1000456f), bytes([0xFF,0x15,0xE4,0x63,0x09,0x10]),
          bytes([0xE8]) + rel.to_bytes(4,'little') + b'\x90', "present BitBlt->StretchBlt")
    # C: redirect both InvalidateRect call sites -> full-window hook
    for site in (0x1000544d, 0x10005481):
        rel = (INVAL_VA - (site + 5)) & 0xffffffff
        patch(T(site), bytes([0xFF,0x15,0x5C,0x66,0x09,0x10]),
              bytes([0xE8]) + rel.to_bytes(4,'little') + b'\x90', "InvalidateRect->full @0x%x" % site)
    # D: redirect the 5 incremental canvas->window BitBlts -> invalidate (present via WM_PAINT)
    for site in (0x100094bf, 0x100095b4, 0x10013caf, 0x100334ca, 0x100336e0):
        rel = (INVP_VA - (site + 5)) & 0xffffffff
        patch(T(site), bytes([0xFF,0x15,0xE4,0x63,0x09,0x10]),
              bytes([0xE8]) + rel.to_bytes(4,'little') + b'\x90', "incr-blit->invalidate @0x%x" % site)
    # K: redirect the standard LoadCursorA sites -> canvas-scaled cursor wrapper (client cursor
    #    tracks the render-surface scale instead of the OS DPI size).
    for site in (0x10006523, 0x10034549, 0x10034558, 0x100345d3, 0x1003460f, 0x1003467a):
        rel = (LC_VA - (site + 5)) & 0xffffffff
        patch(T(site), bytes([0xFF,0x15,0x80,0x66,0x09,0x10]),
              bytes([0xE8]) + rel.to_bytes(4,'little') + b'\x90', "LoadCursorA->scaled @0x%x" % site)

    # F: terminal cursor / reverse-video cell (fn 0x1002c3f7) XORs straight to the window DC
    #    (+0x62) in 1280-space, so it vanishes/mislands after resize. Reroute its InvertRect+
    #    mirror block (0x1002c40a..0x1002c421, 23 bytes; edi=instance, esi=rect) through
    #    xor_on_canvas so it inverts on the canvas and presents scaled.
    old = bytes([0x56, 0xFF,0x77,0x62, 0xFF,0x15,0xDC,0x66,0x09,0x10,
                 0x56, 0xFF,0x77,0x62, 0x57, 0xE8,0x4B,0x78,0xFE,0xFF, 0x83,0xC4,0x0C])
    rel = (XOC_VA - (0x1002c40a + 2 + 5)) & 0xffffffff        # call is at +2 (after push esi;push edi)
    new = bytes([0x56, 0x57, 0xE8]) + rel.to_bytes(4,'little') + b'\x90' * (len(old) - 7)
    patch(T(0x1002c40a), old, new, "cursor XOR->canvas @0x1002c40a")

    # J: redirect the WM_KILLFOCUS dispatch (je 0x10004529 @0x10004457) -> killfocus_hook, so a modal
    #    stealing focus clears the stuck button hover hint (then it destroys the caret as before).
    rel = (KF_VA - (0x10004457 + 6)) & 0xffffffff
    patch(T(0x10004457), bytes([0x0F,0x84,0xCC,0x00,0x00,0x00]),
          bytes([0x0F,0x84]) + rel.to_bytes(4,'little'), "WM_KILLFOCUS->hover-clear @0x10004457")

    # G: redirect SetCaretPos (0x10018cd8) -> scaler stub, so the text caret follows the resized
    #    window (position + size) instead of positioning in 1280x960 stage space.
    rel = (CARET_VA - (0x10018cd8 + 5)) & 0xffffffff
    patch(T(0x10018cd8), bytes([0xFF,0x15,0xC8,0x66,0x09,0x10]),
          bytes([0xE8]) + rel.to_bytes(4,'little') + b'\x90', "SetCaretPos->scaler @0x10018cd8")

    # H: redirect the 4 CreateCaret sites -> caret_reset thunk (zeros tracked size then real create),
    #    so a WM_SETFOCUS-time recreate while resized gets re-scaled on the next SetCaretPos.
    for site in (0x100043ca, 0x10007ac7, 0x10007fe4, 0x10008384):
        rel = (RESET_VA - (site + 5)) & 0xffffffff
        patch(T(site), bytes([0xFF,0x15,0x4C,0x66,0x09,0x10]),
              bytes([0xE8]) + rel.to_bytes(4,'little') + b'\x90', "CreateCaret->reset @0x%x" % site)

    # L: terminal text region -> the row counts RIPscrip actually specifies (80x25 for the
    #    mode RIPtel runs).
    #    The engine keeps per-text-mode geometry in two parallel WORD tables in .rdata:
    #      cols[] @0x100760c8 = {80, 91, 80, 91, 40}   <- matches the spec exactly
    #      rows[] @0x100760d8 = {42, 42, 24, 24, 39}   <- every entry is short
    #    indexed by RIP_TEXT_WINDOW's <size> parameter (0=8x8, 1=7x8, 2=8x14, 3=7x14,
    #    4=16x14; the per-mode cell size is the byte pair table @0x100760b8). 0x10008577
    #    builds the default text window as SetRect(0,0,cols[m]-1,rows[m]-1) and hands it to
    #    RIP_TEXT_WINDOW (0x10008034), which stores cols at record+0x24 and rows at +0x25.
    #    All eight callers of 0x10008577 are mode-change / reset paths, so RIP_RESET_WINDOWS
    #    (`!|*`) and the mode commands pick this table up too.
    #    The RIPscrip 3.0 spec's own size table -- and RIPtel's shipped MESSAGES.HLP, which
    #    lists the modes as "80x43, 91x43, 80x25, 91x25, 40x25" -- give 43/43/25/25/25.
    #    Text coords live in a 640x350 virtual space (consts 0x27f/0x15d in 0x10008034):
    #    25 x 14 = 350 and 43 x 8 = 344 both fit, so the stock values reserve a bottom line
    #    for RIPscrip 1.x's in-canvas status bar, which this version never draws -- the row
    #    is simply wasted. At the 1280x960 stage, mode 2's cell is 38.4px and 25 rows fill it
    #    exactly.
    #    **Mode 4 (16x14) is deliberately LEFT ALONE at its stock 39.** It looked like a
    #    copy/paste slip (39 = cols[4]-1, and 39 x 14 = 546 overruns the 350-line text space),
    #    but the maintainer's read is that 39 is correct for that mode's terminal font face,
    #    so it stays stock until someone confirms otherwise. See TODO.
    # ---- MicroANSI terminal font: teach the resolution whitelist about our stage ----
    #   The engine only loads a bitmap terminal font from FONTS/RIPscrip.maf for six
    #   hardcoded resolutions. The whitelist at 0x1004716b sets [ebp-0x38] = 0 for anything
    #   else, which skips the MAF loader call at 0x10047536 and falls straight through to
    #   CreateFontA(..., ANSI_CHARSET, "RIPScrip") at 0x100476b6 -- the TrueType font, which
    #   has outlines for only 210 of its 399 glyph slots: nothing for 0x01-0x1F, 0x7F, the
    #   box drawing, tau or phi, and the byte->glyph mapping goes through CP1252 instead of
    #   CP437. Measured: with the stage pinned to 1280x960 the engine never even opens the
    #   container (WINEDEBUG=+file shows no CreateFileW for it). See
    #   research/cp437-terminal-font.md.
    #
    #   STAGE_W x STAGE_H matches none of the six, so stock behaviour here is always the
    #   TrueType fallback. Repurpose the *exact* 640x480 arm: the GetClientRect hook pins
    #   the display to the stage, so that arm can never fire on its own in this build.
    #   Pairs with the STAGE_W x STAGE_H entry that _transform/scripts/make_maf.py adds to
    #   the font container (1280x960 is exactly 2x 640x480, so its five fonts are the
    #   640x480 ones pixel-doubled -- lossless for a 1bpp bitmap).
    #   ⚠ Both halves are required. The patch alone finds no matching entry and falls back
    #     to TrueType exactly as before; the container alone is never read.
    assert (STAGE_W, STAGE_H) == (1280, 960), \
        "MicroANSI whitelist patch assumes a 1280x960 stage (2x the 640x480 font set); " \
        "make_maf.py must be taught the new size too"
    SW = STAGE_W.to_bytes(2, 'little')
    SH = STAGE_H.to_bytes(2, 'little')
    for va, pre, stock, val, what in (
        (0x1004716f, b'\x66\x81\xfb',     b'\x80\x02', SW, 'cmp  bx, 640'),
        (0x10047176, b'\x66\x81\x7d\x14', b'\xe0\x01', SH, 'cmp  [ebp+0x14], 480'),
        (0x1004717e, b'\x66\xc7\x45\xfe', b'\x80\x02', SW, 'mov  [ebp-2], 640'),
        (0x10047184, b'\x66\xc7\x45\xfc', b'\xe0\x01', SH, 'mov  [ebp-4], 480'),
    ):
        patch(T(va), pre + stock, pre + val,
              "MicroANSI %s->%d" % (what, int.from_bytes(val, 'little')))

    SPEC_ROWS = {0: (43, '8x8'), 1: (43, '7x8'), 2: (25, '8x14'), 3: (25, '7x14')}
    STOCK_ROWS = {0: 42, 1: 42, 2: 24, 3: 24}
    for m, (rows, name) in SPEC_ROWS.items():
        patch(T(0x100760d8) + 2*m, STOCK_ROWS[m].to_bytes(2, 'little'), rows.to_bytes(2, 'little'),
              "text rows %d->%d mode %d (%s)" % (STOCK_ROWS[m], rows, m, name))
    assert struct.unpack('<H', d[T(0x100760d8)+8:T(0x100760d8)+10])[0] == 39, \
        "rows[4] (mode 4, 16x14) must stay at its stock 39"
    #    ...and the ANSI DECSTBM (ESC[r) "no parameters" default bottom margin, which is
    #    likewise a hardcoded 24 (three sites in the CSI handler 0x10037067). It is capped
    #    to the live row count right after, so 25 simply means "whole window" again.
    for site in (0x100370ab, 0x100370bc, 0x100370d3):
        patch(T(site), bytes([0x66, 0xC7, 0x45, 0xFE, 0x18, 0x00]),
              bytes([0x66, 0xC7, 0x45, 0xFE, 0x19, 0x00]),
              "DECSTBM default bottom 24->25 @0x%x" % site)

    # M: RIPscrip version reply -> RIPVER (see the constant at the top of this file; it is the
    #    RIPscrip language level, deliberately NOT the application version).
    #    One literal at .data 0x100803b0 serves BOTH consumers, so they can never disagree:
    #      - the ESC[! auto-sense reply. 0x10035627 sends the string bare (14 B); the ESC[3!
    #        variant (0x10035658) runs it through the "%s%c" @0x100803a8 with CR and the send
    #        helper adds the LF, so that one goes out as "...\r\n" (16 B). Both verified live.
    #      - the $RIPVER$ text variable (getter @0x1004b6d1; writes are rejected).
    #    It sits in the terminal-identification cluster, right before the ESC[?6;128;1c device
    #    attributes replies -- 14 bytes plus a 2-byte NUL pad, so 15 chars is the in-place
    #    ceiling.
    #    NO CR/LF is appended: bare 14 bytes is what both RIPterm and SyncTERM send, and hosts
    #    time out in ~1-1.5 s waiting for it. The CR/LF-terminated form is already reachable on
    #    demand via ESC[3!, so baking one in here would only double it up on that path.
    assert len(RIPVER) == len(STOCK_RIPVER) == 14, "reply must stay 14 bytes"
    assert RIPVER[:10] == b'RIPSCRIP03', \
        "hosts identify RIP 3.x clients by the RIPSCRIP03 prefix; do not change the language level"
    patch(T(0x100803b0), STOCK_RIPVER + b'\x00\x00', RIPVER + b'\x00\x00',
          "RIPscrip reply %s->%s" % (STOCK_RIPVER.decode(), RIPVER.decode()))

    # N: $COLORS$ at 32-bit colour depth -> report 16777216 instead of 4294967296.
    #    The handler (0x100180ff) computes GetDeviceCaps(PLANES) * GetDeviceCaps(BITSPIXEL) and
    #    uses it as an index 0..32 into a jump table @0x10018278; each case loads a pre-baked
    #    decimal string equal to 2^bits ("2","4",...,"16777216","2147483648","4294967296").
    #    On any modern 32-bpp display the index is 32, so $COLORS$ returns "4294967296" = 2^32.
    #    RIPscrip's <<IF>> parses operands as 32-bit integers, so 2^32 WRAPS TO 0 -- verified
    #    live: with $COLORS$ = "4294967296", both `$COLORS$="4294967296"` and `$COLORS$="0"`
    #    evaluate TRUE, and `$COLORS$<"1"` is TRUE. Hence `<<IF $COLORS$<"256">>` is true and
    #    every shipped scene takes the LOW-COLOUR branch: flat BLUEBACK.FN instead of the
    #    dithered BLUEFADE.FN gradient. All 15 corpus files use that one identical comparison.
    #    Fix: CLAMP -- never report more than 16777216. Every table slot above bits==24, plus
    #    the >32 default arm, is repointed at the bits==24 case. 16777216 is also the truthful
    #    answer for real hardware: 32-bpp is 24 bits of colour plus 8 of alpha/padding, so there
    #    really are only 2^24 distinct colours, and no display shows more.
    #
    #    Which slots were actually broken (a signed 32-bit parse is the limit, 2^31 = 2147483648):
    #        bits <= 30  values <= 2^30, parse fine, compare correctly  -- 24 bpp is NOT affected
    #        bits == 31  "2147483648" = INT_MAX+1, overflows to negative -> reads < 256
    #        bits == 32  "4294967296" wraps to 0                        -> reads < 256
    #        bits >  32  default arm returns "0"                        -> reads < 256
    #    Only 31/32/default misbehave, and only 32 occurs in practice; the rest are clamped for
    #    uniformity so the whole overflow class is gone rather than merely the reachable case.
    #    Wrapping (not saturating) is established: "4294967296" tested EQUAL to "0", whereas a
    #    strtol-style parse would have clamped to 2147483647.
    #
    #    Data-only: DWORDs in the jump table plus one instruction operand for the default arm.
    #    The now-unused "2147483648"/"4294967296" strings are left in place.
    COLORS_TBL = 0x10018278
    CASE_24BIT = 0x10018224                      # loads "16777216"
    STOCK_CASES = {                              # index -> stock case address
        25: 0x1001822b, 26: 0x10018232, 27: 0x10018239, 28: 0x10018240,
        29: 0x10018247, 30: 0x1001824e, 31: 0x10018255, 32: 0x1001825c,
    }
    for idx, stock in sorted(STOCK_CASES.items()):
        patch(T(COLORS_TBL) + 4*idx, stock.to_bytes(4, 'little'),
              CASE_24BIT.to_bytes(4, 'little'), "$COLORS$ clamp bits=%d -> 16777216" % idx)
    #    ...and the "PLANES*BITSPIXEL > 32" default arm @0x10018148, which loads the "0" string
    #    (0x10079714). Rewrite just its imm32 operand to the "16777216" string; the bits==0 case
    #    at 0x10018152 loads the same pointer and is deliberately left reporting "0".
    patch(T(0x10018148 + 1), (0x10079714).to_bytes(4, 'little'),
          (0x1007cfec).to_bytes(4, 'little'), "$COLORS$ clamp >32bpp default -> 16777216")

    open(dst, 'wb').write(d)
    print("done ->", dst)


def file_off_inv(d, off):
    """File offset -> VA (inverse of file_off)."""
    pe = struct.unpack('<I', d[0x3c:0x40])[0]
    IMAGEBASE = struct.unpack('<I', d[pe+24+28:pe+24+32])[0]
    nsec = struct.unpack('<H', d[pe+6:pe+8])[0]
    optsz = struct.unpack('<H', d[pe+20:pe+22])[0]
    sectab = pe + 24 + optsz
    for i in range(nsec):
        o = sectab + 40*i
        sva = struct.unpack('<I', d[o+12:o+16])[0]
        raw = struct.unpack('<I', d[o+20:o+24])[0]
        rsz = struct.unpack('<I', d[o+16:o+20])[0]
        if raw <= off < raw + rsz:
            return IMAGEBASE + sva + (off - raw)
    return None


def file_off(d, va):
    pe = struct.unpack('<I', d[0x3c:0x40])[0]
    IMAGEBASE = struct.unpack('<I', d[pe+24+28:pe+24+32])[0]
    nsec = struct.unpack('<H', d[pe+6:pe+8])[0]
    optsz = struct.unpack('<H', d[pe+20:pe+22])[0]
    sectab = pe + 24 + optsz
    rva = va - IMAGEBASE
    for i in range(nsec):
        o = sectab + 40*i
        sva = struct.unpack('<I', d[o+12:o+16])[0]; vs = struct.unpack('<I', d[o+8:o+12])[0]
        raw = struct.unpack('<I', d[o+20:o+24])[0]
        if sva <= rva < sva+vs:
            return raw + (rva - sva)
    raise ValueError("no section for VA 0x%x" % va)


if __name__ == '__main__':
    build(sys.argv[1], sys.argv[2])
