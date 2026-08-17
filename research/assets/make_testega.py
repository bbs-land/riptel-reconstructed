#!/usr/bin/env python3
"""Regenerate TESTEGA.BMP - a 16-colour BMP whose palette is EXACTLY the RIP default 16.

Point of this file (vs TESTPTN.BMP, which carries its own rainbow palette): every colour in
it coincides with a live RIP Desktop Palette entry. If the engine keeps such an image
palette-indexed, a !|Q / !|a palette change should recolour it. If it resolves to RGB at load
time, it will not. TESTPTN.BMP cannot answer that, because none of its colours are palette
entries in the first place.

RGB values are the ones the running engine actually reports for entries 0-15 (sampled off
screen), not the EGA nominal values.

Needs Pillow.  Usage: make_testega.py [outfile]
"""
import os, sys
from PIL import Image

RIP16 = [(0x00,0x00,0x00),(0x00,0x00,0xA8),(0x00,0xA8,0x00),(0x00,0xA8,0xA8),
         (0xA8,0x00,0x00),(0xA8,0x00,0xA8),(0xA8,0x54,0x00),(0xA8,0xA8,0xA8),
         (0x54,0x54,0x54),(0x54,0x54,0xFF),(0x54,0xFF,0x54),(0x54,0xFF,0xFF),
         (0xFF,0x54,0x54),(0xFF,0x54,0xFF),(0xFF,0xFF,0x54),(0xFF,0xFF,0xFF)]
CELL_W, CELL_H = 20, 80
out = sys.argv[1] if len(sys.argv) > 1 else \
    os.path.join(os.path.dirname(os.path.abspath(__file__)), 'TESTEGA.BMP')

im = Image.new('P', (CELL_W*16, CELL_H))
pal = []
for i in range(256):
    pal += list(RIP16[i]) if i < 16 else [0, 0, 0]
im.putpalette(pal)
px = im.load()
for i in range(16):
    for y in range(CELL_H):
        for x in range(i*CELL_W, (i+1)*CELL_W):
            px[x, y] = i
im.save(out)
print("wrote %s (%d bytes)" % (out, os.path.getsize(out)))
