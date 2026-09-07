#!/usr/bin/env python3
"""Compare the 0xA0-0xAF mapping of two shipped .RFF families, side by side.

All painting is RIPscrip over telnet: RIP_EXTENDED_FONT_STYLE (!|y) once per font (two
style changes total -- the engine raises "Graphics style has been locked too many times"
if you cycle it much beyond four), then RIP_TEXT_XY (!|@) per line.

  tnrff2.py <port> <FontA> <FontB> [startbyte-hex] [size]
"""
import socket, sys, time
PORT = int(sys.argv[1]); FA, FB = sys.argv[2], sys.argv[3]
LO = int(sys.argv[4], 16) if len(sys.argv) > 4 else 0xa0
SIZE = sys.argv[5] if len(sys.argv) > 5 else '0K'
SOH = b'\x01'; MEGA = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ'
def mega(v, w=2):
    s = ''
    for _ in range(w): s = MEGA[v % 36] + s; v //= 36
    return s
def send(c, *cmds):
    b = b''
    for x in cmds: b += SOH + b'|' + (x.encode() if isinstance(x, str) else x) + b'\r\n'
    c.sendall(b)
def ystyle(size, name):
    return 'y' + '00' + '0000' + size + '00' + '000000' + '1a1a' + '000000' + name
s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(('127.0.0.1', PORT)); s.listen(1); print('listening', PORT, flush=True)
c, _ = s.accept(); print('connected', flush=True)
c.sendall(bytes([255, 251, 1, 255, 251, 3])); time.sleep(12)
c.setblocking(False)
try: c.recv(8192)
except Exception: pass
c.setblocking(True)
send(c, '*'); time.sleep(1.0)
send(c, 'J10', 'n2000', 'M08', 'fZKQO'); time.sleep(0.5)
send(c, 'c0F')
for font, x in ((FA, 14), (FB, 300)):
    send(c, ystyle(SIZE, font)); time.sleep(0.3)
    y = 30
    send(c, b'@' + mega(x).encode() + mega(y).encode() + font.encode())
    y += 46
    for b in range(LO, LO + 16):
        send(c, b'@' + mega(x).encode() + mega(y).encode()
                + ('%02X ' % b).encode('latin1') + bytes([b]))
        y += 42
        time.sleep(0.12)
print('drawn', flush=True); time.sleep(90)
