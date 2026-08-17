#!/usr/bin/env python3
"""Palette behaviour, watchable live + captured.

Patterns
  1.54 mode : 16 filled 5x5 boxes in a row (RIP_BAR), pure 1.x - no M/J/n/f prologue,
              default base math 36, 640x350 world.
  3.0  mode : 256 vertical lines side by side, 100 px tall (RIP_LINE), full prologue.

Each palette test runs in two halves, because that is the whole question:
  (a) change the palette and DO NOT redraw  -> does existing content recolour? (1.x hardware
      palette behaviour: yes.  Draw-time resolution: no.)
  (b) redraw the same pattern               -> does new drawing pick up the new palette?

The replacement palettes are deliberately NOT the default EGA/VGA sets or orders.

Uses the SOH (0x01) introducer, valid anywhere in the stream, so no line-framing rules apply.
Usage: tnpal2.py <port> <outdir>
"""
import socket, sys, os, time, subprocess

PORT = int(sys.argv[1]); OUT = sys.argv[2]
os.makedirs(OUT, exist_ok=True)
SHOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'shot.sh')
SOH = b'\x01'
MEGA = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ'
ULTRA = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz#&'

def mega(v, w=2):
    s = ''
    for _ in range(w): s = MEGA[v % 36] + s; v //= 36
    return s

def ultra(v, w=4):
    s = ''
    for _ in range(w): s = ULTRA[v % 64] + s; v //= 64
    return s

def rgb(r, g, b): return ultra((r << 16) | (g << 8) | b)

def send(c, *cmds):
    buf = b''
    for cmd in cmds:
        buf += SOH + b'|' + (cmd.encode() if isinstance(cmd, str) else cmd) + b'\r\n'
    c.sendall(buf)

def shot(name):
    time.sleep(0.9)
    subprocess.run([SHOT, os.path.join(OUT, name + '.png')], capture_output=True)
    print("      [shot %s]" % name, flush=True)

# ---------------------------------------------------------------- patterns
def pat_154(c):
    """16 filled 5x5 boxes in a row, adjacent. Pure 1.54: no prologue at all."""
    cmds = []
    for i in range(16):
        x0 = 50 + i * 5
        cmds += ['c%s' % mega(i, 2),
                 'S01%s' % mega(i, 2),
                 'B%s%s%s%s' % (mega(x0, 2), mega(50, 2), mega(x0 + 4, 2), mega(54, 2))]
    send(c, *cmds)

def pat_30(c):
    """256 vertical lines, side by side, 100 px tall, in the 1280x960 world."""
    send(c, 'J10', 'n2000', 'M08', 'fZKQO')
    cmds = []
    for i in range(256):
        x = 200 + i
        cmds += ['c%s' % mega(i, 2),
                 'L%s%s%s%s' % (mega(x, 2), mega(300, 2), mega(x, 2), mega(400, 2))]
    send(c, *cmds)

def bmp(c):
    send(c, 'J10', 'n2000', 'M08', 'fZKQO')
    send(c, '1b%s%s%s%s0000000000TESTPTN.BMP' %
         (mega(400, 2), mega(500, 2), mega(912, 2), mega(884, 2)))

# ------------------------------------------------------- non-default palettes
# 16-colour Desktop Palette: reversed brightness order, nothing like the default
PAL16_WEIRD = [63, 62, 61, 60, 59, 58, 57, 56, 20, 7, 5, 4, 3, 2, 1, 0]

def set_pal16(c, vals):
    send(c, 'Q' + ''.join(mega(v, 2) for v in vals))

def set_pal256_bands(c):
    """0-84 red ramp, 85-169 green ramp, 170-255 blue ramp - obviously not the VGA default.
    Sent in 32-entry chunks (BLUEFADE.FN's shape); HLP caps a command at 256 entries."""
    cols = []
    for i in range(256):
        if i < 85:    cols.append(rgb(min(255, i * 3), 0, 0))
        elif i < 170: cols.append(rgb(0, min(255, (i - 85) * 3), 0))
        else:         cols.append(rgb(0, 0, min(255, (i - 170) * 3)))
    for start in range(0, 256, 32):
        send(c, 'D%s%s8%s' % (mega(32, 2), mega(start, 2), ''.join(cols[start:start + 32])))
        time.sleep(0.15)

# ---------------------------------------------------------------- run
s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(('127.0.0.1', PORT)); s.listen(1)
print("listening", PORT, flush=True)
c, a = s.accept()
c.sendall(bytes([255, 251, 1, 255, 251, 3]))
time.sleep(14)
c.setblocking(False)
try: c.recv(8192)
except Exception: pass
c.setblocking(True)

def banner(t):
    print("\n=== %s" % t, flush=True)

banner("TEST 1 - 1.54 mode, 16 boxes 5x5, Desktop Palette (!|Q)")
send(c, '*'); time.sleep(1.0)
pat_154(c); time.sleep(1.0); shot('t1_a_drawn')
print("   -> palette change (no redraw)", flush=True)
set_pal16(c, PAL16_WEIRD); time.sleep(2.0); shot('t1_b_pal_changed_norepaint')
print("   -> redraw same pattern", flush=True)
pat_154(c); time.sleep(2.0); shot('t1_c_redrawn')

banner("TEST 2 - 3.0 mode, 256 lines 100px, Drawing Palette (!|D)")
send(c, '*'); time.sleep(1.0)
pat_30(c); time.sleep(1.0); shot('t2_a_drawn')
print("   -> palette change (no redraw)", flush=True)
set_pal256_bands(c); time.sleep(2.0); shot('t2_b_pal_changed_norepaint')
print("   -> redraw same pattern", flush=True)
pat_30(c); time.sleep(2.0); shot('t2_c_redrawn')

banner("TEST 3 - BMP under 1.54 Desktop Palette change (!|Q)")
send(c, '*'); time.sleep(1.0)
bmp(c); time.sleep(2.0); shot('t3_a_bmp')
set_pal16(c, PAL16_WEIRD); time.sleep(2.0); shot('t3_b_bmp_after_Q')

banner("TEST 4 - BMP under 3.0 Drawing Palette change (!|D)")
send(c, '*'); time.sleep(1.0)
bmp(c); time.sleep(2.0); shot('t4_a_bmp')
set_pal256_bands(c); time.sleep(2.0); shot('t4_b_bmp_after_D')
print("   -> reload the BMP with the changed palette in force", flush=True)
bmp(c); time.sleep(2.0); shot('t4_c_bmp_reloaded')

banner("TEST 5 - cross-mode: 1.54 pattern, then a 3.0 !|D on entries 0-15")
send(c, '*'); time.sleep(1.0)
pat_154(c); time.sleep(1.5); shot('t5_a_154_drawn')
send(c, 'D%s%s8%s' % (mega(16, 2), mega(0, 2),
                      ''.join(rgb(255, 0, 255) for _ in range(16))))
time.sleep(2.0); shot('t5_b_after_D')
pat_154(c); time.sleep(2.0); shot('t5_c_redrawn')

print("\ndone", flush=True)
time.sleep(2)
