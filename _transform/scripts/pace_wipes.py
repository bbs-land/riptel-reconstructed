#!/usr/bin/env python3
"""Pace every WIPE*.FN with the corpus heartbeat, scaled by complexity.

$D(n)$ delays n/60 s. Duration is scaled linearly on the file's drawing-step count between two
anchors and clamped: the simple wipes (17 steps -- WIPE01, the fixed back-to-main-menu effect,
and WIPE00, the fixed menu-entry effect) land at MIN_S, the most complex (321 steps) at MAX_S.

Only lines that actually draw the effect get a tick: RIP_COPY_REGION (!|2C) and !|1g. Header
(!|J10 !|n2 !|M08 !|fZKQO), comments (!|!), the port switch (!|2s000) and the terminator are
skipped -- a pause on those would stall before or after the effect rather than during it.
WIPE.FN is excluded outright: it is not a wipe, it is the dispatcher that picks one at random.

Ticks are spread by integer accumulation so the total is exact and the spacing even.
Always regenerates from _original/, never from an already-patched copy.

Usage: pace_wipes.py <orig-icons> <dest-icons> [min-sec] [max-sec]
"""
import glob, os, sys

ORIG, DEST = sys.argv[1], sys.argv[2]
MIN_S = float(sys.argv[3]) if len(sys.argv) > 3 else 0.5
MAX_S = float(sys.argv[4]) if len(sys.argv) > 4 else 1.5
ESC = b'\x1b'
STEP = lambda l: l.startswith(b'!|2C') or l.startswith(b'!|1g')

files = [f for f in sorted(glob.glob(os.path.join(ORIG, 'WIPE*.FN')))
         if os.path.basename(f).upper() != 'WIPE.FN']
counts = {}
for f in files:
    counts[f] = sum(1 for l in open(f, 'rb').read().split(b'\r\n') if STEP(l))
REF = counts[os.path.join(ORIG, 'WIPE01.FN')]      # the back-to-main-menu wipe == MIN_S
HI = max(counts.values())
print('  %.2f s at %d steps (WIPE01, back-to-menu)  ->  %.2f s at %d steps' % (MIN_S, REF, MAX_S, HI))

for f in files:
    n = counts[f]
    t = MIN_S + (n - REF) / float(HI - REF) * (MAX_S - MIN_S)
    t = max(MIN_S, min(MAX_S, t))
    B = int(round(t * 60))
    lines = open(f, 'rb').read().split(b'\r\n')
    out, acc, got = [], 0, 0
    for l in lines:
        out.append(l)
        if STEP(l) and n:
            acc += B
            k, acc = acc // n, acc % n
            if k:
                out.append(b'!|1' + ESC + b'0000$D(' + str(k).encode() + b')$'); got += k
    open(os.path.join(DEST, os.path.basename(f)), 'wb').write(b'\r\n'.join(out))
    print('  %-11s %4d steps  %3d ticks  ~%.2f s' % (os.path.basename(f), n, got, got / 60.0))
