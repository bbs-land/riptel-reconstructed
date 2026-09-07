#!/usr/bin/env python3
"""Add a 1280x960 resolution to the MicroANSI terminal font container.

Why: the RIP engine picks its terminal font from RIPscrip.maf by matching the display
resolution, and the stock container only holds 640x480, 800x600, 1024x768, 639x479,
799x599 and 1023x767. This project's stage is pinned to 1280x960, which matches none of
them, so the engine falls back to GDI and the incomplete Ripscrip.ttf -- losing the whole
CP437 control range, the box drawing and tau/phi. See research/cp437-terminal-font.md.

1280x960 is exactly 2x 640x480, so the fix needs no new artwork: every glyph in the
640x480 set is pixel-doubled. A 1bpp bitmap scaled 2x by pixel replication is lossless --
the same glyph, twice the size -- and all five grids land inside the stage:

    8x11 -> 16x22  80x43      7x11 -> 14x22  91x43      8x19 -> 16x38  80x25
    7x19 -> 14x38  91x25     16x19 -> 32x38  40x25

The directory grows by one entry, which pushes the font data along, so the whole file is
rebuilt and every offset recomputed.

Usage: make_maf.py <in RIPscrip.maf> <out RIPscrip.maf>
"""
import struct, sys

DIR_OFF   = 0x3c
HDR_SZ    = 50          # u16 cellW, u16 cellH, char name[30], u16 count, u16 bpg, 12x 00
NEW_W, NEW_H = 1280, 960
SRC_RES   = 0           # directory index of "640x480 VGA"
GRIDS     = [(80, 43), (91, 43), (80, 25), (91, 25), (40, 25)]


def parse(d):
    assert d[1:34] == b' RIPterm v2.0 MicroANSI Font File', "not a MicroANSI container"
    n     = struct.unpack('<H', d[0x28:0x2a])[0]
    entsz = struct.unpack('<H', d[0x2a:0x2c])[0]
    res = []
    for i in range(n):
        o = DIR_OFF + i * entsz
        w, h = struct.unpack('<HH', d[o:o + 4])
        offs = struct.unpack('<5I', d[o + 4:o + 24])
        name = d[o + 24:o + entsz]
        res.append({'w': w, 'h': h, 'offs': offs, 'name': name})
    return n, entsz, res


def read_font(d, fo):
    cw, ch = struct.unpack('<HH', d[fo:fo + 4])
    name   = d[fo + 4:fo + 34]
    cnt, bpg = struct.unpack('<HH', d[fo + 34:fo + 38])
    assert cnt == 255 and bpg == ((cw + 7) // 8) * ch, "unexpected font header"
    assert d[fo + 38:fo + HDR_SZ] == b'\0' * 12, "unexpected font header tail"
    return cw, ch, name, d[fo + HDR_SZ:fo + HDR_SZ + 255 * bpg]


def double(cw, ch, blob):
    """Pixel-double every glyph: each bit becomes 2x2."""
    src_stride, dst_stride = (cw + 7) // 8, (cw * 2 + 7) // 8
    out = bytearray()
    for g in range(255):
        glyph = blob[g * src_stride * ch:(g + 1) * src_stride * ch]
        for y in range(ch):
            row = glyph[y * src_stride:(y + 1) * src_stride]
            dst = bytearray(dst_stride)
            for x in range(cw):
                if row[x >> 3] >> (7 - (x & 7)) & 1:
                    for b in (2 * x, 2 * x + 1):
                        dst[b >> 3] |= 0x80 >> (b & 7)
            out += dst * 2          # each source row twice
    assert len(out) == 255 * dst_stride * ch * 2
    return bytes(out)


def build(d):
    n, entsz, res = parse(d)
    assert n == 6, "expected the stock 6-resolution container, got %d" % n
    assert (res[SRC_RES]['w'], res[SRC_RES]['h']) == (640, 480)
    for r in res:
        assert (r['w'], r['h']) != (NEW_W, NEW_H), "%dx%d already present" % (NEW_W, NEW_H)

    fonts = []                                   # (cellW, cellH, name30, glyphblob)
    layout = []                                  # per resolution: list of font indices
    for r in res:
        idx = []
        for fo in r['offs']:
            idx.append(len(fonts)); fonts.append(read_font(d, fo))
        layout.append(idx)

    new_idx = []
    for k, fo in enumerate(res[SRC_RES]['offs']):
        cw, ch, _, blob = read_font(d, fo)
        gc, gr = GRIDS[k]
        nm = ("%dx%d (%dx%d)" % (cw * 2, ch * 2, gc, gr)).encode('latin1')
        assert gc * cw * 2 <= NEW_W and gr * ch * 2 <= NEW_H, "grid overflows the stage"
        new_idx.append(len(fonts))
        fonts.append((cw * 2, ch * 2, nm.ljust(30, b'\0'), double(cw, ch, blob)))
    layout.append(new_idx)

    dir_end = DIR_OFF + (n + 1) * entsz
    pos, offsets, body = dir_end, [], bytearray()
    for cw, ch, name, blob in fonts:
        offsets.append(pos)
        bpg = ((cw + 7) // 8) * ch
        body += struct.pack('<HH', cw, ch) + name[:30].ljust(30, b'\0') \
              + struct.pack('<HH', 255, bpg) + b'\0' * 12 + blob
        pos += HDR_SZ + len(blob)

    out = bytearray(d[:dir_end])
    out[0x28:0x2a] = struct.pack('<H', n + 1)
    dims = [(r['w'], r['h']) for r in res] + [(NEW_W, NEW_H)]
    names = [r['name'] for r in res] + [b'1280x960'.ljust(entsz - 24, b'\0')]
    for i, (idx, (w, h), nm) in enumerate(zip(layout, dims, names)):
        o = DIR_OFF + i * entsz
        out[o:o + 4] = struct.pack('<HH', w, h)
        out[o + 4:o + 24] = struct.pack('<5I', *[offsets[j] for j in idx])
        out[o + 24:o + entsz] = nm[:entsz - 24].ljust(entsz - 24, b'\0')
    out += body
    return bytes(out)


def main():
    src, dst = sys.argv[1], sys.argv[2]
    d = open(src, 'rb').read()
    out = build(d)
    # round-trip: re-parse the result and check every font lands where the directory says
    n, entsz, res = parse(out)
    assert n == 7
    for r in res:
        for fo in r['offs']:
            cw, ch, nm, blob = read_font(out, fo)
            assert fo + HDR_SZ + len(blob) <= len(out), "font runs past end of file"
    open(dst, 'wb').write(out)
    print("[make_maf] %s -> %s" % (src, dst))
    print("[make_maf] %d -> %d bytes, %d -> %d resolutions" % (len(d), len(out), 6, n))
    r = res[-1]
    print("[make_maf] added %dx%d:" % (r['w'], r['h']), ", ".join(
        "%dx%d" % read_font(out, fo)[:2] for fo in r['offs']))


if __name__ == '__main__':
    main()
