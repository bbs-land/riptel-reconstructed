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
    T2V = lambda o: o + 0x401000 - 0x400      # file -> .text VMA (inverse of T)
    #   .text raw bounds -- the profile-API redirect below scans for a BYTE PATTERN, so it must be
    #   confined to the original code. Without this it also matches the `call dword ptr [<iat>]`
    #   inside the wrapper stubs we inject into .patch, and rewrites each wrapper's call to the
    #   real API into a call to itself => infinite recursion at the first settings read.
    _pe_off = struct.unpack('<I', d[0x3c:0x40])[0]
    _nsec = struct.unpack('<H', d[_pe_off+6:_pe_off+8])[0]
    _optsz = struct.unpack('<H', d[_pe_off+20:_pe_off+22])[0]
    TEXT_LO = TEXT_HI = None
    for _i in range(_nsec):
        _h = _pe_off + 24 + _optsz + 40 * _i
        if bytes(d[_h:_h+5]).rstrip(b'\x00') == b'.text':
            _raw = struct.unpack('<I', d[_h+20:_h+24])[0]
            _sz = struct.unpack('<I', d[_h+16:_h+20])[0]
            TEXT_LO, TEXT_HI = _raw, _raw + _sz
    assert TEXT_LO is not None, "no .text section?"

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

    # 3d) File > Open > RIPscrip file pops a stray "Text Mesage" box (sic -- one 's') before the
    #     file picker: MessageBoxA(GetFocus(), "Text Mesage", "Text", MB_ICONQUESTION) at the very
    #     top of the handler @0x40610c. Body and caption are both placeholders and the result is
    #     discarded, so it is leftover debug code that shipped. NOP the whole call.
    #     Nothing branches into the range -- the two jumps in this handler (0x406130 -> 0x40614d
    #     and 0x40614b -> 0x4061ac) both land outside it -- so a flat NOP fill is safe. The
    #     genuine "RIPscrip graphics are not currently enabled" warning right after it is KEPT.
    DBGBOX = bytes.fromhex('6a20'                    # push MB_ICONQUESTION
                           '68f4e94300'              # push "Text"
                           '68e8e94300'              # push "Text Mesage"
                           'ff15a8b84500'            # call GetFocus
                           '50'                      # push eax
                           'ff15f4b94500')           # call MessageBoxA
    patch(T(0x406110), DBGBOX, b'\x90' * len(DBGBOX), "stray 'Text Mesage' box -> nop")

    # 3e) ...and the same handler calls RIP_Redisplay(inst) immediately before RIP_ProcessFile,
    #     which merely re-presents the screen that is about to be replaced -- so a loaded file
    #     lands on top of whatever was already drawn. Point that call at RIP_FullReset instead:
    #     same cdecl(inst) shape, same 14 bytes, so it is a 4-byte rel32 swap and nothing shifts.
    #     RIP_FullReset is the engine's `!|*` (RIP_RESET_WINDOWS) -- clears the canvas and
    #     restores the default palette/windows/font state, which is the state a standalone .RIP
    #     expects. Both are already imported (Redisplay IAT 0x45b7b8, FullReset IAT 0x45b848).
    patch(T(0x406195), bytes.fromhex('e87e5e0100'), bytes.fromhex('e8265f0100'),
          "open-RIP: Redisplay -> FullReset")

    # ---- 3a) never show the "Did you know..." tips dialog at startup ----
    #   Startup runs:
    #       0x409d5d  cmp dword ptr [0x44fb88], 0   ; the ShowTips global
    #       0x409d64  je   0x409d6b                 ; 0 -> skip
    #       0x409d66  call 0x41922c                 ; the tips dialog
    #       0x409d6b  ...                           ; rest of startup
    #   je -> jmp makes the skip unconditional, so the dialog never appears at startup no matter
    #   what the INI says. This matters because the app REWRITES ShowTips=1 into its INI: a user
    #   who unticks the box can still get the dialog back from a stale/duplicate INI (and on a
    #   case-sensitive filesystem, from a second file -- see the RIPtel.ini/RIPTEL.INI note in
    #   install-findings.md).
    #   0x44fb88 is the ShowTips global; it is registered against the "ShowTips" INI key
    #   (string @0x448d14) by the settings-table call at 0x40ea03, and the tips dialog's own
    #   checkbox (control 0x66) reads/writes it at 0x419131/0x4191c5. None of that is touched --
    #   only the startup call site -- so Help's own tips entry still works if invoked by hand.
    patch(T(0x409d64), bytes([0x74, 0x05]), bytes([0xeb, 0x05]), "startup tips je->jmp")

    # ---- 3c) never show the license modal at first run ----
    #   Gate function @0x4099c7 (no args, cdecl, returns 1 = "carry on"):
    #       4099c7  push 1 / push 0 / push 0x43f54c ("LicenseViewed") / call 0x40d9e2  ; read flag
    #       4099da  jne  0x409a01                ; already viewed -> return 1
    #       4099e2  call 0x40a4d2                ; <-- the modal
    #       4099ec  jne  0x4099f2                ; accepted -> record it
    #       4099ee  xor  eax, eax                ; DECLINED -> return 0, and the app exits
    #       4099f9  call 0x40da05                ; write LicenseViewed=1
    #       409a01  mov  eax, 1 / ret
    #   jne -> jmp at 0x4099da takes the "already viewed" exit unconditionally, so the modal, the
    #   decline-and-exit path and the INI write all disappear. The flag read stays (harmless) and
    #   the text itself is untouched, so Help > Software license still shows the notice patched in
    #   by 3b below.
    patch(T(0x4099da), bytes([0x75, 0x25]), bytes([0xeb, 0x25]), "license gate jne->jmp")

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
    K32_STR     = BASE + 0xF80    # "kernel32.dll\0"
    GEV_STR     = BASE + 0xFA0    # "GetEnvironmentVariableA\0"
    UPROF_STR   = BASE + 0xFC0    # "USERPROFILE\0"
    DLSUF_STR   = BASE + 0xFE0    # "\\Downloads\0"
    GDI32_STR   = BASE + 0x1000   # "gdi32.dll\0"
    AFRE_STR    = BASE + 0x1020   # "AddFontResourceExA\0" (resolved on demand)
    TTFREL_STR  = BASE + 0x1040   # "\\Ripscrip.ttf\0"
    SHELL32_STR = BASE + 0x1060   # "shell32.dll\0"    (web_open)
    SHEXEC_STR  = BASE + 0x1070   # "ShellExecuteA\0"
    OPEN_STR    = BASE + 0x1080   # "open\0"
    WOFAIL_STR  = BASE + 0x1090   # web_open failure text (<= 0x6f chars + NUL)
    HELPNAME_STR = BASE + 0x1100  # "riptel.help.html\0"          (help_open)
    GOTONAME_STR = BASE + 0x1120  # "riptel.help.goto.html\0"
    CTXFMT_STR   = BASE + 0x1140  # "#ctx-%lu\0"   (wsprintfA)
    SEARCH_STR   = BASE + 0x1150  # "#search\0"
    HEX_STR      = BASE + 0x1160  # "0123456789ABCDEF"
    HOFAIL_STR   = BASE + 0x1180  # help_open failure text (<= 0x3f chars + NUL)
    REDIR_STR    = BASE + 0x11C0  # the goto page, wsprintfA(fmt, frag, frag)

    # Runtime buffers for the default install / download directory. They live in the DEAD SLACK
    # of the original EULA string in .data (chars 0xC0000040 = writable), which patch 3b already
    # zero-fills: the new licence text ends well before 0x440600 and the original terminator sits
    # at 0x447c51, so 0x446000/0x446200 are inside ~30 KB of guaranteed-zero, unreferenced bytes.
    # Zero-initialised is what makes the "filled yet?" test below work.
    EXEDIR_BUF = 0x446000         # <dir of RIPTEL.EXE>, no trailing backslash
    DLDIR_BUF  = 0x446200         # %USERPROFILE%\Downloads (falls back to EXEDIR_BUF)
    FONTPATH_BUF = 0x446400       # <exe dir>\Ripscrip.ttf, built once by load_font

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

    # ---- stubs I: profile-API wrappers -> keep the INIs next to RIPTEL.EXE ----------------
    #   RIPTEL.EXE (and Ripscrip.dll) ask for their settings with the BARE names "RIPtel.ini",
    #   "RIPTEL.INI" and "RIPSCRIP.INI". GetPrivateProfileString/Int and WritePrivateProfileString
    #   resolve any name that is not a full path against %WINDIR%, never the program's own folder
    #   -- install-findings.md section 7.1 calls this the single biggest portability problem, and
    #   it is what stopped the payload from being an "unzip anywhere and run" package: with
    #   nothing in %WINDIR% the app comes up with empty settings, does not know its own install
    #   path, and dies with "Can't open help file MESSAGES.HLP".
    #   These wrappers rewrite the lpFileName argument to <dir of the EXE>\<name> and then call
    #   the real API through the untouched IAT. GetModuleFileNameA(NULL, ...) returns the EXE's
    #   own path even when called from inside the DLL, so both binaries anchor to the same place.
    #   Stateless: the path is built in the caller's stack frame, so the .patch section stays
    #   READ|EXECUTE (no cached buffer, nothing to make writable).
    #   Pass-through untouched when lpFileName is NULL/empty, starts with a backslash, or is
    #   drive-qualified ("X:..."), so a genuine full path is never rewritten.
    INI_BUF = 416                     # scratch: 260 for the module path + room for the name

    # ensure_dirs: fill EXEDIR_BUF / DLDIR_BUF once, lazily.
    #   Called from build_ini, i.e. from every profile-API call. That ordering is the whole point:
    #   the app reads its settings (0x40947d -> 0x408dca) BEFORE it creates the main window, so
    #   create_stub would be far too late to prepare these. A wrapper, by contrast, always runs
    #   before the real API can dereference lpDefault, so the buffers are guaranteed populated by
    #   the time a missing key falls back to them -- no assumption about startup order at all.
    #   Buffers start zeroed, so byte 0 doubles as the "already filled?" flag; if
    #   GetModuleFileNameA fails we simply retry on the next call.
    ED = (LC + len(b4) + 3) & ~3
    ensure_dirs = """
        cmp  byte ptr [%d], 0
        jne  ed_ret
        push ebx
        push esi
        push edi
        push 260
        push %d
        push 0
        call dword ptr [0x45b71c]
        test eax, eax
        jz   ed_pop
        cmp  eax, 260
        jae  ed_pop
        mov  ecx, eax
    ed_scan:
        test ecx, ecx
        jz   ed_pop
        dec  ecx
        cmp  byte ptr [ecx + %d], 0x5C
        jne  ed_scan
        mov  byte ptr [ecx + %d], 0
        push %d
        call dword ptr [0x45b670]
        test eax, eax
        jz   ed_fallback
        push %d
        push eax
        call dword ptr [0x45b72c]
        test eax, eax
        jz   ed_fallback
        push 240
        push %d
        push %d
        call eax
        test eax, eax
        jz   ed_fallback
        cmp  eax, 240
        jae  ed_fallback
        lea  edi, [eax + %d]
        mov  esi, %d
    ed_app:
        mov  cl, [esi]
        mov  [edi], cl
        inc  esi
        inc  edi
        test cl, cl
        jnz  ed_app
        push 0
        push %d
        call dword ptr [0x45b6e0]
        jmp  ed_pop
    ed_fallback:
        mov  esi, %d
        mov  edi, %d
    ed_fb:
        mov  cl, [esi]
        mov  [edi], cl
        inc  esi
        inc  edi
        test cl, cl
        jnz  ed_fb
    ed_pop:
        pop  edi
        pop  esi
        pop  ebx
    ed_ret:
        ret
    """ % (EXEDIR_BUF, EXEDIR_BUF, EXEDIR_BUF, EXEDIR_BUF,
           K32_STR, GEV_STR, DLDIR_BUF, UPROF_STR, DLDIR_BUF, DLSUF_STR, DLDIR_BUF,
           EXEDIR_BUF, DLDIR_BUF)
    b4b = bytes(ks.asm(ensure_dirs, ED)[0])

    # load_font: make the app-local Ripscrip.ttf usable WITHOUT installing it into
    #   %WINDIR%\Fonts or touching the registry. AddFontResourceExA(path, FR_PRIVATE, 0)
    #   loads it for this process only, so every CreateFontA("RIPScrip", ...) in the EXE and
    #   in Ripscrip.dll resolves it, and it is released when the process exits.
    #   Measured cause this exists: without the font visible to GDI the terminal maps bytes
    #   through CP1252, so the CP437 high range renders as Latin-1 accented letters
    #   (see research/cp437-terminal-font.md).
    #   Called from build_ini right after ensure_dirs, i.e. when settings are first read --
    #   well before the main window and before the engine creates any font.
    #   FONTPATH_BUF[0] doubles as the "already done" flag (the buffer starts zeroed); if
    #   EXEDIR_BUF is not populated yet we return untouched and retry on the next call.
    #   AddFontResourceExA is Win2000+ so it is not in the IAT -- resolved via
    #   GetModuleHandleA/GetProcAddress. gdi32 is always loaded (the EXE imports CreateFontA).
    LF = (ED + len(b4b) + 3) & ~3     # load_font
    load_font = """
        cmp  byte ptr [%d], 0
        jne  lf_ret
        cmp  byte ptr [%d], 0
        je   lf_ret
        push ebx
        push esi
        push edi
        mov  esi, %d
        mov  edi, %d
    lf_dir:
        mov  cl, [esi]
        mov  [edi], cl
        inc  esi
        inc  edi
        test cl, cl
        jnz  lf_dir
        dec  edi
        mov  esi, %d
    lf_name:
        mov  cl, [esi]
        mov  [edi], cl
        inc  esi
        inc  edi
        test cl, cl
        jnz  lf_name
        push %d
        call dword ptr [0x45b670]
        test eax, eax
        jz   lf_pop
        push %d
        push eax
        call dword ptr [0x45b72c]
        test eax, eax
        jz   lf_pop
        push 0
        push 0x10
        push %d
        call eax
    lf_pop:
        pop  edi
        pop  esi
        pop  ebx
    lf_ret:
        ret
    """ % (FONTPATH_BUF, EXEDIR_BUF, EXEDIR_BUF, FONTPATH_BUF, TTFREL_STR,
           GDI32_STR, AFRE_STR, FONTPATH_BUF)
    b4c = bytes(ks.asm(load_font, LF)[0])

    BI = (LF + len(b4c) + 3) & ~3     # build_ini
    build_ini = ("""
        push ebp
        mov  ebp, esp
        push ebx
        push esi
        push edi
        call %d
        call %d
        mov  edi, [ebp+8]""" % (ED, LF)) + """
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
        call dword ptr [0x45b71c]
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
    """
    b5 = bytes(ks.asm(build_ini, BI)[0])

    # one wrapper per API: nargs (for the stdcall ret) and the IAT of the real function
    def prof_wrap(nargs, iat, base):
        fileoff = 8 + 4 * (nargs - 1)          # [ebp+..] of lpFileName, always the LAST arg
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
    """ % (INI_BUF, fileoff, INI_BUF, BI, pushes, iat, 4 * nargs)
        return bytes(ks.asm(src, base)[0])

    GPI = (BI + len(b5) + 3) & ~3
    b6 = prof_wrap(4, 0x45b678, GPI)           # GetPrivateProfileIntA
    GPS = (GPI + len(b6) + 3) & ~3
    b7 = prof_wrap(6, 0x45b694, GPS)           # GetPrivateProfileStringA
    WPS = (GPS + len(b7) + 3) & ~3
    b8 = prof_wrap(4, 0x45b6a4, WPS)           # WritePrivateProfileStringA

    # sauce_open: strip a SAUCE record before the engine sees a directly-opened .RIP file.
    #   SAUCE (acid.org, rev 5) appends metadata to art files:
    #       [content][0x1A EOF][optional COMNT block][128-byte record]
    #   The record is the last 128 bytes ("SAUCE" + "00"); byte 104 is the comment-line count,
    #   giving a comment block of 5 + n*64 bytes. The correct cut is the **EOF character**, not
    #   the record start -- cutting at the record would leave the comment block and the 0x1A in
    #   the stream. It is content metadata, not application data, so the renderer must not see it.
    #   Without this the trailing bytes are drawn as garbage.
    #
    #   ⚠ SCOPE (maintainer's call): direct File > Open only -- NOT the wire, NOT RIPscrip
    #   includes. That falls out naturally: RIP_ProcessFile has exactly ONE call site in the EXE
    #   (0x4061a4, this handler), the telnet stream goes through RIP_ProcessBuffer (0x405bf3,
    #   0x41f325), and `$>FILE$` includes are resolved inside Ripscrip.dll and never reach the
    #   export. So patching this one call site cannot leak into the other paths.
    #
    #   Falls back to the stock RIP_ProcessFile whenever there is no SAUCE record or anything
    #   goes wrong, so ordinary files keep the original code path byte for byte.
    #   Conventions verified against the DLL, not the call sites (the push order is misleading):
    #     RIP_ProcessFile(inst, filename)        cdecl  -- thunk 0x41c012
    #     RIP_ProcessBuffer(inst, buffer, len)   cdecl  -- thunk 0x41bfe8, args read at
    #                                                   [ebp+8]/[ebp+0xc]/[ebp+0x10]
    SO = (WPS + len(b8) + 3) & ~3
    sauce_open = """
        push ebp
        mov  ebp, esp
        sub  esp, 0x98
        push ebx
        push esi
        push edi
        push 0
        push 0
        push 3
        push 0
        push 1
        push 0x80000000
        push dword ptr [ebp+12]
        call dword ptr [0x45b7ac]
        mov  dword ptr [ebp-0x84], eax
        cmp  eax, -1
        je   so_fallback
        push 2
        push 0
        push 0
        push eax
        call dword ptr [0x45b7a4]
        mov  dword ptr [ebp-0x88], eax
        cmp  eax, 0x80
        jb   so_close
        sub  eax, 0x80
        push 0
        push 0
        push eax
        push dword ptr [ebp-0x84]
        call dword ptr [0x45b7a4]
        push 0
        lea  eax, [ebp-0x94]
        push eax
        push 0x80
        lea  eax, [ebp-0x80]
        push eax
        push dword ptr [ebp-0x84]
        call dword ptr [0x45b7a8]
        test eax, eax
        je   so_close
        cmp  dword ptr [ebp-0x94], 0x80
        jne  so_close
        cmp  dword ptr [ebp-0x80], 0x43554153
        jne  so_close
        cmp  byte ptr [ebp-0x7c], 0x45
        jne  so_close
        mov  eax, dword ptr [ebp-0x88]
        sub  eax, 0x80
        mov  dword ptr [ebp-0x8c], eax
        movzx ecx, byte ptr [ebp-0x18]
        test ecx, ecx
        jz   so_nocomnt
        shl  ecx, 6
        add  ecx, 5
        sub  eax, ecx
        jbe  so_close
        mov  dword ptr [ebp-0x8c], eax
    so_nocomnt:
        mov  eax, dword ptr [ebp-0x8c]
        test eax, eax
        jz   so_close
        dec  eax
        push 0
        push 0
        push eax
        push dword ptr [ebp-0x84]
        call dword ptr [0x45b7a4]
        push 0
        lea  eax, [ebp-0x94]
        push eax
        push 1
        lea  eax, [ebp-0x80]
        push eax
        push dword ptr [ebp-0x84]
        call dword ptr [0x45b7a8]
        cmp  byte ptr [ebp-0x80], 0x1a
        jne  so_havecut
        dec  dword ptr [ebp-0x8c]
    so_havecut:
        mov  eax, dword ptr [ebp-0x8c]
        test eax, eax
        jz   so_close
        push eax
        push 0
        call dword ptr [0x45b688]
        test eax, eax
        je   so_close
        mov  dword ptr [ebp-0x90], eax
        push 0
        push 0
        push 0
        push dword ptr [ebp-0x84]
        call dword ptr [0x45b7a4]
        push 0
        lea  eax, [ebp-0x94]
        push eax
        push dword ptr [ebp-0x8c]
        push dword ptr [ebp-0x90]
        push dword ptr [ebp-0x84]
        call dword ptr [0x45b7a8]
        test eax, eax
        je   so_freeclose
        push dword ptr [ebp-0x84]
        call dword ptr [0x45b6c4]
        push dword ptr [ebp-0x94]
        push dword ptr [ebp-0x90]
        push dword ptr [ebp+8]
        call %d
        add  esp, 12
        push dword ptr [ebp-0x90]
        call dword ptr [0x45b68c]
        jmp  so_done
    so_freeclose:
        push dword ptr [ebp-0x90]
        call dword ptr [0x45b68c]
    so_close:
        push dword ptr [ebp-0x84]
        call dword ptr [0x45b6c4]
    so_fallback:
        push dword ptr [ebp+12]
        push dword ptr [ebp+8]
        call %d
        add  esp, 8
    so_done:
        pop  edi
        pop  esi
        pop  ebx
        mov  esp, ebp
        pop  ebp
        ret
    """ % (0x41bfe8, 0x41c012)
    b9 = bytes(ks.asm(sauce_open, SO)[0])

    # ---- web_open: open URLs with the system's default handler, not the WebBrowser INI path ----
    #   0x419c3d  web_launch(engine, url)  cdecl. Reached from Web menu (0x419e47, after the URL
    #   prompt) AND registered with the RIPscrip engine as callback 0x47 (0x40915a) -- the host's
    #   "open this URL" command. Stock: read [setup] WebBrowser (global 0x44f8c8), build
    #   `"<exe>" url`, CreateProcess/WinExec via 0x4199ba, or show "No Web Browser Configured".
    #   Replaced by a jmp to this stub, so the INI key and the Setup field are simply unused.
    #
    #   ShellExecuteA(mainwnd, "open", url, 0, 0, SW_SHOWNORMAL) -- the default browser on Windows,
    #   xdg-open under Wine. shell32 is not imported, so it is resolved per call via LoadLibraryA
    #   (IAT 0x45b680) + GetProcAddress (0x45b72c); stateless because .patch is not writable.
    #   ShellExecute does not guess a scheme the way a browser's address bar does, so input with
    #   no scheme ("www.x.com", "host:8080") gets "http://" prepended in a stack buffer. A scheme
    #   is 2+ letters followed by ':' and a non-digit (so "mailto:", "https:" pass; "host:80" and
    #   "C:\" do not).
    #   On failure: the app's own timed status box 0x418b1a(hwnd, text, 2000 ms) and clear the
    #   "launched from web" flag 0x43da4c, as the stock failure paths do.
    # shell_open(str) cdecl -> ShellExecuteA(mainwnd, "open", str, 0, 0, SW_SHOWNORMAL) result,
    #   or 0 if shell32/ShellExecuteA could not be resolved. Shared by web_open and help_open.
    SH = (SO + len(b9) + 3) & ~3
    shell_open = """
        push ebp
        mov  ebp, esp
        push %d
        call dword ptr [0x45b680]
        test eax, eax
        jz   sh_fail
        push %d
        push eax
        call dword ptr [0x45b72c]
        test eax, eax
        jz   sh_fail
        push 1
        push 0
        push 0
        push dword ptr [ebp+8]
        push %d
        push dword ptr [0x44f55c]
        call eax
        pop  ebp
        ret
    sh_fail:
        xor  eax, eax
        pop  ebp
        ret
    """ % (SHELL32_STR, SHEXEC_STR, OPEN_STR)
    b9b = bytes(ks.asm(shell_open, SH)[0])

    WO = (SH + len(b9b) + 3) & ~3
    web_open = """
        push ebp
        mov  ebp, esp
        sub  esp, 0x410
        push esi
        push edi
        mov  esi, dword ptr [ebp+12]
        test esi, esi
        jz   wo_fail
    wo_trim:
        cmp  byte ptr [esi], 0x20
        jne  wo_trimmed
        inc  esi
        jmp  wo_trim
    wo_trimmed:
        cmp  byte ptr [esi], 0
        je   wo_fail
        mov  edi, esi
    wo_scheme:
        mov  al, byte ptr [edi]
        or   al, 0x20
        cmp  al, 0x61
        jb   wo_scheme_end
        cmp  al, 0x7a
        ja   wo_scheme_end
        inc  edi
        jmp  wo_scheme
    wo_scheme_end:
        mov  eax, edi
        sub  eax, esi
        cmp  eax, 2
        jb   wo_prefix
        cmp  byte ptr [edi], 0x3a
        jne  wo_prefix
        mov  al, byte ptr [edi+1]
        cmp  al, 0x30
        jb   wo_open
        cmp  al, 0x39
        ja   wo_open
    wo_prefix:
        lea  edi, [ebp-0x410]
        mov  dword ptr [edi], 0x70747468
        mov  dword ptr [edi+4], 0x002f2f3a
        add  edi, 7
        mov  ecx, 0x3f0
    wo_copy:
        mov  al, byte ptr [esi]
        mov  byte ptr [edi], al
        test al, al
        jz   wo_copied
        inc  esi
        inc  edi
        dec  ecx
        jnz  wo_copy
        mov  byte ptr [edi], 0
    wo_copied:
        lea  esi, [ebp-0x410]
    wo_open:
        push esi
        call %d
        add  esp, 4
        cmp  eax, 32
        jbe  wo_fail
        mov  eax, 1
        jmp  wo_done
    wo_fail:
        mov  dword ptr [0x43da4c], 0
        push 2000
        push %d
        push dword ptr [0x44f55c]
        call %d
        add  esp, 12
        xor  eax, eax
    wo_done:
        pop  edi
        pop  esi
        mov  esp, ebp
        pop  ebp
        ret
    """ % (SH, WOFAIL_STR, 0x418b1a)
    b10 = bytes(ks.asm(web_open, WO)[0])

    # ---- help_open: every WinHelpA call -> riptel.help.html in the default browser ----
    #   Windows 10/11 ship no WinHelp viewer, so all 51 `call [WinHelpA]` sites (IAT 0x45b8b0:
    #   Help menu, dialog Help/F1 buttons, and the system-menu TGMENU_HELP(n) command @0x406d95
    #   used by the demo screens) are redirected here. Same stdcall(hwnd, file, cmd, data) shape,
    #   so each `ff15 <iat>` becomes `e8 <rel32> 90` and nothing else at the site changes.
    #   The page is _transform/_inner/riptel.help.html, found next to RIPTEL.EXE via
    #   GetModuleFileNameA (0x45b71c) -- the `file` argument (riptel.hlp) is ignored.
    #     HELP_QUIT (2)           -> nothing, return TRUE
    #     HELP_CONTEXT (1) n      -> #ctx-n   (hlp2html.py emits an anchor per |CTXOMAP id;
    #                                         an unknown id just shows Contents)
    #     HELP_KEY/PARTIALKEY (0x101/0x105) "" -> #search;  "word" -> #search?q=word
    #     anything else (contents, index, help-on-help) -> the page, no fragment
    #   Opening a FILE with ShellExecute drops any #fragment (Windows and Wine alike), so when a
    #   fragment is needed this writes riptel.help.goto.html beside the EXE -- a meta-refresh +
    #   location.replace to riptel.help.html<fragment> -- and opens that instead. The app dir is
    #   writable by design (per-user install). If the write fails it opens the page without one.
    #   Frame (kept under one 4 KB page -- no stack probe needed): path @-0x200, fragment @-0x400,
    #   goto path @-0x600, page text @-0xa00, page length @-0xa04, bytes written @-0xa08.
    HO = (WO + len(b10) + 3) & ~3
    help_open = """
        push ebp
        mov  ebp, esp
        sub  esp, 0xa10
        push ebx
        push esi
        push edi
        cmp  dword ptr [ebp+16], 2
        je   ho_ok
        push 0x1f0
        lea  eax, [ebp-0x200]
        push eax
        push 0
        call dword ptr [0x45b71c]
        lea  esi, [ebp-0x200]
        mov  ebx, esi
    ho_scan:
        mov  al, byte ptr [esi]
        test al, al
        jz   ho_scanned
        inc  esi
        cmp  al, 0x5c
        je   ho_sep
        cmp  al, 0x2f
        jne  ho_scan
    ho_sep:
        mov  ebx, esi
        jmp  ho_scan
    ho_scanned:
        mov  edi, ebx
        mov  esi, %d
    ho_name:
        mov  al, byte ptr [esi]
        mov  byte ptr [edi], al
        inc  esi
        inc  edi
        test al, al
        jnz  ho_name

        lea  edi, [ebp-0x400]
        mov  byte ptr [edi], 0
        mov  eax, dword ptr [ebp+16]
        cmp  eax, 1
        jne  ho_notctx
        push dword ptr [ebp+20]
        push %d
        push edi
        call dword ptr [0x45b984]
        add  esp, 12
        jmp  ho_frag_done
    ho_notctx:
        cmp  eax, 0x101
        je   ho_key
        cmp  eax, 0x105
        jne  ho_frag_done
    ho_key:
        mov  esi, %d
    ho_srch:
        mov  al, byte ptr [esi]
        mov  byte ptr [edi], al
        inc  esi
        inc  edi
        test al, al
        jnz  ho_srch
        dec  edi
        mov  esi, dword ptr [ebp+20]
        test esi, esi
        jz   ho_frag_done
        cmp  byte ptr [esi], 0
        je   ho_frag_done
        mov  dword ptr [edi], 0x003d713f
        add  edi, 3
        mov  ecx, 0x60
    ho_enc:
        mov  al, byte ptr [esi]
        test al, al
        jz   ho_enc_end
        inc  esi
        cmp  al, 0x20
        jne  ho_enc_1
        mov  byte ptr [edi], 0x2b
        inc  edi
        jmp  ho_enc_next
    ho_enc_1:
        mov  ah, al
        or   ah, 0x20
        cmp  ah, 0x61
        jb   ho_enc_2
        cmp  ah, 0x7a
        jbe  ho_enc_raw
    ho_enc_2:
        cmp  al, 0x30
        jb   ho_enc_3
        cmp  al, 0x39
        jbe  ho_enc_raw
    ho_enc_3:
        cmp  al, 0x2d
        je   ho_enc_raw
        cmp  al, 0x2e
        je   ho_enc_raw
        cmp  al, 0x5f
        je   ho_enc_raw
        mov  byte ptr [edi], 0x25
        movzx edx, al
        shr  edx, 4
        mov  dl, byte ptr [edx+%d]
        mov  byte ptr [edi+1], dl
        movzx edx, al
        and  edx, 15
        mov  dl, byte ptr [edx+%d]
        mov  byte ptr [edi+2], dl
        add  edi, 3
        jmp  ho_enc_next
    ho_enc_raw:
        mov  byte ptr [edi], al
        inc  edi
    ho_enc_next:
        dec  ecx
        jnz  ho_enc
    ho_enc_end:
        mov  byte ptr [edi], 0
    ho_frag_done:
        lea  esi, [ebp-0x200]
        cmp  byte ptr [ebp-0x400], 0
        je   ho_open

        lea  esi, [ebp-0x200]
        lea  edi, [ebp-0x600]
        mov  ecx, ebx
        sub  ecx, esi
        rep  movsb
        mov  esi, %d
    ho_goto:
        mov  al, byte ptr [esi]
        mov  byte ptr [edi], al
        inc  esi
        inc  edi
        test al, al
        jnz  ho_goto

        lea  eax, [ebp-0x400]
        push eax
        push eax
        push %d
        lea  eax, [ebp-0xa00]
        push eax
        call dword ptr [0x45b984]
        add  esp, 16
        mov  dword ptr [ebp-0xa04], eax

        push 0
        push 0x80
        push 2
        push 0
        push 0
        push 0x40000000
        lea  eax, [ebp-0x600]
        push eax
        call dword ptr [0x45b7ac]
        cmp  eax, -1
        je   ho_nogoto
        mov  ebx, eax
        push 0
        lea  eax, [ebp-0xa08]
        push eax
        push dword ptr [ebp-0xa04]
        lea  eax, [ebp-0xa00]
        push eax
        push ebx
        call dword ptr [0x45b7a0]
        mov  edi, eax
        push ebx
        call dword ptr [0x45b6c4]
        test edi, edi
        jz   ho_nogoto
        lea  esi, [ebp-0x600]
        jmp  ho_open
    ho_nogoto:
        lea  esi, [ebp-0x200]
    ho_open:
        push esi
        call %d
        add  esp, 4
        cmp  eax, 32
        ja   ho_ok
        push 2000
        push %d
        push dword ptr [0x44f55c]
        call %d
        add  esp, 12
        xor  eax, eax
        jmp  ho_done
    ho_ok:
        mov  eax, 1
    ho_done:
        pop  edi
        pop  esi
        pop  ebx
        mov  esp, ebp
        pop  ebp
        ret  16
    """ % (HELPNAME_STR, CTXFMT_STR, SEARCH_STR, HEX_STR, HEX_STR, GOTONAME_STR, REDIR_STR,
           SH, HOFAIL_STR, 0x418b1a)
    b11 = bytes(ks.asm(help_open, HO)[0])

    pad4 = b'\x90' * (ED - (LC + len(b4)))
    pad4b = b'\x90' * (LF - (ED + len(b4b)))
    pad4c = b'\x90' * (BI - (LF + len(b4c)))
    pad5 = b'\x90' * (GPI - (BI + len(b5)))
    pad6 = b'\x90' * (GPS - (GPI + len(b6)))
    pad7 = b'\x90' * (WPS - (GPS + len(b7)))
    pad8 = b'\x90' * (SO - (WPS + len(b8)))
    pad9 = b'\x90' * (SH - (SO + len(b9)))
    pad9b = b'\x90' * (WO - (SH + len(b9b)))
    pad10 = b'\x90' * (HO - (WO + len(b10)))

    code = (b1 + pad1 + b2 + pad2 + b3 + pad3 + b4 + pad4 + b4b + pad4b + b4c + pad4c
            + b5 + pad5 + b6 + pad6 + b7 + pad7 + b8 + pad8 + b9 + pad9 + b9b + pad9b + b10 + pad10 + b11)
    assert len(code) <= 0xF00, "code overruns the string constants at +0xF00"
    # string constants at fixed offsets referenced by create_stub's DPI-aware injection
    blob = code + b'\x00' * (0xF00 - len(code))
    blob += b'user32.dll\x00';           blob += b'\x00' * (0xF20 - len(blob))
    blob += b'SetProcessDPIAware\x00';    blob += b'\x00' * (0xF40 - len(blob))
    blob += b'LoadImageA\x00';            blob += b'\x00' * (0xF60 - len(blob))
    blob += b'SystemParametersInfoA\x00'; blob += b'\x00' * (0xF80 - len(blob))
    blob += b'kernel32.dll\x00';         blob += b'\x00' * (0xFA0 - len(blob))
    blob += b'GetEnvironmentVariableA\x00'; blob += b'\x00' * (0xFC0 - len(blob))
    blob += b'USERPROFILE\x00';          blob += b'\x00' * (0xFE0 - len(blob))
    blob += b'\\Downloads\x00';          blob += b'\x00' * (0x1000 - len(blob))
    blob += b'gdi32.dll\x00';            blob += b'\x00' * (0x1020 - len(blob))
    blob += b'AddFontResourceExA\x00';   blob += b'\x00' * (0x1040 - len(blob))
    blob += b'\\Ripscrip.ttf\x00';       blob += b'\x00' * (0x1060 - len(blob))
    blob += b'shell32.dll\x00';          blob += b'\x00' * (0x1070 - len(blob))
    blob += b'ShellExecuteA\x00';        blob += b'\x00' * (0x1080 - len(blob))
    blob += b'open\x00';                 blob += b'\x00' * (0x1090 - len(blob))
    blob += b'Unable to open this address in your default web browser\x00'
    blob += b'\x00' * (0x1100 - len(blob))
    blob += b'riptel.help.html\x00';     blob += b'\x00' * (0x1120 - len(blob))
    blob += b'riptel.help.goto.html\x00'; blob += b'\x00' * (0x1140 - len(blob))
    blob += b'#ctx-%lu\x00';             blob += b'\x00' * (0x1150 - len(blob))
    blob += b'#search\x00';              blob += b'\x00' * (0x1160 - len(blob))
    blob += b'0123456789ABCDEF\x00';     blob += b'\x00' * (0x1180 - len(blob))
    blob += b'Unable to open the help file in your default web browser\x00'
    blob += b'\x00' * (0x11C0 - len(blob))
    blob += (b'<!doctype html><meta charset="utf-8"><title>RIPtel Help</title>'
             b'<meta http-equiv="refresh" content="0;url=riptel.help.html%s">'
             b'<script>location.replace("riptel.help.html%s")</script>\x00')
    assert len(blob) <= 0x1300, "blob too big for section"
    blob += b'\x00' * (0x1300 - len(blob))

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

    # ---- 6c) Tools popup removed (6b): fix code that finds submenus BY POSITION ----
    #   Menu bar after the cut: File 0, Edit 1, Connect 2, Options 3, Help 4 (was Tools 4,
    #   Help 5). GetSubMenu(0x43e56c bar / 0x43e570 right-click) users:
    #   * Alt+letter popups (0x4078cb..): `T` opened index 4 -- now skip that case outright;
    #     `0x79` (F10) opened Help at 5 -> 4.
    #   * toolbench (0x41ac6b..0x41ad36) appends the user's tools (ids 0x12c0+) to submenu 4 of
    #     both menus. Index 4 is Help now, so use 0x7f: GetSubMenu returns NULL and each block's
    #     own `test eax,eax; je` skips the append. (Tool hotkeys are not menu-driven.)
    #   Index 2 users (Connect / bookmarks, 0x414dc7..) and the right-click GetSubMenu(..,0)
    #   (0x408243) are unaffected.
    patch(T(0x4079c8), bytes([0x75, 0x39]), bytes([0xeb, 0x39]), "Alt+T popup (Tools) -> skip")
    patch(T(0x407a09), bytes([0x6a, 0x05]), bytes([0x6a, 0x04]), "F10 popup Help index 5->4")
    for site in (0x41ac74, 0x41aca5, 0x41acdb, 0x41ad0d):
        patch(T(site), bytes([0x6a, 0x04]), bytes([0x6a, 0x7f]), "toolbench append @0x%x off" % site)

    # web_launch @0x419c3d -> web_open (default browser via ShellExecuteA)
    patch(T(0x419c3d), bytes.fromhex('558bec81ec'),
          b'\xe9' + ((WO - (0x419c3d + 5)) & 0xffffffff).to_bytes(4, 'little'),
          "web_launch -> ShellExecute default")

    # every `call [WinHelpA]` in the ORIGINAL .text -> help_open (TEXT_LO/HI keep the scan out of
    # .patch). 51 sites -- see help_open above.
    sites = []
    i = d.find(b'\xff\x15\xb0\xb8\x45\x00', TEXT_LO, TEXT_HI)
    while i != -1:
        sites.append(i)
        i = d.find(b'\xff\x15\xb0\xb8\x45\x00', i + 6, TEXT_HI)
    assert len(sites) == 51, "expected 51 WinHelpA call sites, found %d" % len(sites)
    for off in sites:
        site = T2V(off)
        d[off:off+6] = b'\xe8' + ((HO - (site + 5)) & 0xffffffff).to_bytes(4, 'little') + b'\x90'
    print("  [ok] %-34s x%d" % ("WinHelpA -> help_open", len(sites)))

    # redirect every LoadCursorA site -> fixed-size cursor wrapper (LC is already a runtime VA)
    for site in (0x41503e, 0x4159aa, 0x416b14, 0x420c0b, 0x420c4e):
        rel = (LC - (site + 5)) & 0xffffffff
        patch(T(site), bytes([0xFF, 0x15, 0x40, 0xB9, 0x45, 0x00]),
              bytes([0xE8]) + rel.to_bytes(4, 'little') + b'\x90',
              "LoadCursorA->%dpx @0x%x" % (CURSOR_PX, site))
    # I: redirect every profile-API call site to the wrappers, so the INIs resolve next to the EXE
    for iat, stub, what in ((0x45b678, GPI, "GetPrivateProfileIntA"),
                            (0x45b694, GPS, "GetPrivateProfileStringA"),
                            (0x45b6a4, WPS, "WritePrivateProfileStringA")):
        old_bytes = b'\xff\x15' + iat.to_bytes(4, 'little')
        n, pos = 0, TEXT_LO
        while True:
            pos = bytes(d).find(old_bytes, pos, TEXT_HI)
            if pos < 0:
                break
            rel = (stub - (T2V(pos) + 5)) & 0xffffffff
            d[pos:pos+6] = b'\xe8' + rel.to_bytes(4, 'little') + b'\x90'
            n += 1
            pos += 6
        assert n, "no call sites found for %s" % what
        print("  [ok] %-28s -> ini wrapper @0x%x  (%d call sites)" % (what, stub, n))

    #   ...and one call site does NOT use `call dword ptr [iat]`: the Tools-config writer caches
    #   the function pointer once (`mov esi, [0x45b6a4]` @0x419f97) and then does `call esi` for
    #   every key of all ten [toolN] sections. The byte-pattern scan above cannot see it, so it is
    #   handled explicitly here: load the wrapper's address as an immediate instead. Without this
    #   the tools config alone still went to %WINDIR% (found by diffing the prefix after a run --
    #   a stray %WINDIR%\RIPtel.ini containing only [tool0]..[tool9]).
    #   `mov esi, [mem]` (8b 35 imm32) is 6 bytes; `mov esi, imm32` (be imm32) is 5, so pad 1 NOP.
    patch(T(0x419f97), b'\x8b\x35' + (0x45b6a4).to_bytes(4, 'little'),
          b'\xbe' + WPS.to_bytes(4, 'little') + b'\x90',
          "tools WritePrivateProfile ptr")

    # ---- default [setup] Path / DownloadDir / UploadDir when the key is absent -------------
    #   These are plain `push <ptr>` lpDefault arguments, so repointing them at the runtime
    #   buffers is a 4-byte immediate swap each. Stock values are 1997 relics:
    #       Path        "C:\\RIPSCRIP"  -> <dir of RIPTEL.EXE>
    #       DownloadDir "RECEIVE"       -> %USERPROFILE%\\Downloads
    #       UploadDir   "SEND"          -> %USERPROFILE%\\Downloads
    #   Path @0x408de6 is the lpDefault of the GetPrivateProfileStringA at 0x408df0 ("setup",
    #   "Path", ..., "RIPTEL.INI"). DownloadDir/UploadDir @0x40dc35/0x40dc4e are the lpDefault
    #   args of the read helper 0x40da3a(key, buf, default, size), which forwards to the same API.
    #   Only the READ sites are touched: 0x40dd9d/0x40de43 are the writer (0x40da5e) and 0x40e912
    #   is settings-table registration (0x40eb63) -- repointing those would corrupt saved values.
    #   Without Path the app cannot locate MESSAGES.HLP, ICONS/ or FONTS/ and dies at startup with
    #   "Can't open help file MESSAGES.HLP" -- which is exactly what a fresh install with no INI
    #   used to do.
    for site, oldptr, newptr, what in (
            (0x408de1, 0x43f34c, EXEDIR_BUF, "Path default -> exe dir"),
            (0x40dc35, 0x448ce8, DLDIR_BUF,  "DownloadDir default -> Downloads"),
            (0x40dc4e, 0x448cd4, DLDIR_BUF,  "UploadDir default -> Downloads")):
        patch(T(site), b'\x68' + oldptr.to_bytes(4, 'little'),
              b'\x68' + newptr.to_bytes(4, 'little'), what)

    # Route the single File > Open > RIPscrip file call through sauce_open. Only this site: the
    # wire path uses RIP_ProcessBuffer, and RIPscrip `$>FILE$` includes never leave the DLL, so
    # SAUCE stripping cannot leak into either.
    patch(T(0x4061a4),
          b'\xe8' + struct.pack('<i', 0x41c012 - (0x4061a4 + 5)),
          b'\xe8' + struct.pack('<i', SO - (0x4061a4 + 5)),
          "open-RIP: ProcessFile -> sauce_open")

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

    # ---- 6b) menu + accelerator removals (RT_MENU / RT_ACCELERATOR in .rsrc) ----
    #   Two menus carry the same submenus: the menu bar (named) and id 1, whose single "&Menus"
    #   popup nests File/Edit/Connect/Options/Tools/Help again (the right-click menu).
    #   Standard MENU template: 4-byte header; items are WORD flags, WORD id unless MF_POPUP
    #   (0x10), WSTR text; a popup's children follow it and its last child carries MF_END (0x80).
    #   An item is removed by cutting its bytes (with all children for a popup), shifting the rest
    #   of the template down, zeroing the tail and reducing the data entry's Size. Neither removed
    #   item is last at its level, so no MF_END has to move (asserted).
    #
    #   * Help > "How to use help" (id 16): WinHelp's HELP_HELPONHELP (@0x407cf8). With help a
    #     web page (help_open) it only reopened Contents.
    #   * the whole Tools popup: DOS Prompt, File Manager, Notepad, Write, Web Browser, FTP client,
    #     Toolbench (editor). They launched 1997-era programs by fixed name or by INI path
    #     ([setup] WebBrowser/FtpClient), most of which no longer exist; users launch what they
    #     want themselves. Positional fallout is handled in 6c below.
    def menu_items(o, end):
        """Yield (start, stop, flags, id, text) for each item at one level, from o to end;
        stop includes a popup's children."""
        q = o
        while q < end:
            start = q
            fl = struct.unpack('<H', d[q:q+2])[0]; q += 2
            mid = None
            if not fl & 0x10:
                mid = struct.unpack('<H', d[q:q+2])[0]; q += 2
            e = q
            while d[e:e+2] != b'\0\0':
                e += 2
            text = d[q:e].decode('utf-16-le'); q = e + 2
            kids = q
            if fl & 0x10:
                q = skip_children(q)
            yield start, q, fl, mid, text, kids
            if fl & 0x80:
                return
    def skip_children(q):
        for _, stop, _, _, _, _ in menu_items(q, 1 << 30):
            q = stop
        return q
    def find_item(o, end, pred):
        for start, stop, fl, mid, text, kids in menu_items(o, end):
            if pred(fl, mid, text):
                return start, stop, fl
            if fl & 0x10:
                hit = find_item(kids, stop, pred)
                if hit:
                    return hit
        return None
    def resources(rtype):
        for name, ptr in dirnode(0):
            if name == rtype and (ptr & 0x80000000):
                for n2, p2 in dirnode(ptr & 0x7fffffff):
                    for n3, p3 in dirnode(p2 & 0x7fffffff):
                        de = rsrc_raw + (p3 & 0x7fffffff)
                        drva, dsize = struct.unpack('<II', d[de:de+8])
                        yield de, rva2off(drva), dsize
    def cut(de, o, dsize, start, stop):
        n = stop - start
        d[start:o+dsize-n] = d[stop:o+dsize]
        d[o+dsize-n:o+dsize] = b'\0' * n
        struct.pack_into('<I', d, de + 4, dsize - n)
    MENU_CUTS = (
        ("Help > How to use help", lambda fl, mid, t: t == '&How to use help' and mid == 16),
        ("Tools menu",             lambda fl, mid, t: t == '&Tools' and fl & 0x10),
    )
    for label, pred in MENU_CUTS:
        removed = 0
        for de, o, dsize in resources(4):
            hit = find_item(o + 4, o + dsize, pred)
            if hit:
                start, stop, fl = hit
                assert not fl & 0x80, "%s is last at its level -- MF_END fixup needed" % label
                cut(de, o, dsize, start, stop)
                removed += 1
        assert removed == 2, "expected %s in 2 menus, removed %d" % (label, removed)
        print("  [ok] %-34s removed from %d menus" % (label, removed))

    #   Accelerators for the removed Tools commands, or they would survive as hidden shortcuts:
    #   Alt-J DOS Prompt (20), Alt-W Web Browser (21), Alt-N FTP client (40001),
    #   Alt-F9 Toolbench (40010). ACCEL = WORD fVirt, key, cmd, pad; the last entry has fVirt
    #   bit 0x80, which is re-set on the new last entry after the cut.
    TOOLS_CMDS = {20, 21, 40001, 40010}
    dropped = 0
    for de, o, dsize in resources(9):
        ents = [list(struct.unpack('<HHHH', d[o+8*i:o+8*i+8])) for i in range(dsize // 8)]
        keep = [e for e in ents if e[2] not in TOOLS_CMDS]
        if len(keep) == len(ents):
            continue
        dropped += len(ents) - len(keep)
        for e in keep:
            e[0] &= ~0x80
        keep[-1][0] |= 0x80
        blob_ = b''.join(struct.pack('<HHHH', *e) for e in keep)
        d[o:o+dsize] = blob_ + b'\0' * (dsize - len(blob_))
        struct.pack_into('<I', d, de + 4, len(blob_))
    assert dropped == 4, "expected 4 Tools accelerators, dropped %d" % dropped
    print("  [ok] %-34s x%d" % ("Tools accelerators removed", dropped))

    open(dst, 'wb').write(d)
    print("done ->", dst)

if __name__ == '__main__':
    build(sys.argv[1], sys.argv[2])
