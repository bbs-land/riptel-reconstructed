#!/usr/bin/env python3
"""
Build the shippable payload in temp/staged/ from the pristine _original/files/ tree.

temp/ is .gitignore'd, so THIS SCRIPT is the durable definition of the deliverable --
temp/staged/ is a build output and may be deleted and regenerated at any time.

Steps:
  0. read version.json and regenerate _transform/installer/version.nsh
  1. wipe temp/staged/ and copy _original/files/ into it byte-exact
  2. run the two patchers (RIPTEL.EXE, Ripscrip.dll) from _original/files/ into it
  3. LF -> CRLF the human-readable text files
  4. blank the demo phone book (riptel.pho)
  5. copy PATCH.md -> PATCH.txt, then apply the overlay trees (_both/ then inner/)
  6. print the manifest + MD5s

Byte-exactness rules (see .gitattributes): binaries and DOS-era app data (.rip/.fn/.ini
templates/.bmp/.hlp/...) are copied verbatim; only the files listed in CRLF_FILES and the
TEXT_EXT files inside the overlays are rewritten, and only their line endings change.

Overlays (step 5) are how you add or replace deliverable files without editing a script:
drop them into _transform/_both/ (ships beside the installer AND inside <INSTALLDIR>) or
_transform/_inner/ (only inside <INSTALLDIR>). Subdirectories are preserved and _inner/ wins.

Usage:  stage.py [--out DIR]        (default: <repo>/temp/staged)
Needs the same keystone-engine venv as the patchers -- `run/stage` sorts that out for you.
"""
import os, sys, shutil, hashlib, subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import buildversion
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
SRC = os.path.join(REPO, '_original', 'files')
BOTH = os.path.join(REPO, '_transform', '_both')

# Files shipped as human-readable Windows text: stored LF in the repo, shipped CRLF.
# (Do NOT add app-data files here -- the INI templates are text the installer rewrites,
# but readme/license are what a user opens in Notepad.)
# NOTE: RIPTEL.INI is deliberately absent -- it is in SKIP (see below) and replaced by
# _transform/_inner/RIPtel.ini. RIPSCRIP.INI is copied then overridden by _inner/ as well;
# it stays here so the step still works if that overlay is ever removed.
CRLF_FILES = ['readme.txt', 'RIPSCRIP.INI']

# Overlay trees, applied IN ORDER over the patched payload; later wins. Each is copied
# verbatim (recursively, preserving subdirectories) except that text files are LF -> CRLF.
#   _transform/_both/  — ships BOTH beside the installer and inside <INSTALLDIR>
#   _transform/_inner/ — ships only inside <INSTALLDIR>
# Drop a file into either to add or replace anything in the deliverable without touching a
# script; `_inner/` overrides `_both/`, and both override the patched _original/ payload.
#
# _transform/_outer/ is the third sibling and is DELIBERATELY NOT STAGED. Those files ship only
# beside the installer and are never installed, so adding it to OVERLAYS would be a bug.
# The distribution zip (still TODO) = generated installer + _both/ + outer/; _inner/ reaches the
# user only inside the installer payload.
OVERLAYS = [os.path.join(BOTH), os.path.join(REPO, '_transform', '_inner')]

# Copied in by hand because it is generated elsewhere in the repo, not a static overlay file.
# Applied before the overlays, so a _inner/PATCH.txt would still win.
GENERATED_TEXT = {'PATCH.txt': os.path.join(REPO, 'PATCH.md')}   # end-user changelog

# Extensions treated as Windows text in the overlays (LF -> CRLF). Everything else is
# byte-exact, so binaries can be dropped into the overlay trees safely.
TEXT_EXT = {'.txt', '.md', '.ini', '.nfo', '.diz', '.bat', '.cmd'}

# riptel.pho: keep the 150-byte "RIPterm Dialing Directory File" header and zero the entry
# count at offset 0x26, dropping the dead 1997 BBS entries.
PHO_HEADER_LEN = 0x96
PHO_COUNT_OFF = 0x26

# RIPTEL.INI: the stock template is NOT shipped. The EXE uses BOTH spellings internally
# (RIPtel.ini and RIPTEL.INI); on Windows that is one file, but on a case-sensitive
# filesystem two rival copies appear and the app reads whichever matches exactly, which
# produced stale-settings bugs that looked like rendering faults. Ship exactly one, named
# the way the app writes it -- _transform/_inner/RIPtel.ini.
#
# RIPTEL.HLP: replaced by _transform/_inner/riptel.help.html (hlp2html.py). The patched EXE never
# opens it -- every WinHelpA call goes to help_open (patch_riptel.py) -- and Windows 10/11 have no
# WinHelp viewer anyway. RIPSCRIP.HLP / MESSAGES.HLP are NOT help files (TeleGrafix string tables
# the app and engine read at runtime) and must keep shipping.
SKIP = {'.gitkeep', 'RIPTEL.INI', 'RIPTEL.HLP'}


def crlf(data):
    """Normalize line endings on BYTES, so the file's original 8-bit encoding survives
    untouched (readme.txt is DOS-era CP437/CP1252 and is not valid UTF-8)."""
    return data.replace(b'\r\n', b'\n').replace(b'\n', b'\r\n')


def copy_text_or_binary(src, dst):
    """Copy one file, converting line endings only if it looks like Windows text.
    Returns (bytes_written, converted)."""
    data = open(src, 'rb').read()
    conv = os.path.splitext(src)[1].lower() in TEXT_EXT
    if conv:
        data = crlf(data)
    d = os.path.dirname(dst)
    if d:
        os.makedirs(d, exist_ok=True)
    open(dst, 'wb').write(data)
    return len(data), conv


def apply_overlay(src_root, out, label):
    """Copy src_root recursively over out, overwriting. Reports each file and whether it
    replaced something already staged, so an accidental shadow is never silent."""
    if not os.path.isdir(src_root):
        print("[stage] overlay %s: %s does not exist, skipped"
              % (label, os.path.relpath(src_root, REPO)))
        return 0
    n = 0
    for root, _, files in os.walk(src_root):
        for name in sorted(files):
            if name in SKIP:
                continue
            src = os.path.join(root, name)
            rel = os.path.relpath(src, src_root)
            dst = os.path.join(out, rel)
            existed = os.path.exists(dst)
            size, conv = copy_text_or_binary(src, dst)
            print("[stage] overlay %-5s %-18s %6d B%s%s"
                  % (label, rel, size, "  CRLF" if conv else "",
                     "  (REPLACES staged file)" if existed else ""))
            n += 1
    if not n:
        print("[stage] overlay %s: empty" % label)
    return n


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

    # 0. version.json -> the NSIS include the installer reads (the patchers import
    #    buildversion directly, so they need nothing here)
    v = buildversion.load()
    print("[stage] version %s (%s)" % (v['version'], buildversion.version_number(v)))
    print("[stage] wrote %s" % os.path.relpath(buildversion.write_nsh(), REPO))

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

    # 2b. terminal font container: add a stage-sized resolution to RIPscrip.maf.
    #     Without it the engine finds no MicroANSI font for the 1280x960 stage and falls
    #     back to the incomplete TrueType face -- no CP437 control range, no box drawing.
    #     Paired with the whitelist patch in patch_ripscrip.py; both halves are required.
    maf = os.path.join('FONTS', 'RIPscrip.maf')
    subprocess.run([sys.executable, os.path.join(HERE, 'make_maf.py'),
                    os.path.join(SRC, maf), os.path.join(out, maf)],
                   check=True, stdout=subprocess.DEVNULL)
    print("[stage] rebuilt %s (+1280x960 fonts)" % maf)

    # 3. text files -> CRLF (in Python; sed mangles this)
    for name in CRLF_FILES:
        p = os.path.join(out, name)
        data = crlf(open(p, 'rb').read())        # read fully BEFORE opening for write
        open(p, 'wb').write(data)
        print("[stage] CRLF %s (%d B)" % (name, len(data)))

    # 4. blank the demo phone book
    p = os.path.join(out, 'riptel.pho')
    d = bytearray(open(p, 'rb').read()[:PHO_HEADER_LEN])
    d[PHO_COUNT_OFF] = 0
    open(p, 'wb').write(bytes(d))
    print("[stage] cleared riptel.pho (%d B header, entry count 0)" % len(d))

    # 5. generated text, then the overlay trees -- _both/ first, _inner/ last, later wins.
    #    Anything after this point can be replaced by dropping a file into _transform/_inner/.
    for name, src in GENERATED_TEXT.items():
        size, _ = copy_text_or_binary(src, os.path.join(out, name))
        print("[stage] CRLF %s (%d B, from %s)" % (name, size, os.path.relpath(src, REPO)))
    for path in OVERLAYS:
        apply_overlay(path, out, os.path.basename(path.rstrip(os.sep)))

    # 6. guard rails -- these caught real shipping bugs, so they are asserted every build
    #    (a) no unsubstituted {INSTALLDIR} token survives in any shipped text file, and
    #    (b) no shipped INI names a directory. The patched binaries derive the install dir
    #        and the Downloads folder at runtime, but an explicit key BEATS that default:
    #        a stray Path=C:\RIPtel re-pins the install, and moving the folder then fails
    #        with "Can't open help file MESSAGES.HLP".
    LOCATION_KEYS = {'path', 'downloaddir', 'uploaddir', 'dllpath'}
    for root, _, files in os.walk(out):
        for name in files:
            fp = os.path.join(root, name)
            if os.path.splitext(name)[1].lower() not in ('.ini', '.txt'):
                continue
            if b'{INSTALLDIR}' in open(fp, 'rb').read():
                raise SystemExit("[stage] unsubstituted {INSTALLDIR} in %s" % name)
            if name.lower().endswith('.ini'):
                for line in open(fp, encoding='latin-1'):
                    if line.split('=', 1)[0].strip().lower() in LOCATION_KEYS:
                        raise SystemExit("[stage] location key in %s: %s"
                                         % (name, line.strip()))
    assert not os.path.exists(os.path.join(out, 'RIPTEL.INI')), \
        "RIPTEL.INI must not ship -- see SKIP"
    assert not os.path.exists(os.path.join(out, 'RIPTEL.HLP')), \
        "RIPTEL.HLP must not ship -- riptel.help.html replaces it, see SKIP"
    for req in ('RIPtel.ini', 'RIPSCRIP.INI', 'INSTALL.txt', 'riptel.help.html',
                'RIPSCRIP.HLP', 'MESSAGES.HLP'):
        assert os.path.exists(os.path.join(out, req)), "missing %s (from _transform/_inner/)" % req
    print("[stage] checks: no {INSTALLDIR}, no location keys, one INI spelling")

    # 7. manifest
    print("\n[stage] MD5:")
    for name in ('RIPTEL.EXE', 'Ripscrip.dll', 'Ctl3d32.dll'):
        print("  %-14s %s" % (name, md5(os.path.join(out, name))))
    n = sum(len(f) for _, _, f in os.walk(out))
    total = sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(out) for f in fs)
    print("\n[stage] %d files, %.1f MB -> %s" % (n, total / 1e6, out))


if __name__ == '__main__':
    main()
