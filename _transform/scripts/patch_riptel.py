#!/usr/bin/env python3
"""
RIPtel 3.1 RIPTEL.EXE patcher.

Applies (see research/install-findings.md sections 11 and 13,
and research/reverse-engineering.md for the license-string details):
  - registration block removal + 60-day time-bomb removal (isRegistered -> 1)
  - registered user = "RIPtel User"
  - high-resolution performance nag suppression
  - License-modal text replaced with ../patch/license.new.bin (project notice)
  - windowed launch: content 1280x960 (fallback 800x600), centered in work area
  - window-proc subclass: rescale-on-resize with a 250 ms debounced repaint, 4:3 aspect lock
  - screen-center all top-level dialogs that were template-positioned

Requires the `keystone-engine` assembler for the injected code section.
Usage:  patch_riptel.py <in RIPTEL.EXE> <out RIPTEL.EXE>
"""
import sys, shutil, struct, os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import buildversion

# The application version this EXE reports is the stock literal "3.1" @VMA 0x43f330 (file
# 0x3cb30), in the About/identity string cluster ("TeleGrafix Communications, Inc.",
# "RIPtel Visual Telnet", "3.1", "Win32"). Five code sites load it: 0x408d8d plus the four
# About format-string branches 0x40a123 / 0x40a13c / 0x40a160 / 0x40a179.
# It is DELIBERATELY LEFT ALONE for now -- see the "hard-coded 3.1" item in TODO.md. The
# slot is 3 bytes + 1 NUL, so any replacement must be <= 3 chars in place.
# Only the RIPscrip language reply (in Ripscrip.dll) is currently driven by version.json.
APP_VERSION_VA = 0x43f330

def build(src, dst):
    print("[patch_riptel] version.json %s (app version literal @0x%x left at stock \"3.1\")"
          % (buildversion.load()['version'], APP_VERSION_VA))
    shutil.copyfile(src, dst)
    d = bytearray(open(dst, 'rb').read())
    T = lambda v: v - 0x401000 + 0x400        # .text VMA -> file
    D = lambda v: v - 0x43a000 + 0x37800      # .data VMA -> file
    assert bytes(d[D(APP_VERSION_VA):D(APP_VERSION_VA)+4]) == b'3.1\x00', \
        "app version literal moved -- update APP_VERSION_VA and the TODO note"

    def patch(off, old, new, label):
        assert bytes(d[off:off+len(old)]) == bytes(old), \
            "%s: want %s @0x%x got %s" % (label, bytes(old).hex(), off, bytes(d[off:off+len(old)]).hex())
        d[off:off+len(new)] = new
        print("  [ok] %-34s @0x%06x %s->%s" % (label, off, bytes(old).hex(), bytes(new).hex()))

    # ---- 1) registration + time bomb: isRegistered() @0x40448a always 1 ----
    for vma, rel in ((0x404492, 0x33), (0x40449a, 0x2b), (0x4044a2, 0x23), (0x4044b4, 0x11)):
        patch(T(vma), bytes([0x74, rel]), b'\x90\x90', "isReg je@0x%x" % vma)
    patch(T(0x404689), bytes([0x83, 0x3d, 0x5e, 0xad, 0x43, 0x00]),
          bytes([0xb8, 0x3c, 0x00, 0x00, 0x00, 0xc3]), "evalDays=60")

    # ---- 2) registered name -> "RIPtel User" ----
    d[D(0x447ca8):D(0x447ca8)+12] = b'RIPtel User\x00'
    print("  [ok] embed 'RIPtel User' @0x%06x" % D(0x447ca8))
    patch(T(0x40a1c3), bytes([0x74, 0x1c]), bytes([0xeb, 0x1c]), "About simple-format")
    patch(T(0x40a1e1), bytes([0x68, 0x0a, 0xad, 0x43, 0x00]),
          bytes([0x68, 0xa8, 0x7c, 0x44, 0x00]), "About name ptr")

    # ---- 3) suppress high-res performance nag ----
    patch(T(0x409e07), bytes([0x7c, 0x4b]), bytes([0xeb, 0x4b]), "video-nag jl->jmp")

    # ---- 3b) replace the License-modal text with the project notice ----
    #   The License modal shows ONE NUL-terminated C string in .data at VMA 0x43ffb4 (file
    #   0x3d7b4): original title/copyright/contact + DISCLAIMER + full TeleGrafix EULA, ending
    #   at the NUL @VMA 0x447c51 (file 0x45451). A single pointer variable @VMA 0x447c5c
    #   (file 0x4545c) -> 0x43ffb4, loaded by exactly one code site (mov eax,[0x447c5c] @0x40a474)
    #   which serves BOTH the first-load display and the Help > Software license menu command.
    #   So an in-place overwrite here changes the text on every path. We keep the pointer as-is
    #   and zero the trailing slack so no original text lingers. Do NOT write past the NUL: only
    #   ~11 bytes separate it from the pointer table. (See research/reverse-engineering.md.)
    lic_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'patch', 'license.new.bin')
    lic = open(lic_path, 'rb').read()
    assert not lic.startswith(b'version https://git-lfs'), \
        "license.new.bin is an unresolved Git-LFS pointer; run `git lfs pull`"
    assert lic[-1:] == b'\x00', "license.new.bin must be NUL-terminated"
    LIC_START = D(0x43ffb4)                 # file 0x3d7b4 (string start)
    LIC_NUL   = D(0x447c51)                 # file 0x45451 (original terminator)
    slot = LIC_NUL - LIC_START + 1          # bytes available, incl. the terminator slot
    assert bytes(d[LIC_START:LIC_START+20]) == b'RIPtel Visual Telnet', "license string moved?"
    assert d[LIC_NUL] == 0, "license terminator not at file 0x%x" % LIC_NUL
    assert bytes(d[D(0x447c5c):D(0x447c5c)+4]) == (0x43ffb4).to_bytes(4, 'little'), \
        "license pointer @0x447c5c changed?"
    assert len(lic) <= slot, "license.new.bin (%d B) exceeds the %d B slot" % (len(lic), slot)
    d[LIC_START:LIC_START+len(lic)] = lic
    d[LIC_START+len(lic):LIC_NUL+1] = b'\x00' * (slot - len(lic))
    print("  [ok] license modal -> license.new.bin (%d B; %d B slack zeroed, ptr unchanged)"
          % (len(lic), slot - len(lic)))

    # ---- 3c) fix the truncated telnet SEND-LOCATION subnegotiation ----
    #   Stock bug. On DO SEND-LOCATION (option 23, RFC 779) RIPtel sprintf()s the full reply
    #   "%c%c%c%s%c%c" = IAC SB 23 "Using RIPtel Telnet Client!" IAC SE (32 B) into a 40 B
    #   stack buffer @0x41fac8, then queues it with a HARDCODED length of 5 (@0x41faeb) --
    #   so only "IAC SB 23 U s" reaches the wire and the subnegotiation is never terminated.
    #   Every byte the client sends afterwards is swallowed by the host as SB payload until
    #   some later IAC SE turns up: on Synchronet that ate WONT NEWENV, our NAWS reply and
    #   the whole TTYPE response. The location string is a fixed banner strcpy'd from
    #   0x44b1c0 at init (the only other reference to the 0x452420 buffer), so the correct
    #   length is a constant 3 + 27 + 2 = 32.
    patch(T(0x41faeb), bytes([0x6A, 0x05]), bytes([0x6A, 0x20]), "SEND-LOCATION len 5->32")

    # ---- 4) keep CS_HREDRAW|CS_VREDRAW (0x23) so a resize invalidates the whole client,
    #         letting the DLL's StretchBlt present re-scale on every size change. (no-op patch) ----

    # ---- 5) injected code section (.patch): create-stub + wndproc subclass ----
    from keystone import Ks, KS_ARCH_X86, KS_MODE_32
    ks = Ks(KS_ARCH_X86, KS_MODE_32)
    BASE = 0x495000

    # string constants live at a fixed offset near the end of the 0x1000 section
    USER32_STR = BASE + 0xF00     # "user32.dll\0"
    DPIAWARE_STR = BASE + 0xF20   # "SetProcessDPIAware\0"
    LOADIMAGE_STR = BASE + 0xF40  # "LoadImageA\0"
    SPIINFO_STR = BASE + 0xF60    # "SystemParametersInfoA\0" (resolved on demand by snap43)

    CURSOR_PX = 32                # keep in sync with patch_ripscrip.py stub K

    create_stub = """
        push %d
        call dword ptr [0x45b670]
        test eax, eax
        jz   dpi_done
        push %d
        push eax
        call dword ptr [0x45b72c]
        test eax, eax
        jz   dpi_done
        call eax
    dpi_done:
        push ebp
        push edi
        push esi
        push ebx
        mov  edi, esp
        push 32
        call dword ptr [0x45b904]""" % (USER32_STR, DPIAWARE_STR) + """
        lea  ebx, [eax+eax]
        push 33
        call dword ptr [0x45b904]
        lea  esi, [eax+eax]
        push 4
        call dword ptr [0x45b904]
        add  esi, eax
        push 15
        call dword ptr [0x45b904]
        add  esi, eax
        push 17
        call dword ptr [0x45b904]
        mov  ebp, eax
        push 16
        call dword ptr [0x45b904]
        mov  ecx, eax
        mov  eax, ebx
        add  eax, 1280
        cmp  eax, ecx
        jg   fb
        mov  edx, esi
        add  edx, 960
        cmp  edx, ebp
        jle  big
    fb:
        mov  eax, ebx
        add  eax, 800
        mov  [edi+44], eax
        mov  eax, esi
        add  eax, 600
        mov  [edi+48], eax
        jmp  center
    big:
        mov  eax, ebx
        add  eax, 1280
        mov  [edi+44], eax
        mov  edx, esi
        add  edx, 960
        mov  [edi+48], edx
    center:
        mov  dword ptr [edi+32], 0x00CF0000
        push 0
        call dword ptr [0x45b904]
        sub  eax, [edi+44]
        sar  eax, 1
        mov  [edi+36], eax
        mov  eax, ebp
        sub  eax, [edi+48]
        sar  eax, 1
        mov  [edi+40], eax
        pop  ebx
        pop  esi
        pop  edi
        pop  ebp
        jmp  dword ptr [0x45b9ac]
    """
    b1 = bytes(ks.asm(create_stub, BASE)[0])
    HOOK = (BASE + len(b1) + 3) & ~3
    pad1 = b'\x90' * (HOOK - (BASE + len(b1)))

    # Window-proc subclass:
    #   WM_ENTERSIZEMOVE -> set the DLL's G_RESIZING flag (0x100a1814) so the engine SKIPS its
    #                       expensive scaled present during the interactive drag (outline only)
    #   WM_CREATE        -> start a 12 ms timer (id 0x52495054 'RIPT') that drives all repainting
    #   WM_TIMER (ours)  -> if the DLL raised G_DIRTY (0x100a182c), clear it and InvalidateRect once
    #                       => the window repaints at ~80 fps instead of once per engine draw op.
#                       (SetTimer granularity is ~15.6 ms, so 16 asks for the practical
#                       maximum; WM_TIMER never accumulates, so a slow paint simply drops
#                       ticks and the rate degrades gracefully -- no adaptive logic needed.)
    #                       The DLL's inval/invp hooks now only raise the flag; see patch_ripscrip.py.
    #                       Polled, so the final frame is never dropped -- it lands on the next tick.
    #                       Timers with any other id fall through to the original wndproc untouched.
    #   WM_SIZE          -> while dragging: do nothing (frozen); else snap CLIENT to exact 4:3
    #   WM_EXITSIZEMOVE  -> clear the flag, snap to 4:3, and force ONE clean repaint (snap on release)
    #   snap43           -> width-driven 4:3 (height = client_w*3/4), but BOUNDED:
    #                       * returns immediately if WS_MAXIMIZE is set. A maximized window must
    #                         keep the size the WM gave it; the DLL's present already pillarboxes
    #                         any aspect. Snapping it instead produced a client 3440*3/4 = 2580 px
    #                         tall on a 1440 px screen -- the whole full-screen "content off the
    #                         bottom" bug.
    #                       * clamps the derived window height to what is actually left below the
    #                         window's own top -- GetSystemMetrics(SM_CYMAXIMIZED), i.e. the work
    #                         area (taskbar-aware, unlike SM_CYFULLSCREEN which also measures from
    #                         y=0 and so lets a window at y=250 still end 200 px past the screen),
    #                         minus wr.top, with a 240 px floor. When it clamps it derives the
    #                         WIDTH from that height instead (client_w = client_h*4/3), so
    #                         widening by the frame can never push the bottom off the screen.
    #                       * then pulls Y up so top+height still fits, and skips the MoveWindow
    #                         entirely when both dimensions are already within 2 px (this replaces
    #                         the old |cw*3-ch*4| < 8 early-out, which could not see the clamp).
    #   mouse            -> remap client coords to the 1280x960 stage (letterbox aware)
    #   else             -> original wndproc 0x407345
    # The G_RESIZING address is a hard contract with patch_ripscrip.py (DLL @ base 0x10000000).
    wndproc_hook = """
        mov  eax, [esp+8]
        cmp  eax, 0x231
        je   wmenter
        cmp  eax, 0x232
        je   wmexit
        cmp  eax, 0x104
        je   syskey
        cmp  eax, 5
        je   wmsize
        cmp  eax, 1
        je   wmcreate
        cmp  eax, 0x113
        je   wmtimer
        cmp  eax, 0x200
        jl   toorig
        cmp  eax, 0x209
        jle  mouseremap
    toorig:
        jmp  0x407345

    wmenter:
        mov  dword ptr [0x100a1814], 1
        jmp  0x407345

    syskey:
        cmp  dword ptr [esp+12], 0x0D
        jne  toorig
        test dword ptr [esp+16], 0x40000000
        jnz  ae_eat
        mov  eax, [esp+4]
        push -16
        push eax
        call dword ptr [0x45b9a0]
        test eax, 0x01000000
        jnz  ae_restore
        mov  eax, [esp+4]
        push 3
        push eax
        call dword ptr [0x45b91c]
        jmp  ae_eat
    ae_restore:
        mov  eax, [esp+4]
        push 9
        push eax
        call dword ptr [0x45b91c]
    ae_eat:
        xor  eax, eax
        ret  16

    wmexit:
        mov  dword ptr [0x100a1814], 0
        mov  eax, [esp+4]
        push eax
        call snap43
        mov  eax, [esp+4]
        push 1
        push 0
        push eax
        call dword ptr [0x45b9ec]
        jmp  0x407345

    wmcreate:
        push 0
        push 12
        push 0x52495054
        push dword ptr [esp+16]
        call dword ptr [0x45b964]
        jmp  0x407345

    wmtimer:
        mov  eax, [esp+12]
        cmp  eax, 0x52495054
        jne  toorig
        cmp  dword ptr [0x100a182c], 0
        je   wt_done
        mov  dword ptr [0x100a182c], 0
        mov  eax, [esp+4]
        push 1
        push 0
        push eax
        call dword ptr [0x45b9ec]
    wt_done:
        xor  eax, eax
        ret  16

    wmsize:
        cmp  dword ptr [0x100a1814], 0
        jne  toorig
        mov  eax, [esp+4]
        push eax
        call snap43
        xor  eax, eax
        ret  16

    snap43:
        push ebp
        mov  ebp, esp
        sub  esp, 64
        push ebx
        push esi
        push edi
        mov  esi, [ebp+8]
        push -16
        push esi
        call dword ptr [0x45b9a0]
        test eax, 0x01000000
        jnz  sizedone
        lea  eax, [ebp-16]
        push eax
        push esi
        call dword ptr [0x45b908]
        mov  ebx, [ebp-8]
        mov  edi, [ebp-4]
        test ebx, ebx
        jle  sizedone
        test edi, edi
        jle  sizedone
        lea  eax, [ebp-32]
        push eax
        push esi
        call dword ptr [0x45b8f8]
        mov  eax, [ebp-24]
        sub  eax, [ebp-32]
        sub  eax, ebx
        mov  [ebp-40], eax
        mov  eax, [ebp-20]
        sub  eax, [ebp-28]
        sub  eax, edi
        mov  [ebp-44], eax
        push USER32_STR
        call dword ptr [0x45b670]
        test eax, eax
        jz   s43_wafail
        push SPIINFO_STR
        push eax
        call dword ptr [0x45b72c]
        test eax, eax
        jz   s43_wafail
        push 0
        lea  ecx, [ebp-64]
        push ecx
        push 0
        push 48
        call eax
        test eax, eax
        jz   s43_wafail
        mov  eax, [ebp-52]
        test eax, eax
        jg   s43_haveb
    s43_wafail:
        push 1
        call dword ptr [0x45b904]
        mov  [ebp-52], eax
    s43_haveb:
        mov  eax, [ebp-52]
        mov  ecx, [ebp-28]
        test ecx, ecx
        jge  s43_topok
        xor  ecx, ecx
    s43_topok:
        sub  eax, ecx
        cmp  eax, 240
        jge  s43_haveh
        mov  eax, 240
    s43_haveh:
        mov  [ebp-36], eax
        mov  edi, ebx
        lea  edi, [edi+edi*2]
        sar  edi, 2
        add  edi, [ebp-44]
        mov  eax, [ebp-24]
        sub  eax, [ebp-32]
        mov  [ebp-48], eax
        mov  eax, [ebp-36]
        test eax, eax
        jle  s43_check
        cmp  edi, eax
        jle  s43_check
        mov  edi, eax
        sub  eax, [ebp-44]
        cmp  eax, 4
        jl   sizedone
        shl  eax, 2
        cdq
        mov  ecx, 3
        idiv ecx
        add  eax, [ebp-40]
        mov  [ebp-48], eax
    s43_check:
        mov  eax, [ebp-24]
        sub  eax, [ebp-32]
        sub  eax, [ebp-48]
        cdq
        xor  eax, edx
        sub  eax, edx
        cmp  eax, 2
        jg   s43_move
        mov  eax, [ebp-20]
        sub  eax, [ebp-28]
        sub  eax, edi
        cdq
        xor  eax, edx
        sub  eax, edx
        cmp  eax, 2
        jle  sizedone
    s43_move:
        mov  eax, [ebp-28]
        mov  ecx, [ebp-52]
        test ecx, ecx
        jle  s43_ytop
        sub  ecx, edi
        cmp  eax, ecx
        jle  s43_ytop
        mov  eax, ecx
    s43_ytop:
        test eax, eax
        jge  s43_go
        xor  eax, eax
    s43_go:
        push 1
        push edi
        push dword ptr [ebp-48]
        push eax
        push dword ptr [ebp-32]
        push esi
        call dword ptr [0x45b94c]
    sizedone:
        pop  edi
        pop  esi
        pop  ebx
        mov  esp, ebp
        pop  ebp
        ret  4

    mouseremap:
        push ebp
        mov  ebp, esp
        sub  esp, 48
        push ebx
        push esi
        push edi
        mov  esi, [ebp+8]
        lea  eax, [ebp-16]
        push eax
        push esi
        call dword ptr [0x45b908]
        mov  ecx, [ebp-8]
        mov  edx, [ebp-4]
        mov  eax, ecx
        lea  eax, [eax+eax*2]
        mov  ebx, edx
        shl  ebx, 2
        cmp  eax, ebx
        jl   mbox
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
        jmp  mhave
    mbox:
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
    mhave:
        mov  eax, [ebp+20]
        movsx ecx, ax
        sub  ecx, [ebp-20]
        imul ecx, ecx, 1280
        mov  eax, [ebp-28]
        test eax, eax
        jle  mnox
        mov  edi, ecx
        mov  eax, edi
        cdq
        idiv dword ptr [ebp-28]
        mov  edi, eax
        jmp  mclampx
    mnox:
        xor  edi, edi
    mclampx:
        test edi, edi
        jge  mcx1
        xor  edi, edi
    mcx1:
        cmp  edi, 1279
        jle  mcx2
        mov  edi, 1279
    mcx2:
        mov  eax, [ebp+20]
        sar  eax, 16
        sub  eax, [ebp-24]
        imul eax, eax, 960
        mov  ecx, [ebp-32]
        test ecx, ecx
        jle  mnoy
        cdq
        idiv dword ptr [ebp-32]
        jmp  mclampy
    mnoy:
        xor  eax, eax
    mclampy:
        test eax, eax
        jge  mcy1
        xor  eax, eax
    mcy1:
        cmp  eax, 959
        jle  mcy2
        mov  eax, 959
    mcy2:
        shl  eax, 16
        and  edi, 0xffff
        or   eax, edi
        mov  [ebp+20], eax
        pop  edi
        pop  esi
        pop  ebx
        mov  esp, ebp
        pop  ebp
        jmp  0x407345
    """
    wndproc_hook = (wndproc_hook
                    .replace('USER32_STR', str(USER32_STR))
                    .replace('SPIINFO_STR', str(SPIINFO_STR)))
    b2 = bytes(ks.asm(wndproc_hook, HOOK)[0])
    NAWS = (HOOK + len(b2) + 3) & ~3
    pad2 = b'\x90' * (NAWS - (HOOK + len(b2)))

    # Telnet NAWS (RFC 1073) — announce the real terminal size to the host.
    #   Stock RIPtel answers "IAC WONT NAWS" to every DO NAWS (option 31 lands on the generic
    #   refuse case in the DO-handler's jump table @0x41ee00/idx @0x41ee30), so hosts fall back
    #   to their own default — Synchronet reports "TERM: 80x24" and only paints 24 rows, which
    #   wastes the 25th row the engine now has (see patch_ripscrip.py, "text rows 24->25").
    #   This stub front-ends the DO handler (0x41eb19): for option 31 it answers WILL and
    #   immediately sends the subnegotiation with the real geometry; every other option falls
    #   through to the original handler untouched.
    #     wire bytes: FF FB 1F  FF FA 1F 00 50 00 19 FF F0   (WILL NAWS; SB NAWS 80 x 25 SE)
    #   Called cdecl as (ctx, option): [ebp+8]=ctx, [ebp+12]=option (signed byte, as the
    #   original reads it with movsbw). send() = 0x436dec (WSOCK32 ord 19 thunk, __stdcall);
    #   socket handle global = [0x44b0f4]. The two option-state arrays and the 0x464 status
    #   post mirror what the handler's own "reply WILL" case (0x41ebf0/0x41ec3d) does:
    #   0x451fc0[opt]=1, 0x452380[opt]=0, PostMessage(ctx, 0x464, socket, 2).
    TERM_COLS, TERM_ROWS = 80, 25          # keep in sync with patch_ripscrip.py's rows table
    naws_bytes = bytes([0xFF, 0xFB, 0x1F,
                        0xFF, 0xFA, 0x1F,
                        (TERM_COLS >> 8) & 0xFF, TERM_COLS & 0xFF,
                        (TERM_ROWS >> 8) & 0xFF, TERM_ROWS & 0xFF,
                        0xFF, 0xF0])
    assert 0xFF not in naws_bytes[6:10], "a size byte of 255 would need IAC doubling"
    w0, w1, w2 = (int.from_bytes(naws_bytes[i:i+4], 'little') for i in (0, 4, 8))
    naws_hook = """
        push ebp
        mov  ebp, esp
        movsx eax, byte ptr [ebp+12]
        cmp  eax, 31
        je   naws_do
        pop  ebp
        jmp  0x41eb19
    naws_do:
        sub  esp, 16
        mov  dword ptr [ebp-16], 0x%08x
        mov  dword ptr [ebp-12], 0x%08x
        mov  dword ptr [ebp-8],  0x%08x
        push 0
        push %d
        lea  eax, [ebp-16]
        push eax
        push dword ptr [0x44b0f4]
        call 0x436dec
        mov  word ptr [0x44b0d8], 31
        mov  dword ptr [0x%x], 1
        mov  dword ptr [0x%x], 0
        push 2
        push dword ptr [0x44b0f4]
        push 0x464
        push dword ptr [ebp+8]
        call dword ptr [0x45b8c8]
        mov  esp, ebp
        pop  ebp
        ret
    """ % (w0, w1, w2, len(naws_bytes), 0x451fc0 + 4*31, 0x452380 + 4*31)
    b3 = bytes(ks.asm(naws_hook, NAWS)[0])
    LC = (NAWS + len(b3) + 3) & ~3
    pad3 = b'\x90' * (LC - (NAWS + len(b3)))

    # LoadCursorA wrapper — pin the EXE's cursors to CURSOR_PX device pixels, the same way
    # patch_ripscrip.py stub K does for the engine's. LoadCursorA has no size argument and hands
    # back SM_CXCURSOR, which scales with DPI (32@96, 64@192) and stretches 32x32 artwork 2x on a
    # high-DPI display; LoadImageA's cx/cy are absolute device pixels, so the size is DPI-proof.
    #   Sites: IDC_WAIT 0x41503e / 0x4159aa / 0x416b14 (the hourglass), and IDC_ARROW 0x420c0b /
    #   0x420c4e feeding the SamplerStatus / StatusField WNDCLASSes. Without this the hourglass
    #   comes out 64x64 on real Windows at 192 DPI while every RIP cursor is 32x32. (Under Wine
    #   SM_CXCURSOR stays 32, so this is invisible there — it is a correctness fix, not a
    #   reproducible-here one.)
    #   Stateless on purpose: this .patch section is 0x60000020 (READ|EXECUTE, NOT writable), so
    #   there is nowhere to cache. LR_SHARED makes the system own the caching instead, which also
    #   avoids leaking a handle per call. LR_SHARED is safe only because every request uses the
    #   same fixed size — the shared cache is keyed by resource, not size.
    #   __stdcall(hInst, name): caller pushes name then hInst, so [ebp+8]=hInst, [ebp+12]=name.
    #   IATs: GetModuleHandleA 0x45b670, GetProcAddress 0x45b72c, LoadCursorA 0x45b940.
    loadcursor_hook = """
        push ebp
        mov  ebp, esp
        push %d
        call dword ptr [0x45b670]
        test eax, eax
        jz   el_real
        push %d
        push eax
        call dword ptr [0x45b72c]
        test eax, eax
        jz   el_real
        push 0x8000
        push %d
        push %d
        push 2
        push dword ptr [ebp+12]
        push dword ptr [ebp+8]
        call eax
        test eax, eax
        jz   el_real
        pop  ebp
        ret  8
    el_real:
        pop  ebp
        push dword ptr [esp+8]
        push dword ptr [esp+8]
        call dword ptr [0x45b940]
        ret  8
    """ % (USER32_STR, LOADIMAGE_STR, CURSOR_PX, CURSOR_PX)
    b4 = bytes(ks.asm(loadcursor_hook, LC)[0])

    code = b1 + pad1 + b2 + pad2 + b3 + pad3 + b4
    assert len(code) <= 0xF00, "code overruns the string constants at +0xF00"
    # string constants at fixed offsets referenced by create_stub's DPI-aware injection
    blob = code + b'\x00' * (0xF00 - len(code))
    blob += b'user32.dll\x00';           blob += b'\x00' * (0xF20 - len(blob))
    blob += b'SetProcessDPIAware\x00';    blob += b'\x00' * (0xF40 - len(blob))
    blob += b'LoadImageA\x00';            blob += b'\x00' * (0xF60 - len(blob))
    blob += b'SystemParametersInfoA\x00'; blob += b'\x00' * (0xF80 - len(blob))
    assert len(blob) <= 0x1000, "blob too big for section"

    # append a new .patch section (spare header slot exists before first raw data)
    def align(v, a): return (v + a - 1) & ~(a - 1)
    pe = struct.unpack('<I', d[0x3c:0x40])[0]
    nsec = struct.unpack('<H', d[pe+6:pe+8])[0]
    optsz = struct.unpack('<H', d[pe+20:pe+22])[0]
    sectab = pe + 24 + optsz
    SECT_ALIGN = struct.unpack('<I', d[pe+24+32:pe+24+36])[0]
    FILE_ALIGN = struct.unpack('<I', d[pe+24+36:pe+24+40])[0]
    IMAGEBASE = struct.unpack('<I', d[pe+24+28:pe+24+32])[0]
    lva = lv = 0
    for i in range(nsec):
        o = sectab + 40*i
        va = struct.unpack('<I', d[o+12:o+16])[0]; vs = struct.unpack('<I', d[o+8:o+12])[0]
        if va > lva:
            lva, lv = va, vs
    new_vaddr = align(lva + lv, SECT_ALIGN)
    assert BASE == IMAGEBASE + new_vaddr, "BASE 0x%x != IMAGEBASE+RVA 0x%x" % (BASE, IMAGEBASE + new_vaddr)
    new_rawoff = align(len(d), FILE_ALIGN)
    new_rawsz = align(len(blob), FILE_ALIGN)
    hdr = b'.patch\x00\x00' + len(blob).to_bytes(4, 'little') + new_vaddr.to_bytes(4, 'little') + \
          new_rawsz.to_bytes(4, 'little') + new_rawoff.to_bytes(4, 'little') + \
          (0).to_bytes(12, 'little') + (0x60000020).to_bytes(4, 'little')
    newhdr_off = sectab + 40*nsec
    assert all(b == 0 for b in d[newhdr_off:newhdr_off+40]), "no room for section header"
    d[newhdr_off:newhdr_off+40] = hdr
    d[pe+6:pe+8] = (nsec+1).to_bytes(2, 'little')
    d[pe+24+56:pe+24+60] = align(new_vaddr + len(blob), SECT_ALIGN).to_bytes(4, 'little')  # SizeOfImage
    d.extend(b'\x00' * (new_rawoff - len(d)))
    d.extend(blob + b'\x00' * (new_rawsz - len(blob)))
    print("  [ok] .patch section: stub@0x%x hook@0x%x (rawoff 0x%x)" % (BASE, HOOK, new_rawoff))

    # redirect every LoadCursorA site -> fixed-size cursor wrapper (LC is already a runtime VA)
    for site in (0x41503e, 0x4159aa, 0x416b14, 0x420c0b, 0x420c4e):
        rel = (LC - (site + 5)) & 0xffffffff
        patch(T(site), bytes([0xFF, 0x15, 0x40, 0xB9, 0x45, 0x00]),
              bytes([0xE8]) + rel.to_bytes(4, 'little') + b'\x90',
              "LoadCursorA->%dpx @0x%x" % (CURSOR_PX, site))
    # redirect main-window CreateWindowExA (0x409900) -> create-stub (BASE is already a runtime VA)
    rel = (BASE - (0x409900 + 5)) & 0xffffffff
    patch(T(0x409900), bytes([0xFF, 0x15, 0xAC, 0xB9, 0x45, 0x00]),
          bytes([0xE8]) + rel.to_bytes(4, 'little') + b'\x90', "main CreateWindowEx->stub")
    # subclass main window: WNDCLASS.lpfnWndProc 0x407345 -> hook (HOOK is already a runtime VA)
    patch(T(0x40989f), (0x407345).to_bytes(4, 'little'), HOOK.to_bytes(4, 'little'),
          "lpfnWndProc->hook")
    # front-end the telnet DO-option handler so DO NAWS is answered with the real 80x25
    rel = (NAWS - (0x41e4ba + 5)) & 0xffffffff
    patch(T(0x41e4ba), bytes([0xE8]) + ((0x41eb19 - (0x41e4ba + 5)) & 0xffffffff).to_bytes(4, 'little'),
          bytes([0xE8]) + rel.to_bytes(4, 'little'), "telnet DO-handler->NAWS stub")

    # ---- 6) screen-center top-level dialogs that lack DS_CENTER ----
    rsrc_va = rsrc_raw = None
    allsec = []
    for i in range(nsec + 1):
        o = sectab + 40*i
        nm = d[o:o+8].rstrip(b'\0'); vs = struct.unpack('<I', d[o+8:o+12])[0]
        va = struct.unpack('<I', d[o+12:o+16])[0]; raw = struct.unpack('<I', d[o+20:o+24])[0]
        allsec.append((va, vs, raw))
        if nm == b'.rsrc':
            rsrc_va, rsrc_raw = va, raw
    def rva2off(rva):
        for va, vs, raw in allsec:
            if va <= rva < va+vs:
                return raw + (rva - va)
    def dirnode(off):
        n = rsrc_raw + off
        nn = struct.unpack('<H', d[n+12:n+14])[0]; ni = struct.unpack('<H', d[n+14:n+16])[0]
        return [(struct.unpack('<I', d[n+16+8*e:n+20+8*e])[0],
                 struct.unpack('<I', d[n+20+8*e:n+24+8*e])[0]) for e in range(nn+ni)]
    centered = 0
    for name, ptr in dirnode(0):
        if name == 5 and (ptr & 0x80000000):
            for n2, p2 in dirnode(ptr & 0x7fffffff):
                if p2 & 0x80000000:
                    for n3, p3 in dirnode(p2 & 0x7fffffff):
                        de = rsrc_raw + (p3 & 0x7fffffff)
                        drva = struct.unpack('<I', d[de:de+4])[0]
                        o = rva2off(drva)
                        ex = struct.unpack('<H', d[o+2:o+4])[0] == 0xffff
                        soff = (o+12) if ex else o
                        style = struct.unpack('<I', d[soff:soff+4])[0]
                        if not (style & 0x800):        # DS_CENTER
                            struct.pack_into('<I', d, soff, style | 0x800)
                            centered += 1
    print("  [ok] DS_CENTER added to %d dialog templates" % centered)

    open(dst, 'wb').write(d)
    print("done ->", dst)

if __name__ == '__main__':
    build(sys.argv[1], sys.argv[2])
