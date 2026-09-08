#!/usr/bin/env python3
"""Insert a RIPscrip delay after every command line of a .RIP file.

Some 1990s animations were paced by how slowly the hardware drew, not by any timing of their
own, so on a modern client they finish instantly. `$D(n)$` delays n/60 s (so n=4 is ~67 ms);
it is a text-variable command, emitted as its own line: `!|1<ESC>0000$D(n)$`.

Two structural things this has to respect:
  * **Line continuations.** A line ending in `\\` continues onto the next, so a delay may only be
    inserted after the LAST physical line of a logical command line -- putting one in the middle
    would split a command (and can split a text argument mid-word).
  * **SAUCE.** If the file carries a SAUCE record it is preserved (it holds the artist credit),
    with its FileSize field corrected to the new content length. The comment block, if any, is
    kept intact.

Usage: ripdelay.py <in.rip> <out.rip> [frames]
"""
import struct, sys

src, dst = sys.argv[1], sys.argv[2]
FRAMES = int(sys.argv[3]) if len(sys.argv) > 3 else 4
ESC = b'\x1b'
DELAY = b'!|1' + ESC + b'0000$D(' + str(FRAMES).encode() + b')$'

raw = open(src, 'rb').read()

# --- split off SAUCE (see research/reverse-engineering.md, "SAUCE and why the scope is what it is")
tail = b''
body = raw
if len(raw) >= 128 and raw[-128:-123] == b'SAUCE' and raw[-128:-121][5:7] == b'00':
    cut = len(raw) - 128
    comments = raw[-128:][104]
    if comments:
        cut -= 5 + comments * 64
    if cut > 0 and raw[cut - 1] == 0x1a:
        cut -= 1
    body, tail = raw[:cut], raw[cut:]

lines = body.split(b'\r\n')
out, inserted, logical = [], 0, 0
i = 0
while i < len(lines):
    line = lines[i]
    out.append(line)
    # walk to the end of this logical line
    while line.endswith(b'\\') and i + 1 < len(lines):
        i += 1
        line = lines[i]
        out.append(line)
    stripped = line.strip()
    # a command line, but not a comment (!|!) and not the empty trailing line
    if stripped.startswith(b'!|') or (stripped and not stripped.startswith(b'!|!')
                                      and out[-1] is not line):
        pass
    if stripped and not stripped.startswith(b'!|!'):
        out.append(DELAY)
        inserted += 1
    if stripped:
        logical += 1
    i += 1

new_body = b'\r\n'.join(out)

if tail:
    rec = bytearray(tail[-128:])
    old = struct.unpack('<I', rec[90:94])[0]
    rec[90:94] = struct.pack('<I', len(new_body))
    tail = tail[:-128] + bytes(rec)
    print("  SAUCE preserved; FileSize %d -> %d" % (old, len(new_body)))

open(dst, 'wb').write(new_body + tail)
print("  %s -> %s" % (src, dst))
print("  %d logical command lines, %d delays of $D(%d)$ inserted (~%.2f s added)"
      % (logical, inserted, FRAMES, inserted * FRAMES / 60.0))
print("  %d B -> %d B" % (len(raw), len(new_body) + len(tail)))
