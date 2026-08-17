#!/usr/bin/env python3
"""Generate the image-loading test set (BMP / JPG / PNG) used by research/image-loading.md.

Every file carries the same pattern so the same features can be compared across formats,
colour depths and scale factors:

  * 4 px white outer border          - clipping / off-by-one at the destination rectangle
  * 60 px corner blocks R/G/B/Y      - orientation, and which corner gets truncated
  * corner-to-corner diagonals       - aspect ratio (a stretched image bends them off-corner)
  * 64 px grid                       - resampling quality, and moire under nearest-neighbour
  * 16 EGA bars along the bottom     - palette mapping (see research/color-palettes.md)
  * a 1 px checkerboard block        - the classic downscale-aliasing tell
  * a smooth RGB ramp                - banding / dithering at low colour depth
  * the label, in large text         - identifies which file is on screen in a screenshot

Usage:  make_imgtests.py [outdir]     (default: ./imgtests beside this script)
Needs Pillow.
"""
import os
import sys

from PIL import Image, ImageDraw, ImageFont

EGA16 = [(0, 0, 0), (0, 0, 170), (0, 170, 0), (0, 170, 170),
         (170, 0, 0), (170, 0, 170), (170, 85, 0), (170, 170, 170),
         (85, 85, 85), (85, 85, 255), (85, 255, 85), (85, 255, 255),
         (255, 85, 85), (255, 85, 255), (255, 255, 85), (255, 255, 255)]


def big_text(txt, scale):
    """PIL's built-in font is 6x11; render small and blow it up so it survives any downscale."""
    f = ImageFont.load_default()
    tmp = Image.new('RGB', (len(txt) * 7 + 4, 14), (0, 0, 0))
    ImageDraw.Draw(tmp).text((2, 1), txt, font=f, fill=(255, 255, 255))
    return tmp.resize((tmp.width * scale, tmp.height * scale), Image.NEAREST)


def pattern(w, h, label):
    im = Image.new('RGB', (w, h), (40, 40, 48))
    d = ImageDraw.Draw(im)

    for x in range(0, w, 64):
        d.line([(x, 0), (x, h)], fill=(90, 90, 100))
    for y in range(0, h, 64):
        d.line([(0, y), (w, y)], fill=(90, 90, 100))

    d.line([(0, 0), (w - 1, h - 1)], fill=(255, 255, 255), width=2)
    d.line([(w - 1, 0), (0, h - 1)], fill=(255, 255, 255), width=2)

    c = 60
    d.rectangle([0, 0, c, c], fill=(255, 0, 0))
    d.rectangle([w - 1 - c, 0, w - 1, c], fill=(0, 255, 0))
    d.rectangle([0, h - 1 - c, c, h - 1], fill=(0, 0, 255))
    d.rectangle([w - 1 - c, h - 1 - c, w - 1, h - 1], fill=(255, 255, 0))

    # 16 EGA bars, bottom edge, inside the border
    bh = max(18, h // 16)
    bw = (w - 16) // 16
    for i, col in enumerate(EGA16):
        x0 = 8 + i * bw
        d.rectangle([x0, h - 8 - bh, x0 + bw - 2, h - 9], fill=col)

    # smooth ramp above the bars - shows banding / dithering
    rh = max(14, h // 24)
    ry = h - 12 - bh - rh
    for x in range(8, w - 8):
        t = (x - 8) / float(w - 17)
        d.line([(x, ry), (x, ry + rh)], fill=(int(255 * t), int(255 * (1 - t)), 128))

    # 1 px checkerboard - aliasing tell
    px = im.load()
    cx, cy, cs = w // 2 - 64, h // 2 + 70, 96
    for y in range(cy, min(cy + cs, h)):
        for x in range(cx, min(cx + cs * 2, w)):
            px[x, y] = (255, 255, 255) if (x + y) & 1 else (0, 0, 0)

    d.rectangle([0, 0, w - 1, h - 1], outline=(255, 255, 255), width=4)

    t = big_text("%s  %dx%d" % (label, w, h), max(2, w // 220))
    im.paste(t, ((w - t.width) // 2, h // 2 - 110))
    return im


def save_bmp4(im, path):
    """Pillow writes mode-P BMPs at 8 bpp regardless of palette size, so emit real 4 bpp
    (BITMAPINFOHEADER, BI_RGB, 16-entry colour table, bottom-up, 4-byte-aligned rows) by hand -
    that packing is what a 1997 loader would actually have been fed for a '16-colour BMP'."""
    import struct
    w, h = im.size
    pal = im.getpalette()[:48] + [0] * 48
    rowb = (w + 1) // 2
    stride = (rowb + 3) & ~3
    px = im.load()
    rows = []
    for y in range(h - 1, -1, -1):
        r = bytearray(stride)
        for x in range(w):
            v = px[x, y] & 0xF
            if x & 1:
                r[x >> 1] |= v
            else:
                r[x >> 1] = v << 4
        rows.append(bytes(r))
    bits = b''.join(rows)
    tbl = b''.join(struct.pack('<4B', pal[i * 3 + 2], pal[i * 3 + 1], pal[i * 3], 0)
                   for i in range(16))
    off = 14 + 40 + len(tbl)
    hdr = struct.pack('<2sIHHI', b'BM', off + len(bits), 0, 0, off) + \
        struct.pack('<IiiHHIIiiII', 40, w, h, 1, 4, 0, len(bits), 2835, 2835, 16, 16)
    open(path, 'wb').write(hdr + tbl + bits)
    print("  %-14s %5d x %-5d %8d bytes  P (4 bpp)"
          % (os.path.basename(path), w, h, os.path.getsize(path)))


def save(im, path, **kw):
    im.save(path, **kw)
    print("  %-14s %5d x %-5d %8d bytes  %s"
          % (os.path.basename(path), im.width, im.height,
             os.path.getsize(path), im.mode))


out = sys.argv[1] if len(sys.argv) > 1 else \
    os.path.join(os.path.dirname(os.path.abspath(__file__)), 'imgtests')
os.makedirs(out, exist_ok=True)
p = lambda n: os.path.join(out, n)

# --- 640x480: the world-frame / stage matrix -------------------------------------
a = pattern(640, 480, "STAGE")
save(a, p('S640480.JPG'), quality=90)
save(a, p('S640480.PNG'))
save(a.convert('P', palette=Image.ADAPTIVE, colors=256), p('S640480.BMP'))

# --- 1280x900: format + colour-depth matrix --------------------------------------
b = pattern(1280, 900, "WIDE")
save(b, p('B1280T.BMP'))                                             # 24 bpp
save(b.convert('P', palette=Image.ADAPTIVE, colors=256), p('B1280C.BMP'))
save_bmp4(b.convert('P', palette=Image.ADAPTIVE, colors=16), p('B1280E.BMP'))
save(b, p('J1280H.JPG'), quality=95, subsampling=0)                  # 4:4:4, high fidelity
save(b, p('J1280L.JPG'), quality=15, subsampling=2)                  # 4:2:0, low fidelity

# --- oversized: larger than the 1280x960 canvas ----------------------------------
g = pattern(1920, 1440, "BIG")
save(g, p('BIG.JPG'), quality=90)
save(g, p('BIG.BMP'))

# --- palette-index probe: 256 cells, cell i uses palette index i ------------------
# Entries are the 6x6x6 web-safe cube plus 40 greys, so every one is far from its
# neighbours - a rendered cell that does not match its own entry exactly was remapped.
ipal = []
for i in range(216):
    ipal += [(i // 36) * 51, ((i // 6) % 6) * 51, (i % 6) * 51]
for i in range(40):
    v = 6 + i * 6
    ipal += [v, v, v]
idx = Image.new('P', (512, 512))
idx.putpalette([c for c in ipal])
ip = idx.load()
for i in range(256):
    cx, cy = (i % 16) * 32, (i // 16) * 32
    for y in range(cy, cy + 32):
        for x in range(cx, cx + 32):
            ip[x, y] = i
save(idx, p('IDX256.BMP'))

# --- JPEG variants that historically break old decoders --------------------------
save(a, p('JPROG.JPG'), quality=90, progressive=True)
save(a.convert('L').convert('RGB'), p('JGRAY.JPG'), quality=90)      # GrayPEG-ish
Image.open(p('S640480.PNG')).convert('L').save(p('JGRAY8.JPG'), quality=90)  # true 1-channel

print("\nwrote %d files to %s" % (len(os.listdir(out)), out))
