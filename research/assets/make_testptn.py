#!/usr/bin/env python3
"""Regenerate TESTPTN.BMP - the 256-colour palette test pattern.

256x256, 8 bpp, a 16x16 grid of 16x16 blocks; block index = row*16 + col, so every one of
the 256 palette entries appears exactly once and its position identifies its index.

The embedded palette is deliberately two-part so it is obvious at a glance whether a viewer
is honouring the file's own palette or remapping it:
  entries 0-15   the classic EGA-ish 16 (black, blue, green, ... white) - the top row
  entries 16-255 a full-saturation rainbow ramp - everything below

Needs Pillow.  Usage:  make_testptn.py [outfile]   (default TESTPTN.BMP beside this script)
"""
import colorsys, os, sys
from PIL import Image

N, CELL = 16, 16
EGA16 = [(0, 0, 0), (0, 0, 170), (0, 170, 0), (0, 170, 170),
         (170, 0, 0), (170, 0, 170), (170, 85, 0), (170, 170, 170),
         (85, 85, 85), (85, 85, 255), (85, 255, 85), (85, 255, 255),
         (255, 85, 85), (255, 85, 255), (255, 255, 85), (255, 255, 255)]

out = sys.argv[1] if len(sys.argv) > 1 else \
    os.path.join(os.path.dirname(os.path.abspath(__file__)), 'TESTPTN.BMP')

im = Image.new('P', (N * CELL, N * CELL))
pal = []
for i in range(256):
    if i < 16:
        pal += list(EGA16[i])
    else:
        r, g, b = colorsys.hsv_to_rgb((i - 16) / 240.0, 1.0, 1.0)
        pal += [int(r * 255), int(g * 255), int(b * 255)]
im.putpalette(pal)

px = im.load()
for idx in range(256):
    cx, cy = (idx % N) * CELL, (idx // N) * CELL
    for y in range(cy, cy + CELL):
        for x in range(cx, cx + CELL):
            px[x, y] = idx

im.save(out)
print("wrote %s (%d bytes)" % (out, os.path.getsize(out)))
