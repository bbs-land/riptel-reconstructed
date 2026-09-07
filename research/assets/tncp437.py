#!/usr/bin/env python3
"""CP437 character-map probe for RIPtel's TERMINAL text (not the RIP/RFF fonts).

Serves a local telnet listener that paints an 80x25 CP437 chart, so the on-screen
result can be compared side by side with a browser reference of the same chart.

  python3 tncp437.py 2323                 # serve until Ctrl-C
  python3 tncp437.py 2323 --once          # serve one connection then exit
  python3 tncp437.py --html cp437.html    # just write the browser reference
  python3 tncp437.py 2323 --html cp437.html

Then in RIPtel:  File > Connect, or launch with  telnet://127.0.0.1:2323

Pages (any keypress advances; 90 s auto-advance if the client sends nothing):
  1. the full 16x16 map, every byte 0x00-0xFF
  2. 0x80-0xBF with decimal + hex
  3. 0xC0-0xFF with decimal + hex
  4. line-drawing torture test (single/double box + shade ramp)

Wire-level care, because getting these wrong looks exactly like a font bug:
  * 0xFF is doubled (IAC IAC) or telnet eats it.
  * 0x0D is followed by NUL (RFC 854) so it is data, not a newline.
  * every cell is written after an explicit ESC[row;colH, so a control byte in the
    payload cannot shift the rest of the grid.
"""
import argparse, base64, os, socket, sys, time

# --- CP437 -> Unicode -------------------------------------------------------
# Python's cp437 codec maps 0x00-0x1F and 0x7F to the C0 controls; the IBM
# hardware glyphs for those slots are hard-coded here.
LOW = " ☺☻♥♦♣♠•◘○◙♂♀" \
      "♪♫☼►◄↕‼¶§▬↨↑" \
      "↓→←∟↔▲▼"

def cp437(b):
    if b < 0x20: return LOW[b]
    if b == 0x7f: return "⌂"
    return bytes([b]).decode("cp437")

CP437 = [cp437(b) for b in range(256)]

# --- terminal side ----------------------------------------------------------
ESC = b"\x1b"
def at(row, col): return ESC + b"[%d;%dH" % (row, col)
CLS  = ESC + b"[2J" + ESC + b"[H"
NORM = ESC + b"[0m"
HI   = ESC + b"[1;37m"
DIM  = ESC + b"[0;37m"
CYAN = ESC + b"[1;36m"
YELL = ESC + b"[1;33m"

def payload(b):
    """One literal byte, telnet-safe (and terminal-safe)."""
    if b == 0xff: return b"\xff\xff"          # IAC IAC
    if b == 0x0d: return b"\x0d\x00"          # CR NUL: data, not end-of-line
    # A literal ESC starts a sequence in the client's parser and would eat the
    # next ESC[row;colH. Feed it a harmless CSI to terminate on instead.
    if b == 0x1b: return b"\x1b" + b"[0m"
    return bytes([b])

# Bytes a terminal acts on instead of drawing. Sending them into a chart wrecks it --
# 0x0C (FF) clears the whole screen, so every cell painted before it vanishes, and the
# rest move the cursor. The chart pages substitute a space and label the cell instead;
# page 5 is where the consumed-vs-no-glyph question actually gets asked.
DESTRUCTIVE = frozenset((0x00, 0x07, 0x08, 0x09, 0x0a, 0x0b, 0x0c, 0x0d, 0x1b))

def probe(b):
    """A cell's payload: the byte itself, or a space if it would disturb the screen."""
    return b" " if b in DESTRUCTIVE else payload(b)

HEX = "0123456789ABCDEF"
GCOL = lambda i: 6 + 3 * i        # column of glyph i in the 16-wide grid
GROW = lambda h: 4 + h            # row of high-nibble h

def page_grid():
    out = [CLS, HI, at(1, 2), b"CP437 character map -- all 256 bytes", NORM]
    out += [CYAN, at(3, 2), b"  "]
    for i in range(16):
        out += [at(3, GCOL(i)), HEX[i].encode() + b" "]
    for h in range(16):
        out += [CYAN, at(GROW(h), 2), (HEX[h] + "_").encode(), NORM, HI]
        for lo in range(16):
            out += [at(GROW(h), GCOL(lo)), probe(h * 16 + lo)]
    out += [NORM, DIM, at(21, 2),
            b"Rows are the high nibble, columns the low nibble: row B_ col 0 is byte 0xB0.",
            at(22, 2),
            b"0xB0-0xB2 must be the shade ramp, 0xB3-0xDA the box drawing, 0xDB-0xDF blocks."]
    return b"".join(out)

def page_detail(lo, hi, title):
    out = [CLS, HI, at(1, 2), title, NORM]
    n = hi - lo + 1
    rows = (n + 3) // 4
    for i in range(n):
        b = lo + i
        r, c = 3 + i % rows, 2 + (i // rows) * 19
        out += [DIM, at(r, c), b"%3d " % b, CYAN, b"%02X " % b, NORM, HI, b"[",
                payload(b), HI, b"]"]
    out += [NORM, DIM, at(3 + rows + 1, 2),
            b"decimal / hex / glyph. Compare each cell against the same cell in the browser."]
    return b"".join(out)

def page_boxes():
    def line(s): return "".join(CP437[c] for c in s)
    single = [[0xda] + [0xc4] * 10 + [0xbf],
              [0xb3] + [0x20] * 10 + [0xb3],
              [0xc3] + [0xc4] * 10 + [0xb4],
              [0xc0] + [0xc4] * 10 + [0xd9]]
    double = [[0xc9] + [0xcd] * 10 + [0xbb],
              [0xba] + [0x20] * 10 + [0xba],
              [0xcc] + [0xcd] * 10 + [0xb9],
              [0xc8] + [0xcd] * 10 + [0xbc]]
    out = [CLS, HI, at(1, 2), b"Line drawing + shading torture test", NORM]
    out += [CYAN, at(3, 2), b"single 0xDA/C4/BF...", NORM]
    for i, row in enumerate(single):
        out += [HI, at(4 + i, 4), b"".join(payload(c) for c in row)]
    out += [CYAN, at(3, 30), b"double 0xC9/CD/BB...", NORM]
    for i, row in enumerate(double):
        out += [HI, at(4 + i, 32), b"".join(payload(c) for c in row)]
    out += [CYAN, at(10, 2), b"shade ramp  0xB0 0xB1 0xB2 0xDB", NORM, HI, at(11, 4)]
    for c in (0xb0, 0xb1, 0xb2, 0xdb):
        out += [b"".join(payload(c) for _ in range(12))]
    out += [CYAN, at(13, 2), b"half blocks 0xDC 0xDD 0xDE 0xDF", NORM, HI, at(14, 4)]
    for c in (0xdc, 0xdd, 0xde, 0xdf):
        out += [b"".join(payload(c) for _ in range(12))]
    out += [CYAN, at(16, 2), b"cross/tee row 0xC1 C2 C3 C4 C5 ... 0xDA", NORM, HI, at(17, 4)]
    out += [b"".join(payload(c) for c in range(0xc1, 0xdb))]
    out += [NORM, DIM, at(19, 2),
            b"If these come out as accented letters, the terminal font is being mapped",
            at(20, 2),
            b"through the ANSI code page (CP1252) instead of the OEM one (CP437)."]
    return b"".join(out)

# Bytes a terminal may legitimately consume as control codes rather than draw.
CONTROLS = {0x00: "NUL", 0x07: "BEL", 0x08: "BS", 0x09: "TAB", 0x0a: "LF",
            0x0b: "VT", 0x0c: "FF", 0x0d: "CR", 0x1b: "ESC"}

def page_lowrange():
    """0x00-0x1F + 0x7F, separating 'consumed as a control code' from 'no glyph'.

    Every cell is positioned first, so a byte that IS acted on as a control code
    cannot disturb the ones after it. A cell that stays empty therefore means the
    terminal had no glyph for that byte - not that the layout broke.
    """
    out = [CLS, HI, at(1, 2), b"Control range 0x00-0x1F and 0x7F", NORM,
           DIM, at(2, 2),
           b"CP437 draws all of these as glyphs. The labelled cells are the ones a terminal", at(3, 2),
           b"acts on instead -- they are NOT sent, so their cell is blank by construction.", NORM]
    for i in range(32):
        r, c = 5 + i % 8, 2 + (i // 8) * 20
        out += [CYAN, at(r, c), b"%02X" % i, NORM, HI, at(r, c + 3), b"[",
                probe(i), HI, at(r, c + 5), b"]"]
        tag = CONTROLS.get(i)
        if tag:
            out += [DIM, at(r, c + 7), b"(%s)" % tag.encode()]
    out += [CYAN, at(14, 2), b"7F", NORM, HI, at(14, 5), b"[", probe(0x7f),
            HI, at(14, 7), b"]", DIM, at(14, 9), b"CP437: house glyph"]
    out += [NORM, DIM, at(16, 2),
            b"Expected, reading 00..0F: (blank) then smiley, inverse smiley, the four",
            at(17, 2),
            b"card suits, bullet, inverse bullet, circle, inverse circle, male, female,",
            at(18, 2),
            b"eighth note, beamed notes, sun.  10..1F: the arrows, paragraph, section,",
            at(19, 2),
            b"bar, double-arrow-with-bar, four arrows, right angle, left-right arrow,",
            at(20, 2), b"up triangle, down triangle."]
    return b"".join(out)

PAGES = [
    ("full map",         page_grid),
    ("0x80-0xBF detail", lambda: page_detail(0x80, 0xbf, b"Bytes 0x80-0xBF (128-191)")),
    ("0xC0-0xFF detail", lambda: page_detail(0xc0, 0xff, b"Bytes 0xC0-0xFF (192-255)")),
    ("line drawing",     page_boxes),
    ("control range",    page_lowrange),
]

def strip_iac(buf):
    """Drop telnet commands from received data; refuse every option asked of us."""
    out, reply, i = bytearray(), bytearray(), 0
    while i < len(buf):
        c = buf[i]
        if c != 0xff:
            out.append(c); i += 1; continue
        if i + 1 >= len(buf): break
        cmd = buf[i + 1]
        if cmd == 0xff: out.append(0xff); i += 2
        elif cmd in (0xfb, 0xfc, 0xfd, 0xfe):          # WILL WONT DO DONT
            if i + 2 >= len(buf): break
            opt = buf[i + 2]
            reply += bytes([0xff, 0xfe if cmd in (0xfb, 0xfc) else 0xfc, opt])
            i += 3
        elif cmd == 0xfa:                              # SB ... SE
            j = buf.find(b"\xff\xf0", i)
            i = len(buf) if j < 0 else j + 2
        else: i += 2
    return bytes(out), bytes(reply)

SETTLE = 4.0   # RIPtel volunteers data on connect (and after a repaint); anything
               # arriving this soon after a page is drawn is not a keypress.

def wait_key(conn, timeout, settle=SETTLE):
    """Return when the client sends anything (telnet noise excluded) or on timeout."""
    start = time.time()
    end = start + timeout
    conn.settimeout(0.5)
    while time.time() < end:
        try: data = conn.recv(4096)
        except socket.timeout: continue
        except OSError: return False
        if not data: return False
        text, reply = strip_iac(data)
        if reply:
            try: conn.sendall(reply)
            except OSError: return False
        if text.strip(b"\r\n\x00") and time.time() - start >= settle:
            return True
    return True

def serve(conn, rip_reset, hold, only=None):
    conn.sendall(bytes([255, 251, 1, 255, 251, 3]))    # IAC WILL ECHO / SGA
    time.sleep(1.0)
    conn.settimeout(0.5)
    try: conn.recv(8192)
    except OSError: pass
    if rip_reset:
        conn.sendall(b"\x01|*\r\n"); time.sleep(1.5)
    pages = [(only, PAGES[only - 1])] if only else list(enumerate(PAGES, 1))
    for n, (name, build) in pages:
        body = build()
        conn.sendall(body)
        conn.sendall(NORM + at(24, 2) + DIM +
                     b"page %d/%d  %s -- press any key" % (n, len(PAGES), name.encode()) +
                     NORM)
        print("  page %d/%d  %s" % (n, len(PAGES), name), flush=True)
        if not wait_key(conn, hold): break
    conn.sendall(NORM + CLS + b"done.\r\n")

def build_html(path, ttf=None):
    face = ""
    if ttf and os.path.exists(ttf):
        b64 = base64.b64encode(open(ttf, "rb").read()).decode()
        face = ("@font-face{font-family:'RIPScrip';src:url(data:font/ttf;base64,%s)"
                "format('truetype');}" % b64)
    def cell(b):
        ch = CP437[b]
        return ("<td title='%d / 0x%02X / U+%04X'><span class=g>%s</span>"
                "<span class=n>%02X</span></td>" % (b, b, ord(ch),
                    ch.replace("&", "&amp;").replace("<", "&lt;"), b))
    grid = ["<tr><th></th>" + "".join("<th>%s</th>" % HEX[i] for i in range(16)) + "</tr>"]
    for h in range(16):
        grid.append("<tr><th>%s_</th>%s</tr>" %
                    (HEX[h], "".join(cell(h * 16 + lo) for lo in range(16))))
    html = """<!doctype html><meta charset=utf-8><title>CP437 reference</title><style>
%s
body{background:#111;color:#ddd;font:14px/1.4 system-ui,sans-serif;margin:24px}
h1{font-size:18px;margin:0 0 4px}p{color:#999;margin:0 0 16px;max-width:70ch}
table{border-collapse:collapse}th{color:#6cf;font:12px monospace;padding:2px 4px}
td{border:1px solid #333;text-align:center;padding:4px 2px;width:40px}
.g{display:block;font-size:26px;line-height:1.1;color:#fff}
.n{display:block;font-size:10px;font-family:monospace;color:#777}
body.rip .g{font-family:'RIPScrip',monospace}
body.mono .g{font-family:'DejaVu Sans Mono',monospace}
button{background:#222;color:#ddd;border:1px solid #444;padding:6px 12px;
margin:0 6px 16px 0;cursor:pointer;font:13px system-ui}
button.on{background:#06c;border-color:#06c;color:#fff}
</style><body class=rip>
<h1>CP437 reference &mdash; same layout as the RIPtel probe</h1>
<p>Rows are the high nibble, columns the low nibble. Hover a cell for decimal / hex /
Unicode. <b>RIPScrip</b> renders with the font RIPtel itself ships
(<code>Ripscrip.ttf</code>), so a glyph that differs on screen is a byte&rarr;glyph
<em>mapping</em> difference, not a typeface difference.</p>
<button id=b1 class=on>RIPScrip (the app's own font)</button>
<button id=b2>Generic monospace</button>
<table>%s</table>
<script>
b1.onclick=()=>{document.body.className='rip';b1.className='on';b2.className=''}
b2.onclick=()=>{document.body.className='mono';b2.className='on';b1.className=''}
</script>""" % (face, "".join(grid))
    open(path, "w", encoding="utf-8").write(html)
    print("wrote %s (%d bytes)%s" % (path, os.path.getsize(path),
          "" if face else "  [no ttf embedded]"), flush=True)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("port", nargs="?", type=int)
    ap.add_argument("--html", metavar="FILE")
    ap.add_argument("--ttf", default=os.path.join(os.path.dirname(
        os.path.abspath(__file__)), "..", "..", "temp", "riptel", "Ripscrip.ttf"))
    ap.add_argument("--rip-reset", action="store_true",
                    help="send RIP_RESET_WINDOWS before the chart")
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--hold", type=float, default=90.0)
    ap.add_argument("--only", metavar="N", type=int,
                    help="serve only page N (1-based), for scripted capture")
    a = ap.parse_args()
    if a.html: build_html(a.html, a.ttf)
    if a.port is None:
        if not a.html: ap.error("give a port, --html, or both")
        return
    s = socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("127.0.0.1", a.port)); s.listen(1)
    print("listening on 127.0.0.1:%d  --  connect with telnet://127.0.0.1:%d"
          % (a.port, a.port), flush=True)
    while True:
        conn, addr = s.accept()
        print("connected from %s:%d" % addr, flush=True)
        try: serve(conn, a.rip_reset, a.hold, a.only)
        except OSError as e: print("  disconnected: %s" % e, flush=True)
        finally: conn.close()
        print("  session over", flush=True)
        if a.once: return

if __name__ == "__main__":
    main()
