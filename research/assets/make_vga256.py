#!/usr/bin/env python3
"""Build VGA256.BMP - a 1280x900 8-bpp image whose palette IS the engine's own default 256.

Every other paletted test image here carries a palette unlike the engine's (adaptive, or the
web-safe cube), so a nearest-colour remap always had something to do and the two candidate
mechanisms could not be told apart:

  (a) the loader matches each pixel's RGB into the active palette, or
  (b) the loader passes the file's palette indices through untouched

With a file whose palette equals the engine's, (a) and (b) are indistinguishable at load - both
give a pixel-exact render. They come apart the moment the palette is CHANGED and the file is
reloaded:

  under (a) a pixel whose colour was entry 40 re-matches to the nearest colour still present,
            which after greying entries 0-63 is some other colour, NOT grey
  under (b) that pixel is index 40, and index 40 is now grey

Layout: a 16x16 grid, cell i filled with palette index i, so each cell's position identifies
which entry it is testing. 1280x900 so it lands 1:1 in a 900-px-tall destination with no
resampling to confuse the comparison.

The palette comes from research/assets/riptel_default_palette.json, read off the live client
by drawing one RIP bar per index (primitives resolve against the palette at draw time).

Usage: make_vga256.py [outdir]      (default: ./imgtests beside this script)
"""
import json
import os
import struct
import sys

from PIL import Image

W, H, N = 1280, 900, 16
HERE = os.path.dirname(os.path.abspath(__file__))
pal = json.load(open(os.path.join(HERE, 'riptel_default_palette.json')))
assert len(pal) == 256

out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, 'imgtests')
os.makedirs(out, exist_ok=True)

im = Image.new('P', (W, H))
im.putpalette([c for e in pal for c in e])
px = im.load()
for y in range(H):
    r = y * N // H
    for x in range(W):
        px[x, y] = r * N + (x * N // W)
p = os.path.join(out, 'VGA256.BMP')
im.save(p)
print("  %-12s %dx%d  %d bytes  8 bpp, palette = engine default"
      % ('VGA256.BMP', W, H, os.path.getsize(p)))

# Verify the colour table we just wrote really is the engine palette, byte for byte.
d = open(p, 'rb').read()
off = struct.unpack_from('<I', d, 10)[0]
tbl = [(d[54 + i * 4 + 2], d[54 + i * 4 + 1], d[54 + i * 4]) for i in range(256)]
bad = [i for i in range(256) if tbl[i] != tuple(pal[i])]
print("  colour-table mismatches vs engine default: %d" % len(bad))
print("  duplicate colours in the engine palette: %d entries share a colour with another"
      % (256 - len(set(map(tuple, pal)))))
print("  pixel-data offset %d" % off)
