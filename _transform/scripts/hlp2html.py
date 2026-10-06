#!/usr/bin/env python3
"""Convert RIPTEL.HLP (WinHelp 4, HCW) into a single self-contained HTML page.

Windows 10/11 ship no WinHelp viewer, so the app's Help menu and F1 buttons are dead there;
this is the replacement manual.

  hlp2html.py [--force] [in.hlp] [out.html]   defaults: _original/files/RIPTEL.HLP ->
                                              _transform/_inner/riptel.help.html
  hlp2html.py --dump [in.hlp]                 print the parsed topics (debugging)

Referenced by: nothing -- a one-time converter, NOT a build step. Its output,
_transform/_inner/riptel.help.html, has since been hand-edited and is the source now; run/stage
ships it like any other overlay file. The script refuses to overwrite an existing output unless
--force is given (which discards those edits).

Only what RIPTEL.HLP actually uses is implemented: uncompressed |TOPIC (|SYSTEM flags 0),
no phrase compression, text records (0x20) only, old-style |FONT descriptors. Anything else
raises rather than silently producing a half-converted page. MESSAGES.HLP / RIPSCRIP.HLP are
not WinHelp at all (see dump_hlpres.py).

Format reference: Manfred Winterhoff's helpfile.txt (helpdeco). Independent implementation.
"""
import html
import struct
import sys
from bisect import bisect_right
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
DEFAULT_IN = REPO / '_original/files/RIPTEL.HLP'
DEFAULT_OUT = REPO / '_transform/_inner/riptel.help.html'
ENC = 'cp1252'


# ---------------------------------------------------------------------------------------------
# container: internal files + B+ trees

class Hlp:
    def __init__(self, data):
        self.d = data
        magic, dirstart = struct.unpack_from('<Ii', data, 0)
        if magic != 0x00035F3F:
            raise ValueError('not a WinHelp file (magic %08x)' % magic)
        self.files = dict(self.btree(self._ifile(dirstart), self._dir_entry))

    def _ifile(self, off):
        _, used, _ = struct.unpack_from('<IIB', self.d, off)
        return self.d[off + 9:off + 9 + used]

    def file(self, name):
        return self._ifile(self.files[name])

    @staticmethod
    def btree(data, entry):
        """Yield every leaf entry, in key order. entry(buf, pos) -> (value, newpos)."""
        if struct.unpack_from('<H', data, 0)[0] != 0x293B:
            raise ValueError('bad B+ tree magic')
        page_size, = struct.unpack_from('<H', data, 4)
        root, = struct.unpack_from('<H', data, 26)
        levels, = struct.unpack_from('<H', data, 32)
        pages = data[38:]
        page = root
        for _ in range(levels - 1):                     # leftmost child of each index page
            page, = struct.unpack_from('<h', pages, page * page_size + 4)
        while page != -1:
            p = page * page_size
            _, n, _, nxt = struct.unpack_from('<HHhh', pages, p)
            q = p + 8
            for _ in range(n):
                val, q = entry(pages, q)
                yield val
            page = nxt

    @staticmethod
    def _dir_entry(b, q):
        name, q = cstr(b, q)
        return (name, struct.unpack_from('<i', b, q)[0]), q + 4


def cstr(b, q):
    e = b.index(b'\0', q)
    return b[q:e].decode(ENC), e + 1


# compressed integers in LinkData1 (helpfile.txt "compressed unsigned short" etc.)
class Reader:
    def __init__(self, b, pos=0):
        self.b, self.p = b, pos

    def byte(self):
        v = self.b[self.p]; self.p += 1; return v

    def i16(self):
        v, = struct.unpack_from('<h', self.b, self.p); self.p += 2; return v

    def u16(self):
        v, = struct.unpack_from('<H', self.b, self.p); self.p += 2; return v

    def i32(self):
        v, = struct.unpack_from('<i', self.b, self.p); self.p += 4; return v

    def cuword(self):
        if self.b[self.p] & 1:
            return self.u16() >> 1
        return self.byte() >> 1

    def cint(self):
        if self.b[self.p] & 1:
            return (self.u16() >> 1) - 0x4000
        return (self.byte() >> 1) - 0x40

    def clong(self):
        if self.b[self.p] & 1:
            v, = struct.unpack_from('<I', self.b, self.p); self.p += 4
            return (v >> 1) - 0x40000000
        return (self.u16() >> 1) - 0x4000


# ---------------------------------------------------------------------------------------------
# the help file's content model

class Para:
    def __init__(self, info):
        self.info = info        # dict: above below lines left right first align tabs border
        self.items = []         # ('text', s) ('font', n) ('br',) ('tab',) ('nbsp',)
                                # ('link', kind, target) ... ('end',)   ('macro', s)


class Topic:
    def __init__(self, title, macros):
        self.title, self.macros = title, macros
        self.offset = None      # TOPICOFFSET, assigned from |TTLBTREE order
        self.nonscroll, self.paras = [], []
        self.anchor = None


def read_system(h):
    s = h.file('|SYSTEM')
    magic, minor, major, _, flags = struct.unpack_from('<HHHIH', s, 0)
    if magic != 0x036C or minor <= 16 or flags != 0:
        raise ValueError('unsupported |SYSTEM: minor %d flags %d (only uncompressed HC31+)' %
                         (minor, flags))
    info = {'windows': []}
    q = 12
    while q < len(s):
        t, n = struct.unpack_from('<HH', s, q)
        rec = s[q + 4:q + 4 + n]
        if t == 1:
            info['title'] = rec.split(b'\0')[0].decode(ENC)
        elif t == 2:
            info['copyright'] = rec.split(b'\0')[0].decode(ENC)
        elif t == 3:
            info['contents'], = struct.unpack_from('<i', rec)
        elif t == 6:
            info['windows'].append(rec[2:12].split(b'\0')[0].decode(ENC))   # Name field? see below
        q += 4 + n
    return info


def read_fonts(h):
    f = h.file('|FONT')
    nfaces, ndesc, faces_off, desc_off = struct.unpack_from('<HHHH', f, 0)
    if faces_off >= 12:
        raise ValueError('MVB-style |FONT descriptors not supported')
    width = (desc_off - faces_off) // nfaces
    faces = [f[faces_off + i * width:faces_off + (i + 1) * width].split(b'\0')[0].decode(ENC)
             for i in range(nfaces)]
    fonts = []
    for i in range(ndesc):
        attr, half, fam, face = struct.unpack_from('<BBBH', f, desc_off + 11 * i)
        fg = f[desc_off + 11 * i + 5:desc_off + 11 * i + 8]
        fonts.append({'bold': bool(attr & 1), 'italic': bool(attr & 2),
                      'underline': bool(attr & 4), 'strike': bool(attr & 8),
                      'dunder': bool(attr & 16), 'smallcaps': bool(attr & 32),
                      'pt': half / 2, 'family': fam, 'face': faces[face],
                      'color': '#%02x%02x%02x' % tuple(fg)})
    return fonts


def read_topics(h):
    T = h.file('|TOPIC')
    BS = 4096
    # Uncompressed 4k blocks: TOPICPOS is block<<14 | (offset incl. the 12-byte block header).
    lin = b''.join(T[b * BS + 12:(b + 1) * BS] for b in range((len(T) + BS - 1) // BS))

    def lin_of(pos):
        return (pos >> 14) * (BS - 12) + (pos & 0x3FFF) - 12

    topics = []
    pos, = struct.unpack_from('<i', T, 4)
    while pos != -1:
        o = lin_of(pos)
        if o >= len(lin):
            break
        size, len2, _, nxt, len1, rtype = struct.unpack_from('<iiiiiB', lin, o)
        ld1 = lin[o + 21:o + len1]
        ld2 = lin[o + len1:o + size]
        if len2 > size - len1:
            raise ValueError('phrase-compressed LinkData2 not supported')
        if rtype == 2:
            strings = ld2[:len2].split(b'\0')
            t = Topic(strings[0].decode(ENC), [s.decode(ENC) for s in strings[1:] if s])
            r = Reader(ld1)
            r.i32()                                     # size
            t._browse = (r.i32(), r.i32())              # TOPICOFFSETs, -1 = none
            r.i32()                                     # topic number
            t._nonscroll, t._scroll = r.i32(), r.i32()
            topics.append(t)
        elif rtype == 0x20:
            if not topics:
                raise ValueError('text before first topic header')
            t = topics[-1]
            # Records before the topic's Scroll position belong to the non-scrolling region.
            in_nsr = t._nonscroll != -1 and (t._scroll == -1 or pos < t._scroll)
            (t.nonscroll if in_nsr else t.paras).extend(parse_text(ld1, ld2[:len2]))
        else:
            raise ValueError('unsupported topic record type %#x' % rtype)
        pos = nxt
    return topics


def parse_text(ld1, ld2):
    r = Reader(ld1)
    r.clong()                   # TopicSize
    r.cuword()                  # TopicLength
    r.byte(); r.byte(); r.u16()                         # unknown, biased char, id
    bits = r.u16()
    info = {'above': 0, 'below': 0, 'lines': 0, 'left': 0, 'right': 0, 'first': 0,
            'align': 'left', 'tabs': [], 'border': 0, 'keep': bool(bits & 0x1000)}
    if bits & 0x0001: r.clong()
    if bits & 0x0002: info['above'] = r.cint()
    if bits & 0x0004: info['below'] = r.cint()
    if bits & 0x0008: info['lines'] = r.cint()
    if bits & 0x0010: info['left'] = r.cint()
    if bits & 0x0020: info['right'] = r.cint()
    if bits & 0x0040: info['first'] = r.cint()
    if bits & 0x0100:
        info['border'] = r.byte(); r.u16()
    if bits & 0x0200:
        for _ in range(r.cint()):
            stop = r.cuword()
            kind = r.cuword() if stop & 0x4000 else 0
            info['tabs'].append((stop & 0x3FFF, kind))
    if bits & 0x0400: info['align'] = 'right'
    if bits & 0x0800: info['align'] = 'center'

    strings = ld2.split(b'\0')
    si = 0
    paras = [Para(info)]

    def emit(*item):
        paras[-1].items.append(item)

    while True:
        s = strings[si].decode(ENC); si += 1
        if s:
            emit('text', s)
        c = r.byte()
        if c == 0xFF:
            break
        if c == 0x80:
            emit('font', r.i16())
        elif c == 0x81:
            emit('br')
        elif c == 0x82:
            paras.append(Para(info))
        elif c == 0x83:
            emit('tab')
        elif c == 0x89:
            emit('end')
        elif c == 0x8B:
            emit('nbsp')
        elif c == 0x8C:
            pass                                        # non-break hyphen: '-' is in LinkData2
        elif c in (0xC8, 0xCC):
            n = r.i16()
            emit('link', 'macro', ld1[r.p:r.p + n].split(b'\0')[0].decode(ENC), c == 0xC8)
            r.p += n
        elif c in (0xE2, 0xE3, 0xE6, 0xE7):
            emit('link', 'popup' if c in (0xE2, 0xE6) else 'jump', r.i32(), c < 0xE6)
        elif c in (0xEA, 0xEB, 0xEE, 0xEF):
            n = r.i16()
            body = ld1[r.p:r.p + n]
            r.p += n
            sub, h_ = body[0], struct.unpack_from('<i', body, 1)[0]
            extra = body[5:].split(b'\0')
            target = {'hash': h_, 'window': None, 'file': None}
            if sub == 1:
                target['window'] = body[5]
            elif sub == 4:
                target['file'] = extra[0].decode(ENC)
            elif sub == 6:
                target['window'], target['file'] = extra[0].decode(ENC), extra[1].decode(ENC)
            elif sub != 0:
                raise ValueError('unknown external jump subtype %d' % sub)
            emit('link', 'popup' if c in (0xEA, 0xEE) else 'jump', target, c in (0xEA, 0xEB))
        elif c in (0x86, 0x87, 0x88):
            raise ValueError('pictures not implemented (command %#x)' % c)
        else:
            raise ValueError('unknown formatting command %#x' % c)
    if not paras[-1].items:
        paras.pop()
    return paras


def load(path):
    h = Hlp(Path(path).read_bytes())
    system = read_system(h)
    fonts = read_fonts(h)
    topics = read_topics(h)

    def ttl(b, q):
        off, = struct.unpack_from('<i', b, q)
        title, q = cstr(b, q + 4)
        return (off, title), q
    titles = sorted(h.btree(h.file('|TTLBTREE'), ttl))
    if len(titles) != len(topics):
        raise ValueError('%d titles vs %d topics' % (len(titles), len(topics)))
    for t, (off, title) in zip(topics, titles):
        if title != t.title:
            raise ValueError('title order mismatch: %r vs %r' % (title, t.title))
        t.offset = off
    starts = [t.offset for t in topics]

    def topic_at(off):
        i = bisect_right(starts, off) - 1
        return topics[i] if i >= 0 else None

    def ctx(b, q):
        return struct.unpack_from('<ii', b, q), q + 8
    by_hash = {hv: topic_at(off) for hv, off in h.btree(h.file('|CONTEXT'), ctx)}

    m = h.file('|CTXOMAP')
    n, = struct.unpack_from('<h', m, 0)
    by_mapid = {}
    for i in range(n):
        mid, off = struct.unpack_from('<ii', m, 2 + 8 * i)
        by_mapid.setdefault(topic_at(off), []).append(mid)

    def kw(b, q):
        word, q = cstr(b, q)
        count, data_off = struct.unpack_from('<hi', b, q)
        return (word, count, data_off), q + 6
    kwdata = h.file('|KWDATA')
    keywords = []
    for word, count, data_off in h.btree(h.file('|KWBTREE'), kw):
        offs = struct.unpack_from('<%di' % count, kwdata, data_off)
        keywords.append((word, [topic_at(o) for o in offs if o != -1]))

    by_offset = {t.offset: t for t in topics}
    for t in topics:
        t.prev, t.next = (by_offset.get(o) for o in t._browse)

    return {'system': system, 'fonts': fonts, 'topics': topics, 'by_hash': by_hash,
            'by_mapid': by_mapid, 'keywords': keywords}


# ---------------------------------------------------------------------------------------------
# HTML
#
# Metrics: with old-style |FONT descriptors every paragraph metric is in half-points. Body text
# is 8pt Arial, so it is scaled to 1rem and one half-point becomes 1/16 rem -- every size keeps
# its proportion to the body text, at a size that is readable today.

SYMBOL = {'·': '•'}                     # Symbol-font code points actually used -> Unicode
# WinHelp font family -> one of the page's cross-platform stacks (defined in PAGE's :root).
FAMILIES = {1: 'var(--mono)', 2: 'var(--serif)', 3: 'var(--sans)'}
DEFAULT_TAB = 72                        # WinHelp's default tab stop interval, half-points


def rem(halfpoints):
    return '%grem' % round(halfpoints / 16, 4)


def units(halfpoints):
    """Indents, spacing and tab stops: in --u, which narrows on small screens."""
    return 'calc(%g*var(--u))' % halfpoints


def slugify(title, used):
    base = ''.join(c if c.isalnum() else '-' for c in title.lower().replace("'", ''))
    base = '-'.join(filter(None, base.split('-'))) or 'topic'
    slug, n = base, 2
    while slug in used:
        slug, n = '%s-%d' % (base, n), n + 1
    used.add(slug)
    return slug


class Renderer:
    def __init__(self, doc):
        self.doc = doc
        self.fonts = doc['fonts']
        self.para_classes = {}
        used = {'index', 'search', 'top'}
        for t in doc['topics']:
            t.anchor = slugify(t.title, used)
        # The most common text font is the page's body font, so its runs need no class.
        counts = {}
        for t in doc['topics']:
            font = None
            for p in t.nonscroll + t.paras:
                for it in p.items:
                    if it[0] == 'font':
                        font = it[1]
                    elif it[0] == 'text':
                        counts[font] = counts.get(font, 0) + len(it[1])
        self.body_font = max(counts, key=counts.get)

    def para_class(self, info, extra=()):
        key = (info['above'], info['below'], info['left'], info['right'], info['first'],
               info['align'])
        if key not in self.para_classes:
            self.para_classes[key] = 'p%d' % len(self.para_classes)
        return ' '.join((self.para_classes[key],) + tuple(extra))

    def css(self):
        out = []
        for i, f in enumerate(self.fonts):
            rules = ['font-size:%s' % rem(f['pt'] * 2)]
            if f['face'] != 'Symbol' and i != self.body_font:
                rules.append('font-family:%s' % FAMILIES.get(f['family'], 'inherit'))
            rules.append('font-weight:%s' % ('bold' if f['bold'] else 'normal'))
            rules.append('font-style:%s' % ('italic' if f['italic'] else 'normal'))
            if f['underline'] or f['dunder']:
                rules.append('text-decoration:underline')
            if f['smallcaps']:
                rules.append('font-variant:small-caps')
            out.append('.f%d{%s}' % (i, ';'.join(rules)))
        for (above, below, left, right, first, align), cls in self.para_classes.items():
            rules = []
            if above: rules.append('padding-top:%s' % units(above))
            if below: rules.append('padding-bottom:%s' % units(below))
            if left: rules.append('padding-left:%s' % units(left))
            if right: rules.append('padding-right:%s' % units(right))
            if first: rules.append('text-indent:%s' % units(first))
            if align != 'left': rules.append('text-align:%s' % align)
            out.append('.%s{%s}' % (cls, ';'.join(rules)))
        return '\n'.join(out)

    def link(self, kind, target):
        if kind == 'macro':
            raise ValueError('macro hotspots not implemented: %r' % target)
        if isinstance(target, dict):
            if target['file']:
                raise ValueError('jump into another help file not implemented: %r' % target)
            target = target['hash']
        topic = self.doc['by_hash'][target]
        cls = ' class="popup"' if kind == 'popup' else ''
        return '<a href="#%s"%s>' % (topic.anchor, cls)

    def paragraph(self, p, state):
        """Render one paragraph. state['font'] carries across paragraphs, as in WinHelp."""
        info = p.info
        stops = sorted(info['tabs'])
        # A line is a list of boxes: [start, end, align, html, right_html]. A tab closes the
        # current box at the next stop; text after a right tab sits right-aligned in the same
        # box, text after a center tab gets a box centred on its stop.
        lines = [[[info['left'] + info['first'], None, 'left', [], []]]]
        html_out = []

        def box():
            return lines[-1][-1]

        def put(s):
            b = box()
            (b[4] if b[2] == 'right-pending' else b[3]).append(s)

        def next_stop(x):
            for stop, kind in stops:
                if stop > x:
                    return stop, kind
            return (x // DEFAULT_TAB + 1) * DEFAULT_TAB, 0

        for it in p.items:
            kind = it[0]
            if kind == 'font':
                state['font'] = it[1]
            elif kind == 'text':
                f = state['font']
                s = it[1]
                if self.fonts[f]['face'] == 'Symbol':
                    s = ''.join(SYMBOL.get(c, c) for c in s)
                s = html.escape(s, quote=False).replace('  ', ' &nbsp;')
                put(s if f == self.body_font else '<span class="f%d">%s</span>' % (f, s))
            elif kind == 'nbsp':
                put('&nbsp;')
            elif kind == 'link':
                put(self.link(it[1], it[2]))
            elif kind == 'end':
                put('</a>')
            elif kind == 'br':
                lines.append([[info['left'], None, 'left', [], []]])
            elif kind == 'tab':
                b = box()
                if b[1] is not None:                    # box already closed (right/center)
                    if b[2] == 'right-pending':
                        b[2] = 'left'
                    stop, tkind = next_stop(b[1])
                    if tkind == 1:
                        lines[-1].append([b[1], stop, 'right-pending', [], []])
                    else:
                        lines[-1].append([stop, None, 'left', [], []])
                else:
                    stop, tkind = next_stop(b[0])
                    if tkind == 1:                      # right tab: shares this box
                        b[1], b[2] = stop, 'right-pending'
                    elif tkind == 2 and not b[3]:       # center tab on an empty box
                        b[1], b[2] = 2 * stop - b[0], 'center'
                    else:
                        b[1] = stop
                        lines[-1].append([stop, None, 'left', [], []])
        for n, line in enumerate(lines):
            if n:
                html_out.append('<br>')
            x = line[0][0]
            for start, end, align, left, right in line:
                inner = ''.join(left)
                if right:
                    inner += '<span class="tr">%s</span>' % ''.join(right)
                gap = start - x
                if end is None:
                    if gap > 0:
                        html_out.append('<span class="tc" style="min-width:%s"></span>' % units(gap))
                    html_out.append(inner)
                else:
                    style = 'min-width:%s' % units(end - start)
                    if gap > 0:
                        style += ';margin-left:%s' % units(gap)
                    if align == 'center':
                        style += ';text-align:center'
                    html_out.append('<span class="tc" style="%s">%s</span>' % (style, inner))
                    x = end
        body = ''.join(html_out)
        cls = self.para_class(info)
        if not body.strip():
            # An empty paragraph is a blank line in the current font's height.
            f = state['font']
            return '<p class="%s f%d"><br></p>' % (cls, f) if f is not None \
                else '<p class="%s"><br></p>' % cls
        return '<p class="%s">%s</p>' % (cls, body)

    def topic(self, t):
        state = {'font': None}
        ids = ''.join('<span id="ctx-%d"></span>' % m for m in sorted(self.doc['by_mapid'].get(t, [])))
        nav = []
        nav.append('<a href="#%s" title="Previous topic">&#9664;</a>' % t.prev.anchor if t.prev
                   else '<span>&#9664;</span>')
        nav.append('<a href="#%s" title="Next topic">&#9654;</a>' % t.next.anchor if t.next
                   else '<span>&#9654;</span>')
        head = ''.join(self.paragraph(p, state) for p in t.nonscroll)
        if not head:
            head = '<p class="title">%s</p>' % html.escape(t.title)
        body = '\n'.join(self.paragraph(p, state) for p in t.paras)
        return ('<section class="topic" id="%s">%s\n<header><nav class="browse">%s</nav>%s</header>'
                '\n%s\n</section>' % (t.anchor, ids, ''.join(nav), head, body))

    @staticmethod
    def opening(t, words=8):
        text = ''.join(it[1] for p in t.paras for it in p.items if it[0] == 'text')
        return ' '.join(text.split()[:words])

    def index(self):
        items = []
        for word, topics in self.doc['keywords']:
            if not topics:
                continue
            if len(topics) == 1:
                items.append('<li><a href="#%s">%s</a></li>' % (topics[0].anchor, html.escape(word)))
            else:
                # Some distinct topics share a title; tell them apart by their opening words.
                clash = len({t.title for t in topics}) < len(topics)
                subs = ''.join('<li><a href="#%s">%s</a>%s</li>' % (
                    t.anchor, html.escape(t.title),
                    ' <span class="hint">&mdash; %s&hellip;</span>' % html.escape(self.opening(t))
                    if clash else '') for t in topics)
                items.append('<li>%s<ul>%s</ul></li>' % (html.escape(word), subs))
        return ('<section class="topic" id="index"><header><p class="title">Index</p></header>\n'
                '<p><input type="search" id="kw" placeholder="Type a keyword to find" '
                'aria-label="Filter the index" autocomplete="off"></p>\n'
                '<ul class="kw">\n%s\n</ul>\n</section>' % '\n'.join(items))

    def page(self):
        system = self.doc['system']
        home = next(t for t in self.doc['topics'] if t.offset == system.get('contents', 0))
        topics = '\n'.join(self.topic(t) for t in self.doc['topics'])
        index = self.index()
        title = html.escape(system.get('title', 'Help'))
        return PAGE.format(title=title, home=home.anchor, css=self.css(),
                           body='\n'.join((topics, index, SEARCH)), script=SCRIPT)


PAGE = '''<!doctype html>
<!--
  RIPtel User's Guide -- converted from RIPTEL.HLP by _transform/scripts/hlp2html.py, then
  HAND-EDITED: this file is now the source. Re-running hlp2html.py would discard the edits.
  Installed next to RIPTEL.EXE (_transform/_inner/ overlay); opened by the patched app's Help
  (help_open in patch_riptel.py) and the installer's Help shortcut, in place of WinHelp.
-->
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
:root{{color-scheme:light dark;--u:.0625rem;
  --sans:system-ui,-apple-system,"Segoe UI",Roboto,"Noto Sans","Helvetica Neue","Liberation Sans",Arial,sans-serif;
  --serif:Georgia,Cambria,"Noto Serif","DejaVu Serif","Liberation Serif","Times New Roman",serif;
  --mono:ui-monospace,"Cascadia Mono",Menlo,Consolas,"Liberation Mono","DejaVu Sans Mono",monospace;
  --bg:#fff;--fg:#111;--muted:#666;--band:#f2f2ee;--line:#d8d8d0;
  --link:#0a6b2f;--popup:#0a6b2f}}
@media (prefers-color-scheme:dark){{:root{{--bg:#1b1b1d;--fg:#e8e8e6;--muted:#a0a0a0;
  --band:#26262a;--line:#3a3a40;--link:#6fd38f;--popup:#6fd38f}}}}
*{{box-sizing:border-box}}
html{{scroll-padding-top:3rem}}
body{{margin:0;background:var(--bg);color:var(--fg);font:1rem/1.4 var(--sans)}}
@media (max-width:40rem){{:root{{--u:.035rem}}}}
body>nav{{position:sticky;top:0;z-index:1;display:flex;gap:1.5rem;padding:.6rem 1rem;
  background:var(--band);border-bottom:1px solid var(--line)}}
body>nav a{{font-weight:bold}}
main{{max-width:48rem;margin:0 auto;padding:0 1rem 4rem}}
a{{color:var(--link)}}
a.popup{{text-decoration-style:dotted}}
p{{margin:0}}
.topic{{display:none}}
.topic:target,.topic:has(:target),
body:not(:has(:target)) #{home}{{display:block}}
.topic>header{{margin:0 -1rem 1rem;padding:.5rem 1rem;background:var(--band);
  border-bottom:1px solid var(--line)}}
.browse{{float:right;display:flex;gap:.25rem;margin-top:.25rem}}
.browse>*{{display:inline-block;min-width:2rem;padding:.1rem .4rem;text-align:center;
  border:1px solid var(--line);border-radius:4px;text-decoration:none}}
.browse>span{{color:var(--muted);opacity:.5}}
.title{{font-size:1.5rem;font-weight:bold}}
.tc{{display:inline-block;text-indent:0;vertical-align:top;padding-right:.3em}}
main p{{overflow-wrap:anywhere}}
.tr{{float:right}}
#kw{{width:100%;max-width:24rem;padding:.4rem .6rem;font:inherit}}
.kw{{padding-left:1.25rem}}
.kw ul{{padding-left:1.25rem}}
.hint{{color:var(--muted)}}
body.searching .topic{{display:none!important}}
body.searching #search{{display:block!important}}
#q{{width:100%;max-width:32rem;padding:.4rem .6rem;font:inherit}}
#status{{color:var(--muted);margin:.75rem 0}}
.results{{list-style:none;padding:0;margin:0}}
.results li{{padding:.6rem 0;border-bottom:1px solid var(--line)}}
.results a{{font-weight:bold}}
.results p{{color:var(--muted);margin-top:.15rem}}
mark{{background:#ffe27a;color:#111;border-radius:2px}}
{css}
</style>
</head>
<body>
<nav><a href="#{home}">Contents</a><a href="#index">Index</a><a href="#search">Search</a></nav>
<main>
{body}
</main>
<script>
{script}</script>
</body>
</html>
'''


# Full-text search lives at #search?q=terms. CSS :target cannot match that fragment, so the
# script toggles body.searching instead; every other fragment is still plain :target routing.
SEARCH = """<section class="topic" id="search"><header><p class="title">Search</p></header>
<p><input type="search" id="q" placeholder="Search the guide" aria-label="Search the guide"
 autocomplete="off"></p>
<noscript><p>Search needs JavaScript. The <a href="#index">Index</a> works without it.</p></noscript>
<p id="status" role="status"></p>
<ol class="results" id="results"></ol>
</section>"""

SCRIPT = r"""// The page works without this script; it adds the Index filter and full-text Search.
const $ = (id) => document.getElementById(id);
const norm = (s) => s.replace(/\s+/g, ' ').trim();

// Index filter
const kw = $('kw');
kw.addEventListener('input', () => {
  const q = kw.value.trim().toLowerCase();
  for (const li of document.querySelectorAll('.kw > li'))
    li.hidden = q !== '' && !li.textContent.toLowerCase().includes(q);
});

// Search: built once from the topics on the page.
const docs = [...document.querySelectorAll('section.topic')]
  .filter((s) => s.id !== 'index' && s.id !== 'search')
  .map((s) => {
    const head = s.querySelector('header').cloneNode(true);
    head.querySelector('.browse')?.remove();
    const body = [...s.children].filter((e) => e.tagName === 'P').map((e) => e.textContent).join(' ');
    const title = norm(head.textContent);
    const text = norm(body);
    return { id: s.id, title, text, ltitle: title.toLowerCase(), ltext: text.toLowerCase() };
  });

const escapeHtml = (s) => s.replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
const escapeRe = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

function count(hay, term) {
  let n = 0;
  for (let i = hay.indexOf(term); i !== -1; i = hay.indexOf(term, i + term.length)) n++;
  return n;
}

function highlight(text, terms) {
  const re = new RegExp('(' + terms.map(escapeRe).join('|') + ')', 'gi');
  return escapeHtml(text).replace(re, '<mark>$1</mark>');
}

function snippet(d, terms) {
  const at = Math.min(...terms.map((t) => d.ltext.indexOf(t)).filter((i) => i >= 0));
  if (!isFinite(at)) return d.text.slice(0, 160) + (d.text.length > 160 ? '…' : '');
  const from = Math.max(0, d.text.lastIndexOf(' ', Math.max(0, at - 60)));
  const to = Math.min(d.text.length, at + 120);
  return (from > 0 ? '…' : '') + d.text.slice(from, to).trim() + (to < d.text.length ? '…' : '');
}

function search(q) {
  const terms = [...new Set(q.toLowerCase().split(/\s+/).filter(Boolean))];
  const list = $('results');
  list.replaceChildren();
  if (!terms.length) { $('status').textContent = ''; return; }
  const hits = [];
  for (const d of docs) {
    let score = 0;
    for (const t of terms) {
      const inTitle = count(d.ltitle, t), inText = count(d.ltext, t);
      if (!inTitle && !inText) { score = 0; break; }
      score += inTitle * 10 + Math.min(inText, 10);
    }
    if (score) hits.push([score, d]);
  }
  hits.sort((a, b) => b[0] - a[0] || a[1].title.localeCompare(b[1].title));
  $('status').textContent = hits.length
    ? `${hits.length} topic${hits.length === 1 ? '' : 's'} found`
    : 'No topics found. Try fewer or shorter words, or browse the Index.';
  for (const [, d] of hits) {
    const li = document.createElement('li');
    li.innerHTML = `<a href="#${d.id}">${highlight(d.title, terms)}</a><p>${highlight(snippet(d, terms), terms)}</p>`;
    list.append(li);
  }
}

// Routing for #search / #search?q=...
const q = $('q');
function route() {
  const m = location.hash.match(/^#search(?:\?q=(.*))?$/);
  document.body.classList.toggle('searching', !!m);
  if (!m) return;
  const query = decodeURIComponent((m[1] || '').replace(/\+/g, ' '));
  if (q.value !== query) q.value = query;
  search(query);
  window.scrollTo(0, 0);
  q.focus();
}
q.addEventListener('input', () => {
  // replaceState: typing should not fill the Back history, only opening a result does.
  history.replaceState(null, '', '#search' + (q.value ? '?q=' + encodeURIComponent(q.value) : ''));
  search(q.value);
});
window.addEventListener('hashchange', route);
document.addEventListener('keydown', (e) => {
  const typing = /^(INPUT|TEXTAREA)$/.test(document.activeElement?.tagName);
  if (e.key === '/' && !typing && !e.ctrlKey && !e.metaKey && !e.altKey) {
    e.preventDefault();
    if (!location.hash.startsWith('#search')) location.hash = 'search';
    else q.focus();
  }
});
route();
"""


def dump(doc):
    print(doc['system'])
    for i, f in enumerate(doc['fonts']):
        print('font', i, f)
    for t in doc['topics']:
        print('=' * 78)
        print('%08x %s  macros=%s  mapids=%s' % (t.offset, t.title, t.macros,
                                                doc['by_mapid'].get(t, [])))
        for region, paras in (('NSR', t.nonscroll), ('', t.paras)):
            for p in paras:
                info = {k: v for k, v in p.info.items() if v}
                print(' %-3s %s' % (region, info))
                print('      ', p.items)


def main(argv):
    if argv and argv[0] == '--dump':
        dump(load(argv[1] if len(argv) > 1 else DEFAULT_IN))
        return
    force = '--force' in argv
    argv = [a for a in argv if a != '--force']
    src = Path(argv[0]) if argv else DEFAULT_IN
    dst = Path(argv[1]) if len(argv) > 1 else DEFAULT_OUT
    if dst.exists() and not force:
        raise SystemExit('%s exists and has been hand-edited since conversion; '
                         'pass --force to overwrite it' % dst)
    page = Renderer(load(src)).page()
    dst.write_text(page, encoding='utf-8', newline='\n')
    print('%s -> %s (%d bytes)' % (src, dst, len(page.encode('utf-8'))))


if __name__ == '__main__':
    main(sys.argv[1:])
