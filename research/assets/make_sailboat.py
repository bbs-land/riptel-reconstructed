#!/usr/bin/env python3
"""Generate a photographic test scene: a sailboat with a brightly striped sail on a sunny sea.

The synthetic pattern in make_imgtests.py is made of flat colour fields, which is the easy
case for a palette quantiser. This one is deliberately the hard case, and the hard case is
what photographic content actually looks like:

  * a wide smooth sky gradient plus sun glow     - shows banding under quantisation
  * thousands of closely-spaced blues in the sea - the palette has few blues to spend
  * saturated sail stripes against those blues   - forces the quantiser to choose
  * fine wave/glitter detail                     - shows what nearest-match does to texture

Rendered at 1920x1440 (larger than the 1280x960 canvas) so the downscale path is exercised too.

Usage:  make_sailboat.py [outdir]     (default: ./imgtests beside this script)
Needs Pillow and numpy.
"""
import os
import sys

import numpy as np
from PIL import Image, ImageFilter

W, H = 1920, 1440
HORIZON = 620
rng = np.random.default_rng(20260816)          # fixed: the scene must be reproducible


def noise(w, h, octaves=5):
    """Cheap value noise - successive upsampled random grids."""
    out = np.zeros((h, w), np.float32)
    amp = 1.0
    for o in range(octaves):
        gw, gh = max(2, w >> (octaves - o + 1)), max(2, h >> (octaves - o + 1))
        g = rng.random((gh, gw)).astype(np.float32)
        out += amp * np.asarray(Image.fromarray((g * 255).astype(np.uint8))
                                .resize((w, h), Image.BICUBIC), np.float32) / 255.0
        amp *= 0.5
    return out / out.max()


img = np.zeros((H, W, 3), np.float32)
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)

# ---- sky: vertical gradient, deep at the top, pale at the horizon
t = np.clip(yy / float(HORIZON), 0, 1)[:HORIZON]
sky = np.stack([25 + t * 145, 80 + t * 110, 175 + t * 65], -1)
img[:HORIZON] = sky

# ---- sun and its glow
sx, sy = W * 0.74, HORIZON * 0.30
r = np.sqrt((xx - sx) ** 2 + (yy - sy) ** 2)
glow = np.exp(-(r / 420.0) ** 2)[:HORIZON, :, None]
img[:HORIZON] = img[:HORIZON] * (1 - glow * 0.85) + np.array([255., 250., 205.]) * glow * 0.85
disc = np.clip(1.0 - (r[:HORIZON] - 52) / 14.0, 0, 1)[:, :, None]
img[:HORIZON] = img[:HORIZON] * (1 - disc) + np.array([255., 253., 235.]) * disc

# ---- clouds, thicker toward the horizon
cl = noise(W, HORIZON, 6)
cl = np.clip((cl - 0.44) * 3.4, 0, 1) * (0.35 + 0.65 * (yy[:HORIZON] / HORIZON))
cl = cl[:, :, None]
img[:HORIZON] = img[:HORIZON] * (1 - cl * 0.9) + np.array([252., 250., 248.]) * cl * 0.9

# ---- sea: depth gradient + wave banding + sun glitter
d = np.clip((yy[HORIZON:] - HORIZON) / float(H - HORIZON), 0, 1)
sea = np.stack([8 + d * 26, 62 - d * 26, 128 - d * 40], -1)
band = (np.sin(yy[HORIZON:] * 0.09 + np.sin(xx[HORIZON:] * 0.011) * 2.6) * 0.5 + 0.5)
band = (band ** 3)[:, :, None] * (0.30 + 0.45 * d[:, :, None])
sea = sea * (1 - band * 0.55) + np.array([150., 205., 235.]) * band * 0.55
gl = np.exp(-((xx[HORIZON:] - sx) / 210.0) ** 2)
sp = (noise(W, H - HORIZON, 6) > 0.62).astype(np.float32) * gl * (0.35 + 0.65 * d)
sea = sea * (1 - sp[:, :, None]) + np.array([255., 250., 225.]) * sp[:, :, None]
img[HORIZON:] = sea

# ---- the boat
BX, BY, S = W * 0.36, HORIZON + 96, 1.30
STRIPES = [(228, 30, 45), (250, 190, 30), (245, 245, 240), (30, 120, 205),
           (215, 45, 165), (25, 185, 130)]


def tri(pts, col, sub=None):
    """Filled triangle by barycentric test, optionally striped along its own width."""
    (x0, y0), (x1, y1), (x2, y2) = pts
    x0m, x1m = int(min(x0, x1, x2)), int(max(x0, x1, x2))
    y0m, y1m = int(min(y0, y1, y2)), int(max(y0, y1, y2))
    sy, sx_ = np.mgrid[y0m:y1m, x0m:x1m].astype(np.float32)
    den = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
    a = ((y1 - y2) * (sx_ - x2) + (x2 - x1) * (sy - y2)) / den
    b = ((y2 - y0) * (sx_ - x2) + (x0 - x2) * (sy - y2)) / den
    m = (a >= 0) & (b >= 0) & (a + b <= 1)
    reg = img[y0m:y1m, x0m:x1m]
    if sub is None:
        reg[m] = col
    else:
        for k, cc in enumerate(sub):
            kk = m & (((sy - y0m - y0) / float(y1m - y0m) * len(sub)).astype(int) == k)
            reg[kk] = cc
        shade = np.clip(0.72 + 0.34 * a, 0, 1.15)[:, :, None]   # curvature shading
        reg[m] = np.clip(reg[m] * shade[m], 0, 255)


tri([(BX, BY - 470 * S), (BX, BY - 8), (BX + 250 * S, BY - 8)], None, STRIPES)      # mainsail
tri([(BX - 16, BY - 430 * S), (BX - 16, BY - 10), (BX - 190 * S, BY - 10)],
    None, STRIPES[::-1])                                                            # jib
hull = (np.abs(xx - BX - 20) < 240 * S) & (yy > BY - 12) & (yy < BY + 46 * S) & \
       (((yy - BY + 12) / (58.0 * S)) ** 2 + ((xx - BX - 20) / (240.0 * S)) ** 2 < 1)
img[hull] = np.array([26., 24., 34.])
stripe = hull & (np.abs(yy - BY - 6) < 7 * S)
img[stripe] = np.array([238., 236., 230.])
mast = (np.abs(xx - BX - 4) < 4) & (yy > BY - 480 * S) & (yy < BY)
img[mast] = np.array([225., 222., 210.])

# ---- reflection: mirror the boat band, blur, darken, tint to the sea
top, bot = int(BY - 470 * S), int(BY + 46 * S)
refl = np.flipud(img[top:bot].copy())
rh = min(refl.shape[0], H - bot)
refl = np.asarray(Image.fromarray(refl[:rh].astype(np.uint8))
                  .filter(ImageFilter.GaussianBlur(7)), np.float32)
fade = np.linspace(0.55, 0.0, rh)[:, None, None]
img[bot:bot + rh] = img[bot:bot + rh] * (1 - fade) + refl * fade * 0.85

im = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))

out = sys.argv[1] if len(sys.argv) > 1 else \
    os.path.join(os.path.dirname(os.path.abspath(__file__)), 'imgtests')
os.makedirs(out, exist_ok=True)


def save(i, n, **kw):
    p = os.path.join(out, n)
    i.save(p, **kw)
    print("  %-12s %s  %8d bytes  %s" % (n, "%dx%d" % i.size, os.path.getsize(p), i.mode))


save(im, 'SAIL.JPG', quality=92)
save(im, 'SAILT.BMP')                                              # 24-bit control
save(im.convert('P', palette=Image.ADAPTIVE, colors=256), 'SAILC.BMP')

# 4 bpp / 16 colour - the format 90 of the 102 shipped ICONS/*.BMP actually use.
# Pillow writes mode-P at 8 bpp whatever the palette size, so pack 4 bpp by hand.
# (Same packing as save_bmp4() in make_imgtests.py; kept inline so each script runs alone.)
import struct                                                      # noqa: E402

p16 = im.convert('P', palette=Image.ADAPTIVE, colors=16)
pal16 = p16.getpalette()[:48] + [0] * 48
stride = (((W + 1) // 2) + 3) & ~3
px16 = p16.load()
rows = []
for y in range(H - 1, -1, -1):
    r = bytearray(stride)
    for x in range(W):
        v = px16[x, y] & 0xF
        if x & 1:
            r[x >> 1] |= v
        else:
            r[x >> 1] = v << 4
    rows.append(bytes(r))
bits = b''.join(rows)
tbl = b''.join(struct.pack('<4B', pal16[i * 3 + 2], pal16[i * 3 + 1], pal16[i * 3], 0)
               for i in range(16))
off = 14 + 40 + len(tbl)
open(os.path.join(out, 'SAILE.BMP'), 'wb').write(
    struct.pack('<2sIHHI', b'BM', off + len(bits), 0, 0, off) +
    struct.pack('<IiiHHIIiiII', 40, W, H, 1, 4, 0, len(bits), 2835, 2835, 16, 16) + tbl + bits)
print("  %-12s %dx%d  %8d bytes  P (4 bpp)"
      % ('SAILE.BMP', W, H, os.path.getsize(os.path.join(out, 'SAILE.BMP'))))
print("  distinct colours in the source: %d" % len(im.getcolors(maxcolors=1 << 24)))
