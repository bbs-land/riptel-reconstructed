#!/usr/bin/env python3
"""
Build the shippable payload in temp/staged/ from the pristine _original/files/ tree.

temp/ is .gitignore'd, so THIS SCRIPT is the durable definition of the deliverable --
temp/staged/ is a build output and may be deleted and regenerated at any time.

Steps:
  1. wipe temp/staged/ and copy _original/files/ into it byte-exact
  2. run the two patchers (RIPTEL.EXE, Ripscrip.dll) from _original/files/ into it
  3. LF -> CRLF the human-readable text files, and add license.txt / license.old.txt
  4. blank the demo phone book (riptel.pho)
  5. print the manifest + MD5s

Byte-exactness rules (see .gitattributes): binaries and DOS-era app data (.rip/.fn/.ini
templates/.bmp/.hlp/...) are copied verbatim; only the files listed in CRLF_FILES are
rewritten, and only their line endings change.

Usage:  stage.py [--out DIR]        (default: <repo>/temp/staged)
Needs the same keystone-engine venv as the patchers.
"""
import os, sys, shutil, hashlib, subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
SRC = os.path.join(REPO, '_original', 'files')
BOTH = os.path.join(REPO, '_transform', 'both')

# Files shipped as human-readable Windows text: stored LF in the repo, shipped CRLF.
# (Do NOT add app-data files here -- the INI templates are text the installer rewrites,
# but readme/license are what a user opens in Notepad.)
CRLF_FILES = ['readme.txt', 'RIPTEL.INI', 'RIPSCRIP.INI']

# Extra text files copied in from _transform/both/ (also LF -> CRLF).
EXTRA_TEXT = {
    'license.txt': os.path.join(BOTH, 'license.txt'),               # ISC + rights notice
    'license.old.txt': os.path.join(BOTH, 'license.original.txt'),  # the stock TeleGrafix EULA
    'PATCH.txt': os.path.join(REPO, 'PATCH.md'),                    # end-user changelog
}

# riptel.pho: keep the 150-byte "RIPterm Dialing Directory File" header and zero the entry
# count at offset 0x26, dropping the dead 1997 BBS entries.
PHO_HEADER_LEN = 0x96
PHO_COUNT_OFF = 0x26

SKIP = {'.gitkeep'}


def crlf(data):
    """Normalize line endings on BYTES, so the file's original 8-bit encoding survives
    untouched (readme.txt is DOS-era CP437/CP1252 and is not valid UTF-8)."""
    return data.replace(b'\r\n', b'\n').replace(b'\n', b'\r\n')


def md5(p):
    h = hashlib.md5()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 16), b''):
            h.update(b)
    return h.hexdigest()


def main():
    out = os.path.join(REPO, 'temp', 'staged')
    if '--out' in sys.argv:
        out = os.path.abspath(sys.argv[sys.argv.index('--out') + 1])

    # 1. clean copy of the pristine tree
    if os.path.exists(out):
        shutil.rmtree(out)
    shutil.copytree(SRC, out, ignore=lambda d, names: [n for n in names if n in SKIP])
    print("[stage] copied %s -> %s" % (os.path.relpath(SRC, REPO), os.path.relpath(out, REPO)))

    # 2. patched binaries, built from the pristine inputs (never from a previous stage)
    for script, name in (('patch_riptel.py', 'RIPTEL.EXE'),
                         ('patch_ripscrip.py', 'Ripscrip.dll')):
        subprocess.run([sys.executable, os.path.join(HERE, script),
                        os.path.join(SRC, name), os.path.join(out, name)],
                       check=True, stdout=subprocess.DEVNULL)
        print("[stage] patched %s" % name)

    # 3. text files -> CRLF (in Python; sed mangles this)
    for name in CRLF_FILES:
        p = os.path.join(out, name)
        data = crlf(open(p, 'rb').read())        # read fully BEFORE opening for write
        open(p, 'wb').write(data)
        print("[stage] CRLF %s (%d B)" % (name, len(data)))
    for name, src in EXTRA_TEXT.items():
        data = crlf(open(src, 'rb').read())
        open(os.path.join(out, name), 'wb').write(data)
        print("[stage] CRLF %s (%d B, from %s)" % (name, len(data), os.path.relpath(src, REPO)))

    # 4. blank the demo phone book
    p = os.path.join(out, 'riptel.pho')
    d = bytearray(open(p, 'rb').read()[:PHO_HEADER_LEN])
    d[PHO_COUNT_OFF] = 0
    open(p, 'wb').write(bytes(d))
    print("[stage] cleared riptel.pho (%d B header, entry count 0)" % len(d))

    # 5. manifest
    print("\n[stage] MD5:")
    for name in ('RIPTEL.EXE', 'Ripscrip.dll', 'Ctl3d32.dll'):
        print("  %-14s %s" % (name, md5(os.path.join(out, name))))
    n = sum(len(f) for _, _, f in os.walk(out))
    total = sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(out) for f in fs)
    print("\n[stage] %d files, %.1f MB -> %s" % (n, total / 1e6, out))


if __name__ == '__main__':
    main()
