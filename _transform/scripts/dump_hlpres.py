#!/usr/bin/env python3
"""
Extract a TeleGrafix "RIPscrip Help File Resource" string table.

Despite the .HLP extension these are NOT WinHelp files -- they are TeleGrafix's own
indexed string tables, the same container family as riptel.pho. Of the three .HLP files
RIPtel ships, only RIPTEL.HLP is real WinHelp (magic 0x00035f3f):

  RIPTEL.HLP    347 KB  WinHelp 3.x/4.0     the actual user manual
  RIPSCRIP.HLP   38 KB  string resource     1194 strings: engine error messages AND the
                                            engine's internal function-name table
                                            (RIP_*, Device_*, picklist*, tvarProc*)
  MESSAGES.HLP   18 KB  string resource     163 strings: RIPtel UI prompts, dialog text,
                                            "Did You Know?" tips

Layout (little-endian):
  0x00  30 bytes  "\\x04 RIPscrip Help File Resource "  (title, \\x04-delimited)
  0x1e  2 bytes   0x04 0x0a
  0x20  2 bytes   0x1a 0x00                              DOS EOF + pad
  0x22  WORD      count  (= highest string id + 1; ids 0..15 are unused in both files)
  0x24  count x DWORD   absolute file offset of each string, 0 = id not defined
        64 bytes  reserved/padding
        ...       the NUL-terminated strings (8-bit, CP437/CP1252 era)

Usage:
  dump_hlpres.py <file.HLP> [--out FILE] [--grep SUBSTR]
"""
import sys, struct

TITLE = b' RIPscrip Help File Resource '
HDR_COUNT = 0x22
HDR_TABLE = 0x24


def parse(path):
    d = open(path, 'rb').read()
    if TITLE not in d[:0x20]:
        raise SystemExit("%s: not a RIPscrip Help File Resource "
                         "(WinHelp files start with magic 0x00035f3f)" % path)
    count = struct.unpack('<H', d[HDR_COUNT:HDR_COUNT+2])[0]
    out = []
    for i in range(count):
        off = struct.unpack('<I', d[HDR_TABLE+4*i:HDR_TABLE+4*i+4])[0]
        if not off or off >= len(d):
            continue
        end = d.find(b'\0', off)
        out.append((i, d[off:end if end >= 0 else len(d)].decode('cp1252', 'replace')))
    return count, out


def main():
    path = sys.argv[1]
    count, items = parse(path)
    grep = sys.argv[sys.argv.index('--grep')+1].lower() if '--grep' in sys.argv else None
    if grep:
        items = [(i, s) for i, s in items if grep in s.lower()]
    lines = ["%-5d %s" % (i, s.replace('\n', '\\n').replace('\r', '\\r')) for i, s in items]
    body = "# %s -- %d ids, %d defined\n" % (path, count, len(items)) + "\n".join(lines) + "\n"
    if '--out' in sys.argv:
        p = sys.argv[sys.argv.index('--out')+1]
        open(p, 'w', encoding='utf-8').write(body)
        print("wrote %d strings -> %s" % (len(items), p))
    else:
        sys.stdout.write(body)


if __name__ == '__main__':
    main()
