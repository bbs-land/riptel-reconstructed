# RIPtel 3.1 — Installer Analysis (`_original/installer/RTEL3100.EXE`)

Reverse-engineered manifest of what the original installer does, captured for the purpose of
building a replacement installer that targets `%LocalAppData%\Programs\RIPtel`.

**Sources of truth used** (all findings below are fully captured in this document)

1. `dirs/before/` vs `dirs/after/` Wine-bottle diff (filesystem + `system.reg` / `user.reg` / `userdef.reg`)
2. `dirs/after/drive_c/Program Files (x86)/RIPTEL/INSTALL.LOG` — the installer's own uninstall journal,
   which records every file copy, directory creation, INI write, registry write and shortcut
3. Static inspection of `RTEL3100.EXE`, `RIPTEL.EXE` and `Ripscrip.dll`

> **Note:** the `dirs/before/` and `dirs/after/` Wine bottles have been **removed from the repo**
> now that their findings are captured here. All `dirs/…` paths below are **historical provenance**
> — the shell snippets that read them are recorded for reference and are no longer runnable as-is
> (the extracted payload itself lives in `_original/files/`).

---

## 1. Installer identity

| Property | Value |
|---|---|
| File | `_original/installer/RTEL3100.EXE` |
| Size | 1,444,258 bytes |
| MD5 | `2e91e9e1d737ba505cdf525246fe1411` |
| SHA-256 | `35f6ebc9e1181a4b1fe00193d2afd490cbfa6219432c1040adaa1bc783898a6b` |
| Format | **NE (16-bit Windows 3.x) executable** |
| Toolkit | **Wise Installation System** (symbols `WiseMain`, `GLBSInstall`, temp pattern `\~GLC%04x.TMP`) |
| Install title | `RIPtel 3.1 Visual Telnet Installation` |
| Payload | ~246 raw-DEFLATE streams; file names live in the compressed Wise script, not in plaintext |

Note the split personality: the **installer** is 16-bit NE (so it could run under Windows 3.1),
but the **application it installs is 32-bit PE**. Any replacement installer only needs to handle
the 32-bit payload.

`FILE_ID.DIZ` confirms the shareware model this project is removing: *"Evaluation version 60 days."*

> `riptel.msi` in the project root is a **different, later package** — an InstallShield 2010 repack by
> PC Micro dated 2016-06-12. It is not the subject of this analysis.

---

## 2. Install footprint summary

| Location | Files | Bytes |
|---|---:|---:|
| `<INSTALLDIR>\` (root) | 8 | 995,078 |
| `<INSTALLDIR>\FONTS\` | 19 | 855,075 |
| `<INSTALLDIR>\ICONS\` | 234 | 869,746 |
| `<INSTALLDIR>\Files\` | 0 (created empty) | — |
| `%WINDIR%\Fonts\Ripscrip.ttf` | 1 | 67,800 |
| `%WINDIR%\SYSTEM32\Ripscrip.dll` | 1 | 592,896 |
| `%WINDIR%\Riptel.ini`, `%WINDIR%\RIPscrip.ini` | 2 | ~470 |
| Shortcuts (`.lnk`) | 4 | — |
| **Total** | **269** | **≈ 3.4 MB** |

The before/after diff accounts for exactly these 269 files — nothing else was touched.

---

## 3. Files installed

### 3.1 `<INSTALLDIR>\` root (8 files)

| File | Size | Date | MD5 |
|---|---:|---|---|
| `RIPTEL.EXE` | 548,352 | 1997-10-21 | `3e343f3358b7aa7e4d157b8bff6fa75d` |
| `RIPTEL.HLP` | 347,178 | 1997-10-18 | `e71da446b08573b8237e5e3d3efc7082` |
| `RIPSCRIP.HLP` | 38,223 | 1996-10-25 | `2952575755e0eea2f1387b6399cb8f09` |
| `MESSAGES.HLP` | 18,780 | 1997-10-11 | `92e51d365d36359492ef6d0b1124f6e1` |
| `RIPSCRIP.RES` | 10,490 | 1996-11-13 | `4f76cf28f81d61a4c0547b7da03409d2` |
| `readme.txt` | 9,548 | 1997-10-18 | — |
| `riptel.pho` | 4,950 | 1997-03-18 | `d0ee1ad76fb60b2a221073166d688d08` |
| `INSTALL.LOG` | 17,557 | (generated) | — |

`INSTALL.LOG` is written *by* the installer as its uninstall journal — it is not shipped content
and a replacement installer need not reproduce it.

`readme.txt` is plain ISO-8859 text with CRLF despite the ReadMe shortcut launching it via `WRITE.EXE`.

### 3.2 `<INSTALLDIR>\FONTS\` (19 files)

Copied in this order:

```
RIPscrip.maf
BRUSH.RFF  COBB.RFF  DEFAULT.RFF  DIXON.RFF  EUREKA.RFF  MARIN.RFF  OAKLAND.RFF  SYMBOL.RFF
BOLD.CHR  EURO.CHR  GOTH.CHR  LCOM.CHR  LITT.CHR  SANS.CHR  SCRI.CHR  SIMP.CHR  TRIP.CHR  TSCR.CHR
```

`.CHR` files are Borland BGI stroked fonts; `.RFF` are RIPscrip raster font files; `RIPscrip.maf`
is the MicroANSI font file (`RIPterm v2.0 MicroANSI Font File` header, contains 640x480 / 800x600 /
1024x768 / 799x599 / 1023x767 variants).

### 3.3 `<INSTALLDIR>\ICONS\` (234 files)

Demo/asset content. Breakdown by extension:

| Ext | Count | Ext | Count | Ext | Count |
|---|---:|---|---:|---|---:|
| `.BMP` | 102 | `.DEF` | 7 | `.EXT` | 4 |
| `.FN` | 48 | `.RET` | 6 | `.ENT` | 4 |
| `.RIP` | 35 | `.MSE` | 5 | `.COL` | 3 |
| `.JPG` | 7 | `.BMH` | 5 | `.MNU` | 4 |
| | | | | `.TXT` | 4 |

Full ordered list is recoverable from `INSTALL.LOG`:

```bash
grep 'RIPTEL\\ICONS\\' "dirs/after/drive_c/Program Files (x86)/RIPTEL/INSTALL.LOG" | sed 's/.*ICONS\\//'
```

### 3.4 Files placed outside the install directory

| Target | Notes |
|---|---|
| `%WINDIR%\Fonts\Ripscrip.ttf` | 67,800 bytes, dated 1997-01-13. TrueType font, also registered (§5). |
| `%WINDIR%\SYSTEM32\Ripscrip.dll` | 592,896 bytes, dated 1997-10-16. 32-bit PE DLL, the RIPscrip rendering engine. Landed in `syswow64` in the Wine bottle because the prefix is 64-bit. |
| `%WINDIR%\SYSTEM32\Ctl3d32.dll` | **Shipped but skipped in this capture** — log says `Date/Time: Following file not copied.` because Wine already provides a newer `ctl3d32.dll`. On a clean 1997-era system it *would* be installed. See §7.2. |
| `%WINDIR%\Riptel.ini` | Copied as a stock file, then patched in place (§4.1). |
| `%WINDIR%\RIPscrip.ini` | Created from scratch by the installer (§4.2). |

---

## 4. INI files

Both INIs are read with `GetPrivateProfileString`/`GetPrivateProfileInt` using **bare file names**
(`RIPTEL.INI`, `RIPSCRIP.INI`), which Windows resolves relative to `%WINDIR%`. This is the single
biggest portability problem in the package — see §7.1.

### 4.1 `%WINDIR%\Riptel.ini`

Shipped as a stock file, then four keys are rewritten by the installer. Final state after a
`C:\Program Files (x86)\RIPTEL` install:

```ini
[setup]
PhoneDisplay=0
ScreenDisplay=0
ShowTips=1
TerminalEmulation=0
EndOfLine=0
WordWrap=1
LocalEcho=0
BackspaceMode=1
BackspaceSends=0
DataSecurity=1
ErrorLevel=2
ScrollbackSizeInK=100
IconPath=
DownloadDir=C:\Program Files (x86)\RIPTEL\Files
UploadDir=C:\Program Files (x86)\RIPTEL\Files
Path=C:\Program Files (x86)\RIPTEL
WebBrowser="C:\windows\system32\winebrowser.exe" "%1"
```

Installer-written keys (everything else is shipped defaults):

| Key | Value |
|---|---|
| `[setup] Path` | `<INSTALLDIR>` |
| `[setup] DownloadDir` | `<INSTALLDIR>\Files` |
| `[setup] UploadDir` | `<INSTALLDIR>\Files` |
| `[setup] WebBrowser` | detected default browser command, `"<browser>" "%1"` |

The `WebBrowser` value above is a **Wine artifact** (`winebrowser.exe`). On real Windows the
installer probes for the registered browser. A replacement installer should either resolve the
current default browser or omit the key.

### 4.2 `%WINDIR%\RIPscrip.ini`

Created new by the installer:

```ini
[CONFIG]
AUDIO=TRUE
[PATHS]
DLLPATH=C:\Program Files (x86)\RIPTEL
```

| Key | Value |
|---|---|
| `[CONFIG] AUDIO` | `TRUE` |
| `[PATHS] DLLPATH` | `<INSTALLDIR>` |

`Ripscrip.dll` reads both keys (`CONFIG`/`AUDIO`, `PATHS`/`DLLPATH` are present as literals in the DLL).

---

## 5. Registry changes

Only five values. Everything else in the bottle diff is unrelated Wine noise (audio-device
enumeration under `MMDevices`, `winepulse.drv` GUIDs, HID/display `Enum` timestamps).

| Hive | Key | Value name | Data |
|---|---|---|---|
| HKLM | `SOFTWARE\Classes\telnet\shell\command` | *(default)* | `C:\PROG~5P2\RIPTEL\RIPtel.exe %1` |
| HKLM | `SOFTWARE\Classes\telnet\shell\open\command` | *(default)* | `C:\PROG~5P2\RIPTEL\RIPtel.exe %1` |
| HKLM | `SOFTWARE\Microsoft\Windows\CurrentVersion\Fonts` | `ripscrip` | `ripscrip.ttf` |
| HKLM | `SOFTWARE\Microsoft\Windows\CurrentVersion\SharedDLLs` | `C:\windows\SYSTEM32\Ripscrip.dll` | `dword:00000001` |
| HKCU | `Software\Netscape\Netscape Navigator\Viewers` | `Telnet` | `C:\PROG~5P2\RIPTEL\RIPtel.exe` |

Purpose: register RIPtel as the `telnet://` protocol handler (both the legacy `telnet\shell\command`
form and the modern `shell\open\command` form), register the RIPscrip TrueType font, mark
`Ripscrip.dll` as a shared DLL with refcount 1, and register as Netscape Navigator's Telnet viewer.

**`PROG~5P2` is a Wine-generated 8.3 short name** for `Program Files (x86)`. On real Windows this
would be `PROGRA~2`. The 16-bit Wise installer can only emit 8.3 paths for these `RegDB` writes,
which is why they are short-name rather than long-name. A replacement installer should write full
long paths (quoted where they contain spaces).

### 5.1 What is *not* registered

- **No uninstall entry.** No `SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*` key, and no
  `UNWISE.EXE` is copied. `INSTALL.LOG` is written in Wise's uninstall-journal format but nothing
  is ever wired up to consume it. The product cannot be uninstalled through Add/Remove Programs.
- No file-type/extension associations (`.RIP` etc.).
- No `App Paths` entry.
- No services, COM registration, or self-registering DLLs.

---

## 6. Shortcuts

Directory created: `%APPDATA%\Microsoft\Windows\Start Menu\Programs\RIPtel Visual Telnet\`
(the log shows this as the per-user Start Menu, not All Users).

| Shortcut | Target | Arguments | Working dir |
|---|---|---|---|
| `Start Menu\…\RIPtel Visual Telnet\RIPtel Visual Telnet.lnk` | `<INSTALLDIR>\RIPTEL.EXE` | — | — |
| `Start Menu\…\RIPtel Visual Telnet\RIPtel Visual Telnet Help.lnk` | `%WINDIR%\SYSTEM32\WINHLP32.EXE` | `RIPTEL.HLP` | `<INSTALLDIR>` |
| `Start Menu\…\RIPtel Visual Telnet\RIPtel ReadMe.lnk` | `%WINDIR%\SYSTEM32\WRITE.EXE` | `README.TXT` | `<INSTALLDIR>` |
| `Desktop\RIPtel Visual Telnet.lnk` | `<INSTALLDIR>\RIPTEL.EXE` | — | `<INSTALLDIR>` |

Notes:

- The Help and ReadMe shortcuts pass a **bare filename** as the argument and rely on the working
  directory to resolve it. Any replacement must keep the working directory set, or switch to full paths.
- No custom icon is set on any shortcut (`ICON` field empty) — they inherit the target's icon.
- Only `RIPTEL.HLP` gets a Help shortcut. `RIPSCRIP.HLP` and `MESSAGES.HLP` are installed but
  unreachable from the Start Menu — worth adding in the replacement installer.
- `WINHLP32.EXE` does not ship with Windows Vista and later; the Help shortcut is dead on modern
  Windows unless the `.HLP` files are converted (planned separately) or the KB917607 shim is present.
  **Resolved 2026-10-06:** `RIPTEL.HLP` → `riptel.help.html` (`hlp2html.py`), opened by the patched
  app (`help_open`) and the new installer's shortcut; `RIPTEL.HLP` is no longer staged (stage.py
  SKIP) and no help registration is needed.

---

## 7. Consequences for the replacement installer

### 7.1 The INI location problem (primary driver for relocating the app)

> ⚠ **SUPERSEDED (2026-09-04) — this is now fixed in the binary.** Everything below describes the
> *stock* behaviour and the decision taken before the patch existed; keep it for the analysis, but
> the conclusion no longer holds. The patched build resolves both INIs **next to `RIPTEL.EXE`**:
> `patch_riptel.py` / `patch_ripscrip.py` wrap `GetPrivateProfileStringA` / `GetPrivateProfileIntA`
> / `WritePrivateProfileStringA` and rewrite `lpFileName` to `<dir of RIPTEL.EXE>\<name>`, built at
> runtime from `GetModuleFileNameA(NULL, ...)` — which is exactly the "far more invasive" option
> rejected below, and it turned out to be contained (three small stdcall stubs per binary plus
> call-site redirects). `[setup] Path`, `DownloadDir`/`UploadDir` and `[PATHS] DLLPATH` now default
> to the install directory and the user's Downloads folder as well.
>
> **Consequences for the installer:** it no longer needs to seed anything into `%WINDIR%` **or**
> `%LocalAppData%\VirtualStore\Windows\`, and it must **not** write `Path` / `DownloadDir` /
> `UploadDir` / `DLLPATH` into the shipped INI — an explicit key beats the runtime default and
> re-pins the install to one directory. `VirtualStore` is no longer involved at all (verified:
> `%WINDIR%` stays empty and no VirtualStore copy appears after a full run).
> The "do not add a manifest" advice below is now moot for the INIs, though still harmless.
> Full detail: `research/reverse-engineering.md`, the profile-API wrapper section.

`RIPTEL.EXE` and `Ripscrip.dll` both call `GetPrivateProfileString`/`WritePrivateProfileString`
with the bare names `RIPTEL.INI` and `RIPSCRIP.INI`, so Windows resolves them to `%WINDIR%`.
Writing there requires administrator rights on any modern Windows.

Because `RIPTEL.EXE` is a 1997 binary with **no application manifest**, Windows applies UAC
file virtualization to it: writes to `C:\Windows\RIPtel.ini` are silently redirected to
`%LocalAppData%\VirtualStore\Windows\RIPtel.ini`, and reads fall back to the same place. So the app
does work unelevated — but its settings land somewhere invisible, and a per-machine INI written by
an elevated installer will shadow it in confusing ways.

**DECISION (implemented): seed the INIs into `%LocalAppData%\VirtualStore\Windows\`.**

The binary-patch alternative was investigated and rejected. The INI names are compiled into
`RIPTEL.EXE` as bare filenames — `RIPtel.ini` (`0x43ea54`, 8 call sites), `RIPTEL.INI`
(`0x43f358`), `RIPSCRIP.INI` (`0x43f46c`, and again in `Ripscrip.dll`). `GetPrivateProfileString`
resolves any name that is not a *full path* to `%WINDIR%`, so neither a bare name nor an
`.\`-relative name would point at the app directory; only a full absolute path would, and that path
is per-install and cannot be baked into the shipped binary. Patching to read from the app dir would
require injecting a runtime `GetModuleFileName`-based path build — far more invasive than the crack
patches — for no benefit over virtualization.

Virtualization gives an admin-free, per-user, self-consistent result: `RIPTEL.EXE` has **no
manifest** (confirmed), so on Windows 7+ its `C:\Windows\*.INI` reads and writes redirect to
`%LocalAppData%\VirtualStore\Windows\`. The installer seeds the (path-substituted) INI templates
there so the very first read already sees correct values. **Verified end-to-end** (see §11.5): the
app read `[setup] Path` from the seeded INI, found `MESSAGES.HLP`, and connected to a live RIP BBS.

Rejected alternatives, for the record:
- **External manifest** (`RIPTEL.EXE.manifest`, `asInvoker`) — adding *any* manifest **disables**
  virtualization, which would break the INI writes it depends on. Do not add one.
- **Binary-patch to app-dir path** — not *statically* expressible (see above). ⚠ This was
  later **implemented dynamically** and is the shipped behaviour; see the superseding note at
  the top of this section.

### 7.2 DLL placement

`RIPTEL.EXE` statically imports:

```
KERNEL32.dll  USER32.dll  GDI32.dll  comdlg32.dll  WINMM.dll  WSOCK32.dll
RIPSCRIP.dll  CTL3D32.dll
```

`Ripscrip.dll` in turn imports only `KERNEL32 / USER32 / GDI32 / WINMM`.

- **`RIPSCRIP.dll`** — install it **next to `RIPTEL.EXE`** in `%LocalAppData%\Programs\RIPtel`
  rather than into `SYSTEM32`. The application directory is searched first for statically-imported
  non-KnownDLLs, so this works and needs no elevation. Drop the `SharedDLLs` refcount entry.
- **`CTL3D32.dll`** — **not present on Windows Vista and later.** It is inside `RTEL3100.EXE` but was
  skipped in this capture only because Wine ships its own. The replacement installer **must** ship it,
  or the app will fail to start on modern Windows with a missing-DLL error. This is the most likely
  hard failure of a naive repack. **It also refuses to run from the application directory unless
  patched — see §7.2.1.**
- **`WSOCK32.dll`** is still present on modern Windows as a shim over `ws2_32`; no action needed.

#### 7.2.1 CTL3D32 enforces its own install location (verified)

CTL3D32 v2.31 checks at startup that it was loaded from the Windows system directory. Dropping the
stock DLL next to `RIPTEL.EXE` produces a hard modal error and the app never opens a window:

> This application uses CTL3D32.DLL, which has not been correctly installed.
> CTL3D32.DLL must be installed in the Windows system directory.

Verified empirically in a `win7` Wine prefix with `ctl3d32` removed from `system32`/`syswow64` and
`WINEDLLOVERRIDES=ctl3d32=n` (native only), so the app-directory copy was the only one loadable.
The `[Ctl3d] Ctl3d_RunAlways=1` WIN.INI setting **does not** bypass it — tested, error unchanged.

The check lives at RVA `0x5F002274` and reads:

```asm
5f002254: push $0x104              ; MAX_PATH
5f00225a: call *0x5f00d220         ; GetSystemDirectoryW(buf, MAX_PATH)
5f00226b: push $0x5f005000         ; this module's own directory
5f002270: call *%esi               ; case-insensitive compare
5f002272: test %eax,%eax
5f002274: je   0x5f0022b2          ; equal -> location OK, continue
                                   ; else fall through to the GetWindowsDirectoryW
5f002296: ...                      ; compare, then the MessageBox
```

**Resolution: a one-byte patch** turning the first conditional branch into an unconditional one, so
the "location is acceptable" path is always taken:

| | |
|---|---|
| File offset | `0x1674` (`.text` file off `0x400`, VMA `0x5F001000` → RVA `0x5F002274`) |
| Before | `74 3c`  (`je 0x5f0022b2`) |
| After | `EB 3c`  (`jmp 0x5f0022b2`) |

```python
d = bytearray(open('Ctl3d32.dll','rb').read())
assert d[0x1674:0x1676] == b'\x74\x3c'
d[0x1674] = 0xEB
open('Ctl3d32.dll','wb').write(d)
```

| Build | MD5 | Size |
|---|---|---|
| Pristine, as extracted from `RTEL3100.EXE` @ `0x27F32` | `89cf6af0a2a1cfebc82851c20852c121` | 27,136 |
| **Patched — this is what `_original/files/Ctl3d32.dll` contains** | `656243be2af4d9bd0214ede0e53e34ff` | 27,136 |

Re-verified after patching: with **no `ctl3d32.dll` anywhere in `system32` or `syswow64`** and the
patched copy app-local, `RIPTEL.EXE` starts and behaves identically to a system-directory install.
This is what makes an admin-free per-user install in `%LocalAppData%\Programs\RIPtel` possible at all.

The patch is safe on Windows 7+ for a second reason: since Windows 95 the OS draws 3D controls
natively, so CTL3D's own effects are redundant — the DLL only has to load and satisfy the import.

### 7.3 Writable directories

The app writes into its own directory, which is why the move to `%LocalAppData%\Programs\RIPtel`
is required. Directories that must exist and be writable:

- `<INSTALLDIR>` itself (the app writes there)
- `<INSTALLDIR>\Files` — the `DownloadDir` / `UploadDir` target, created empty by the installer

### 7.4 Path values to rewrite

Every `C:\Program Files (x86)\RIPTEL` and `C:\PROG~5P2\RIPTEL` occurrence becomes
`%LocalAppData%\Programs\RIPtel`:

- `RIPtel.ini` → `[setup] Path`, `DownloadDir`, `UploadDir`
- `RIPscrip.ini` → `[PATHS] DLLPATH`
- Registry → both `telnet\...\command` values and the Netscape `Viewers\Telnet` value.
  These should move from **HKLM to HKCU** (`HKCU\Software\Classes\telnet\shell\open\command`) since
  a per-user install has no business writing HKLM, and HKCU classes take precedence for the user.
- Use full long paths, quoted: `"%LocalAppData%\Programs\RIPtel\RIPTEL.EXE" "%1"`

### 7.5 Font registration

`Ripscrip.ttf` can be registered per-user on Windows 10 1809+ without elevation:
copy to `%LocalAppData%\Microsoft\Windows\Fonts\Ripscrip.ttf` and add
`HKCU\Software\Microsoft\Windows NT\CurrentVersion\Fonts` → `ripscrip` = full path to the file.
(The original wrote `HKLM\...\CurrentVersion\Fonts` → `ripscrip` = `ripscrip.ttf`.)

### 7.6 Additions requested for the new installer

- Start Menu shortcuts for **all three** help files (`RIPTEL.HLP`, `RIPSCRIP.HLP`, `MESSAGES.HLP`),
  not just `RIPTEL.HLP`.
- A Start Menu shortcut that opens `<INSTALLDIR>` in Explorer
  (target `explorer.exe`, argument `%LocalAppData%\Programs\RIPtel`).
- A real uninstaller with an `HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\RIPtel` entry —
  the original had none.

---

## 8. Extracting the payload from `RTEL3100.EXE`

No off-the-shelf extractor on this system handles 16-bit Wise archives (`7z` rejects it,
`cabextract`/`innoextract` do not apply). The payload is a sequence of **raw DEFLATE streams**
(no zlib header) and is recoverable by brute-force scanning:

```python
import zlib
data = open('_original/installer/RTEL3100.EXE','rb').read()
off = 0
while off < len(data):
    d = zlib.decompressobj(-15)
    try:
        out = d.decompress(data[off:], 400000)
        if len(out) >= 512 and d.eof:
            consumed = (len(data)-off) - len(d.unused_data)
            # ... write out ...
            off += consumed
            continue
    except Exception:
        pass
    off += 1
```

Findings from a scan run:

- 246 streams recovered; payload region begins around offset `0x0DB357`.
- Streams before that are the installer's own embedded 32-bit PE helpers (visible `MZ`/`PE` headers
  around `0x31821` and `0x7EAC3`) — this is where `Ctl3d32.dll` and `Ripscrip.dll` live.
- Payload streams are trivially identifiable by their content headers: `BM` (BMP), `\xff\xd8\xff\xe0`
  (JPEG), `PK\x08\x08BGI Stroked Font` (`.CHR`), `\x04 RIPterm v2.0 MicroANSI Font File` (`.maf`),
  `\x04 RIPscrip Help File Resource` (`.RES`), `?_\x03\x00` (WinHelp `.HLP`).
- **File names are not stored in plaintext** — they live in the compressed Wise script block. Since
  `INSTALL.LOG` already gave the complete, ordered manifest, the payload was taken from the real
  install's output (originally the `dirs/after/…/RIPTEL/` bottle, a byte-identical result of a real
  install) and only `Ctl3d32.dll` was extracted from `RTEL3100.EXE`. Those extracted files now live
  in `_original/files/`.

---

## 9. Staging tree (`_original/files/`)

`_original/files/` is the payload a replacement installer carries (formerly `staging/`; now kept
under the read-only `_original/` tree). **Its root maps 1:1 to the target install directory**
(`%LocalAppData%\Programs\RIPtel`), so a plain recursive copy of `_original/files/` into the target
is the whole file-installation step.

```
_original/files/
├── RIPTEL.EXE          548,352   original, unmodified
├── RIPTEL.HLP          347,178
├── RIPSCRIP.HLP         38,223
├── MESSAGES.HLP         18,780
├── RIPSCRIP.RES         10,490
├── readme.txt            9,548
├── riptel.pho            4,950
├── Ripscrip.dll        592,896   RELOCATED from %WINDIR%\SYSTEM32  (§7.2)
├── Ripscrip.ttf         67,800   RELOCATED from %WINDIR%\Fonts     (§7.5)
├── Ctl3d32.dll          27,136   RECOVERED from RTEL3100.EXE + PATCHED (§7.2.1)
├── RIPTEL.INI              793   TEMPLATE - needs {INSTALLDIR} substitution
├── RIPSCRIP.INI            261   TEMPLATE - needs {INSTALLDIR} substitution
├── Files/                        empty; writable download/upload dir (§7.3)
├── FONTS/    19 files  855,075
└── ICONS/   234 files  869,746
```

266 files, ~4.0 MB on disk.

### 9.1 Provenance and verification

Everything except `Ctl3d32.dll` and the two INI templates was copied byte-for-byte from
`dirs/after/`, which is the result of a real install and therefore authoritative. Verified:

- `FONTS/` and `ICONS/` — full MD5 set matches `dirs/after/.../RIPTEL/` exactly
- the 7 shipped root files — MD5 match
- `Ripscrip.dll` (`bade8b1f4e467ac7ad4edb2639738d4c`) and `Ripscrip.ttf` — MD5 match

Original file timestamps (1996–1997) are preserved via `cp -p`.

### 9.2 `Ctl3d32.dll` recovery

Not present in `dirs/after/` (§3.4 — Wine's newer copy caused the installer to skip it), so it was
recovered directly from the installer's DEFLATE payload.

`RTEL3100.EXE` embeds **three** CTL3D32 builds, all Microsoft "Ctl3D 3D Windows Controls" v2.31.000
(2,31,0,0), built 1995-07-14, which the Wise script selects between by OS:

| Offset | Size | MD5 | API set | Build |
|---|---:|---|---|---|
| `0x27F32` | 27,136 | `89cf6af0a2a1cfebc82851c20852c121` | Unicode (`DefDlgProcW`, `DrawTextW`, …) | **Windows NT** |
| `0x2B26F` | 26,624 | `cb3c1a59633b1814369b6dd885bb8a5b` | ANSI (`DefDlgProcA`, `DrawTextA`, …) | Windows 95 |
| `0x2E548` | 26,624 | `cb3c1a59633b1814369b6dd885bb8a5b` | ANSI — byte-identical duplicate of the above | Windows 95 |

**The NT/Unicode build at `0x27F32` is the one staged**, since the target is Windows 7+ and every
such target is NT-lineage. Extract with:

```python
import zlib
data = open('_original/installer/RTEL3100.EXE','rb').read()
d = zlib.decompressobj(-15)
open('_original/files/Ctl3d32.dll','wb').write(d.decompress(data[0x27f32:]) + d.flush())
```

The staged copy then has the one-byte location-check patch from §7.2.1 applied — without it the
app-local placement this project depends on does not work at all.

The same scan also confirmed the installer's other embedded PE payloads:
`Ripscrip.dll` at `0x31821` and `RIPTEL.EXE` at `0x7EAC3`, both matching the installed copies by MD5 —
which independently validates the extraction method used for `Ctl3d32.dll`.

### 9.3 What the installer still has to do beyond copying `_original/files/`

1. Substitute `{INSTALLDIR}` in `RIPTEL.INI` / `RIPSCRIP.INI` and write them where the app will
   actually read them (§7.1) — copying them into the app dir alone is **not** sufficient for the
   unpatched `RIPTEL.EXE`.
2. Resolve and write `[setup] WebBrowser`, or omit the key (§4.1).
3. Create `Files\` if the copy step drops empty directories (`_original/files/Files/.gitkeep` is a placeholder
   only — do not install it).
4. Registry: `telnet` protocol handler and font registration, per-user (§7.4, §7.5).
5. Shortcuts, including the additions in §7.6.

---

## 11. RIPTEL.EXE patches (applied — output in `temp/staged/`)

Goals: remove the registration block and the 60-day evaluation time bomb; report the program as
registered to **"RIPtel User"**; suppress the high-resolution performance nag; and launch as a
**centered, resizable 1280×960 window** instead of full-screen. All achieved by patching
`RIPTEL.EXE`. `temp/staged/RIPTEL.EXE` MD5 `b17f365e782a2e25a4c5d511d8ba9190` (548,864 bytes; original
`3e343f3358b7aa7e4d157b8bff6fa75d`, 548,352 bytes — the size grew by one appended `.patch`
section, see §11.7).

### 11.1 How the protection is structured

There is a single boolean **`isRegistered()` at VMA `0x40448a`** returning 1 (registered) / 0
(evaluation). It checks: install-timestamp set, name field non-empty, serial field non-empty, and
`ValidateSerial(serial)` (`0x401939`) true. `ValidateSerial` is a **fixed-format check on the serial
string only — not name-locked**.

Every gated feature (33 sites) uses the same idiom:

```asm
call 0x40448a         ; isRegistered()
test %eax,%eax
jne  <proceed>        ; registered -> run feature; expiry never consulted
call 0x404689         ; else evalDaysRemaining()
test %eax,%eax
jle  <blocked>        ; <=0 days -> feature disabled / nag
```

`evalDaysRemaining()` (`0x404689`) computes `60 - (now - installTime)/86400` from globals
`0x43ad5e` (install unix time) and `0x43ad32` (`installTime ^ 0xF023ABCD`).

Because `isRegistered() == 1` makes `jne <proceed>` fire before `evalDaysRemaining()` is ever
called, **forcing that one function true removes the registration block and the time bomb together.**

### 11.2 The patches

All offsets are file offsets. `.text` maps VMA→file as `VMA − 0xC00`; `.data` as `VMA − 0x43a000 + 0x37800`.

| # | Purpose | VMA | File off | Before | After |
|---|---|---|---|---|---|
| 1 | `isRegistered()` → always 1: NOP the four reject-branches | `0x404492` | `0x3892` | `74 33` | `90 90` |
| 2 | " | `0x40449a` | `0x389a` | `74 2b` | `90 90` |
| 3 | " | `0x4044a2` | `0x38a2` | `74 23` | `90 90` |
| 4 | " | `0x4044b4` | `0x38b4` | `74 11` | `90 90` |
| 5 | `evalDaysRemaining()` → always 60 (belt-and-suspenders for any direct caller) | `0x404689` | `0x3a89` | `83 3d 5e ad 43 00` | `b8 3c 00 00 00 c3` |
| 6 | About box: force the simple `Registered to: "%s"` format path | `0x40a1c3` | `0x95c3` | `74 1c` | `eb 1c` |
| 7 | About box: point the name arg at a static string | `0x40a1e1` | `0x95e1` | `68 0a ad 43 00` (`push $0x43ad0a`) | `68 a8 7c 44 00` (`push $0x447ca8`) |
| 8 | Embed `"RIPtel User\0"` over the now-dead `"Unregistered evaluation edition"` string | `0x447ca8` | `0x454a8` | `Unregistered…` | `RIPtel User\0` |
| 9 | Suppress high-res performance nag: force its guard to skip | `0x409e07` | `0x9207` | `7c 4b` (`jl`) | `eb 4b` (`jmp`) |

Patches 1–4 leave the function's side effect (`0x44f538 → 0x44f55c`) intact and let
`ValidateSerial` still run (result ignored). Patch 8's reuse target is safe: `0x447ca8`'s only xref
is the not-registered branch (`0x40a234`), which patch 1–4 makes unreachable.

Patch 9 targets the startup "Video Configuration Suggestion / IMPORTANT – PLEASE READ" message box
at `0x409e30`. Its guard (`bpp≥16 && width≥800 && height≥600 && not-already-suppressed`) begins at
`0x409e04`; turning the first branch (`jl 0x409e54`) into an unconditional `jmp 0x409e54` skips the
whole block on every launch. Same continuation the "conditions not met" path already used.

The windowed-launch change (goal 5) is larger and is documented separately in §11.6.

### 11.3 Why no separate "nag dialog" patch was needed

The startup **License Agreement** ("Do you agree to be bound…") is **first-run-only**, gated by a
saved-acceptance flag in the INI, not by registration — it does not reappear once accepted, so it is
left as-is (a normal EULA, not a crippling nag). The evaluation "days remaining / expired" dialogs
are all downstream of `isRegistered()` and never fire once it returns 1.

### 11.4 Registered-user display — verified

With the patches, **Help → About RIPtel** shows:

```
Version 3.1 (registered) ... [Driver v3.0.07] Origin="TeleGrafix"
Registered to: "RIPtel User"
Serial number: " - - - "
```

("(registered)" replaces "(evaluation version)".) The blank serial line is cosmetic — the runtime
serial global is empty and the app is already registered without it. It can be populated later if a
displayed serial is wanted, but nothing gates on it.

### 11.5 End-to-end verification (Wine, simulated Windows 7)

Test conditions chosen to mirror the real per-user target and prove no reliance on the system
directory or elevation:

- prefix `Version=win7`; **`ctl3d32.dll` deleted from both `system32` and `syswow64`**;
  `WINEDLLOVERRIDES=ctl3d32=n` (native only)
- payload copied to `…\AppData\Local\Programs\RIPtel`, launched from there
- INIs seeded (path-substituted) into `C:\windows\` (Wine's stand-in for the virtualized store)

Results:

1. **Launches** — no "CTL3D32 must be installed in the Windows system directory" error (patched
   DLL loads app-local, §7.2.1).
2. **Not blocked / not expired** — main window opens directly; no registration wall, no expiry nag.
3. **Registered to "RIPtel User"** — confirmed in the About box (§11.4).
4. **Full RIP stack works** — connected to `vert.synchro.net:23` and rendered RIPscrip graphics
   (the "VERTRAUEN" login art) through the app-local `Ripscrip.dll` + fonts, over `WSOCK32`.
   Negotiated **`TERM: 80x25 CP437 / RIP`**, and Synchronet also shows the client location banner
   (`ADDR … [Using RIPtel Telnet Client!]`).

   > Re-verified 2026-08-15 after the terminal work. This originally read `TERM: 80x24` — that was
   > correct for the build at the time, and both halves of the change above are visible proof of
   > later fixes: **80x25** is the `rows[]` table + telnet NAWS, and the **location banner** is the
   > stock SEND-LOCATION truncation fix actually reaching a real host (before it, everything the
   > client sent after the truncated subnegotiation was swallowed). See
   > `research/reverse-engineering.md` → Telnet negotiation.

### 11.6 Windowed launch — centered 1280×960, resizable

Originally the main window is created full-screen with a fixed, non-resizable frame. The creation
function (around `0x409600`–`0x409ab0`) selects a "video mode" from the screen size and, per mode,
computes a window size, a centered position (`X=(screenW−W)/2`, `Y=(screenH−H)/2` in globals
`0x44f554`/`0x44f558`) and a style — full-screen uses `WS_POPUP` (`0x80000000`); the windowed modes
use `0xCA0000` (`WS_CAPTION|WS_SYSMENU|WS_MINIMIZEBOX`, i.e. **no** `WS_THICKFRAME`, not resizable).

Rather than patch every mode branch, the fix intercepts the single `CreateWindowExA` call for the
main window (`0x409900`) and overrides its arguments uniformly. A 62-byte stub does:

```asm
mov dword [esp+0x10], 0x00CF0000      ; dwStyle = WS_OVERLAPPEDWINDOW (resizable)
mov dword [esp+0x1C], 1280            ; nWidth
mov dword [esp+0x20], 960             ; nHeight
mov eax, [0x43e67c]                   ; screen width  (SM_CXSCREEN, cached at init)
sub eax, 1280
sar eax, 1
mov [esp+0x14], eax                   ; X = (screenW-1280)/2   (centered)
mov eax, [0x43e680]                   ; screen height (SM_CYSCREEN, cached at init)
sub eax, 960
sar eax, 1
mov [esp+0x18], eax                   ; Y = (screenH-960)/2    (centered)
jmp dword [0x45b9ac]                  ; tail-call the real CreateWindowExA
```

The call at `0x409900` (`FF 15 AC B9 45 00`) is replaced with `E8 <rel32> 90` (a `call` to the stub
plus a `NOP`). Because the stub is entered by `call`, the 12 pushed arguments sit at `[esp+4..]`;
the stub rewrites the size/style/position slots in place, then `jmp`s to the real API, which returns
straight to the original caller. Only the main-window call is redirected — the other two
`CreateWindowExA` sites (`0x420d02`, `0x420e50`) are untouched.

`1280×960` is the **outer** window size (`CreateWindowEx` semantics); the RIP client area ends up
~`1273×835` after the caption, menu bar and resizable border are subtracted — this is correct.

**Where the stub lives — a new PE section.** The stub cannot go inline (the code is dense; no
padding run ≥62 bytes exists in `.text`) and cannot go in `.text`'s trailing file padding: wine's
WOW64 loader maps a section for **exactly** its `VirtualSize`, so bytes past `VirtualSize`
(even within `SizeOfRawData`) are unmapped and executing there faults
(`EXCEPTION_ACCESS_VIOLATION`). The stub is therefore placed in a newly appended, executable section:

| Field | Value |
|---|---|
| Name | `.patch` |
| RVA / VirtualSize | `0x95000` / `0x3e` |
| Raw offset / size | `0x85e00` / `0x200` |
| Characteristics | `0x60000020` (CODE \| EXECUTE \| READ) |
| Runtime VA (base `0x400000`) | `0x495000` — the `call` target |

Header changes: `NumberOfSections` 6→7 (a spare 40-byte slot existed before the first section's raw
data), `SizeOfImage` `0x95000`→`0x96000`. The section data is appended at end of file. This is why
the patched `RIPTEL.EXE` is 512 bytes larger than the original.

> Gotcha worth recording: the redirect's `rel32` must target the **runtime VA** (`ImageBase +
> RVA` = `0x495000`), not the section RVA (`0x95000`). Using the RVA sends the call ~`0x400000`
> low into unmapped space and the process dies before the window is created.

Verified live: the app opens windowed, centered, resizable, renders the RIP home screen (which was
never visible in the old full-screen mode), and connected to `vert.synchro.net` with full RIPscrip
graphics.

### 11.7 Applying the patches

The byte patches 1–9 (all in-place):

```python
import shutil
shutil.copyfile('_original/files/RIPTEL.EXE', 'temp/staged/RIPTEL.EXE')
d = bytearray(open('temp/staged/RIPTEL.EXE','rb').read())
for off, old, new in [
    (0x3892, b'\x74\x33', b'\x90\x90'), (0x389a, b'\x74\x2b', b'\x90\x90'),   # isRegistered
    (0x38a2, b'\x74\x23', b'\x90\x90'), (0x38b4, b'\x74\x11', b'\x90\x90'),   #   -> always 1
    (0x3a89, b'\x83\x3d\x5e\xad\x43\x00', b'\xb8\x3c\x00\x00\x00\xc3'),        # evalDays=60
    (0x95c3, b'\x74\x1c', b'\xeb\x1c'),                                       # About simple-format
    (0x95e1, b'\x68\x0a\xad\x43\x00', b'\x68\xa8\x7c\x44\x00'),               # About name ptr
    (0x9207, b'\x7c\x4b', b'\xeb\x4b'),                                       # suppress video nag
]:
    assert bytes(d[off:off+len(old)]) == old, hex(off)
    d[off:off+len(new)] = new
d[0x454a8:0x454a8+12] = b'RIPtel User\x00'   # over dead 'Unregistered evaluation edition'
open('temp/staged/RIPTEL.EXE','wb').write(d)
```

The windowed-launch change (§11.6) additionally appends a `.patch` section and rewrites the
`CreateWindowExA` call at `0x409900`; that part manipulates PE headers, so it is not a flat byte
list. The complete, self-checking patcher that applies **all** of the above lives at
`_transform/scripts/patch_riptel.py` in this project.

---

## 12. `temp/staged/` — patched, installer-ready payload

`temp/staged/` mirrors `_original/files/` but with the two patched binaries in place, plus a `PATCHED.txt`
change summary. Its root maps 1:1 to the install directory (`%LocalAppData%\Programs\RIPtel`).

| File | MD5 | Note |
|---|---|---|
| `RIPTEL.EXE` | `b17f365e782a2e25a4c5d511d8ba9190` | **patched** — registration, time bomb, name, nag, windowed (§11) |
| `Ctl3d32.dll` | `656243be2af4d9bd0214ede0e53e34ff` | **patched** — app-dir location check (§7.2.1) |
| `Ripscrip.dll` | `bade8b1f4e467ac7ad4edb2639738d4c` | unmodified, app-local |
| `Ripscrip.ttf` | (as shipped) | unmodified |
| `RIPTEL.INI`, `RIPSCRIP.INI` | — | `{INSTALLDIR}` templates (§4) |
| `PATCHED.txt` | — | plain-text change summary for the end user |
| everything else | — | byte-identical to original (`FONTS/`, `ICONS/`, `.HLP`, etc.) |

### 12.1 What the installer must still do (not files)

1. Recursively copy `temp/staged/` into `%LocalAppData%\Programs\RIPtel` (skip the `Files/.gitkeep`
   placeholder; create `Files\` if empty dirs are dropped).
2. Substitute `{INSTALLDIR}` → the resolved absolute path in `RIPTEL.INI` and `RIPSCRIP.INI`, then
   write both into `%LocalAppData%\VirtualStore\Windows\` (§7.1). Optionally resolve
   `[setup] WebBrowser`, or omit it.
3. Register the `telnet` protocol handler and the font **per-user (HKCU)** with full long paths
   (§7.4, §7.5).
4. Create shortcuts, including the additions requested (all three `.HLP` files, and an Explorer
   shortcut to the install dir) (§7.6).
5. Write an uninstall entry under `HKCU\…\Uninstall\RIPtel` (the original had none, §5.1).

Do **not** copy `Ripscrip.dll`/`Ctl3d32.dll` into `SYSTEM32`, and do **not** add an app manifest.

---

## 10. Reproduction commands

```bash
# Full file-level before/after diff
diff <(cd dirs/before && find . -type f -o -type l | sort) \
     <(cd dirs/after  && find . -type f -o -type l | sort)

# Installer-relevant registry changes only (filters Wine audio/HID noise)
for f in system.reg user.reg; do
  diff <(grep -v '^#time=' dirs/before/$f) <(grep -v '^#time=' dirs/after/$f) \
    | grep '^[<>]' \
    | grep -viE 'MMDevices|winepulse|winealsa|DeviceState|\{[0-9A-F]{8}-|hex:|Wine\\\\Fonts'
done

# Every non-bulk-copy operation the installer performed
grep -vE '^ ?File Copy: C:\\Program Files \(x86\)\\RIPTEL\\(ICONS|FONTS)\\' \
  "dirs/after/drive_c/Program Files (x86)/RIPTEL/INSTALL.LOG"
```
