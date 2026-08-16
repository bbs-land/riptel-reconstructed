#!/usr/bin/env python3
"""
Dump an RT_DIALOG template out of RIPTEL.EXE byte-exact, and decode it.

The About box's visible text is NOT the `.data` C string the License modal uses -- it is a
set of UTF-16 static-control captions living inside the dialog template in `.rsrc`, so any
edit has to go through the template. This tool captures the reference copy and prints the
DLGTEMPLATE header + every control (id, class, rect in dialog units, caption), which is what
the "scale the About dialog 1.5x" task needs.

Usage:
  dump_dialog.py <exe> --list                 list every RT_DIALOG (id, offset, size, captions)
  dump_dialog.py <exe> --id N [--out FILE]    decode one; with --out, write the raw bytes too
"""
import sys, struct

CLASSES = {0x80: 'BUTTON', 0x81: 'EDIT', 0x82: 'STATIC', 0x83: 'LISTBOX',
           0x84: 'SCROLLBAR', 0x85: 'COMBOBOX'}


def sections(d):
    pe = struct.unpack('<I', d[0x3c:0x40])[0]
    n = struct.unpack('<H', d[pe+6:pe+8])[0]
    osz = struct.unpack('<H', d[pe+20:pe+22])[0]
    st = pe + 24 + osz
    out = []
    for i in range(n):
        o = st + 40*i
        out.append((d[o:o+8].rstrip(b'\0').decode(errors='replace'),
                    struct.unpack('<I', d[o+12:o+16])[0],
                    struct.unpack('<I', d[o+8:o+12])[0],
                    struct.unpack('<I', d[o+20:o+24])[0]))
    return out


def dialogs(d):
    secs = sections(d)
    RAW = [s for s in secs if s[0] == '.rsrc'][0][3]

    def rva2off(r):
        for _, va, vs, raw in secs:
            if va <= r < va+vs:
                return raw + (r - va)

    def node(off):
        n = RAW + off
        nn, ni = struct.unpack('<HH', d[n+12:n+16])
        return [struct.unpack('<II', d[n+16+8*e:n+24+8*e]) for e in range(nn+ni)]

    out = []
    for nm, ptr in node(0):
        if nm == 5 and ptr & 0x80000000:
            for n2, p2 in node(ptr & 0x7fffffff):
                if p2 & 0x80000000:
                    for _, p3 in node(p2 & 0x7fffffff):
                        de = RAW + (p3 & 0x7fffffff)
                        drva, dsz = struct.unpack('<II', d[de:de+8])
                        out.append((n2, rva2off(drva), dsz))
    return out


def rdsz(b, i):
    """Read a DLGTEMPLATE sz_Or_Ord field -> (value, next index)."""
    v = struct.unpack('<H', b[i:i+2])[0]
    if v == 0x0000:
        return '', i + 2
    if v == 0xFFFF:
        return ('#%d' % struct.unpack('<H', b[i+2:i+4])[0]), i + 4
    s = ''
    while True:
        c = struct.unpack('<H', b[i:i+2])[0]
        i += 2
        if c == 0:
            break
        s += chr(c)
    return s, i


def decode(b):
    style, ex, cnt, x, y, cx, cy = struct.unpack('<IIHhhhh', b[0:18])
    print("DLGTEMPLATE style=0x%08X exstyle=0x%08X items=%d rect=(%d,%d %dx%d) [dialog units]"
          % (style, ex, cnt, x, y, cx, cy))
    i = 18
    menu, i = rdsz(b, i)
    cls, i = rdsz(b, i)
    title, i = rdsz(b, i)
    print("  menu=%r class=%r title=%r" % (menu, cls, title))
    if style & 0x00000040:                       # DS_SETFONT
        pt = struct.unpack('<H', b[i:i+2])[0]; i += 2
        face, i = rdsz(b, i)
        print("  font: %d pt %r" % (pt, face))
    # low byte of a STATIC's style is its SS_* type -- matters when rescaling, because
    # SS_BITMAP/SS_ICON controls do NOT scale their image with the control rect.
    SS = {0: 'SS_LEFT', 1: 'SS_CENTER', 2: 'SS_RIGHT', 3: 'SS_ICON', 4: 'SS_BLACKRECT',
          5: 'SS_GRAYRECT', 6: 'SS_WHITERECT', 7: 'SS_BLACKFRAME', 8: 'SS_GRAYFRAME',
          9: 'SS_WHITEFRAME', 10: 'SS_USERITEM', 11: 'SS_SIMPLE', 12: 'SS_LEFTNOWORDWRAP',
          13: 'SS_OWNERDRAW', 14: 'SS_BITMAP', 15: 'SS_ENHMETAFILE', 16: 'SS_ETCHEDHORZ',
          17: 'SS_ETCHEDVERT', 18: 'SS_ETCHEDFRAME'}
    print("  %-3s %-6s %-22s %-10s %-12s %-16s %s"
          % ('#', 'id', 'rect (x,y,cx,cy)', 'class', 'style', 'sub-style', 'caption'))
    for k in range(cnt):
        i = (i + 3) & ~3                          # each DLGITEMTEMPLATE is DWORD-aligned
        cst, cex, cx_, cy_, ccx, ccy, cid = struct.unpack('<IIhhhhH', b[i:i+18])
        i += 18
        ccls, i = rdsz(b, i)
        ctxt, i = rdsz(b, i)
        extra = struct.unpack('<H', b[i:i+2])[0]; i += 2 + extra
        if ccls.startswith('#'):
            ccls = CLASSES.get(int(ccls[1:]), ccls)
        sub = SS.get(cst & 0x1F, '') if ccls == 'STATIC' else ''
        print("  %-3d %-6d %-22s %-10s 0x%08X %-16s %r"
              % (k, cid, "%d,%d %dx%d" % (cx_, cy_, ccx, ccy), ccls, cst, sub, ctxt))
    return i


def main():
    exe = sys.argv[1]
    d = open(exe, 'rb').read()
    dl = dialogs(d)
    if '--list' in sys.argv:
        for i, off, sz in sorted(dl):
            print("id=%-6d off=0x%05x size=%d" % (i, off, sz))
        return
    want = int(sys.argv[sys.argv.index('--id') + 1])
    for i, off, sz in dl:
        if i == want:
            blob = d[off:off+sz]
            print("RT_DIALOG id=%d  file 0x%05x..0x%05x  (%d bytes)" % (i, off, off+sz, sz))
            decode(blob)
            if '--out' in sys.argv:
                p = sys.argv[sys.argv.index('--out') + 1]
                open(p, 'wb').write(blob)
                print("wrote %d bytes -> %s" % (len(blob), p))
            return
    sys.exit("no RT_DIALOG id=%d" % want)


if __name__ == '__main__':
    main()
