; RIPtel 3.1 (patched) — per-user installer
;
; Replaces the original Wise installer, which targeted C:\Program Files (x86)\RIPtel.
; RIPtel writes into its own directory at run time (downloads, capture, scrollback,
; riptel.pho), which fails under Program Files on Windows 7+, so this installs to
;     %LOCALAPPDATA%\Programs\RIPtel
; entirely per-user: no elevation, no HKLM, no system-directory files.
;
; BUILD (not compiled in this repo — no NSIS toolchain here):
;     ./run/stage                             # populates temp/staged/ AND writes version.nsh
;     makensis _transform/installer/riptel.nsi
; The version comes from <repo>/version.json — edit that, not this file.
; Output: temp/RIPtel-<VERSION>-setup.exe
;
; See research/install-findings.md for the original installer's manifest, INI layout and
; registry use, and PATCH.md for what differs from stock.

Unicode true

; VERSION (display string) and VERSIONNUM (numeric x.x.x.x for the version resource) come from
; the repo's version.json, via the generated version.nsh next to this file. Regenerate it with
;     python3 _transform/scripts/buildversion.py --nsh
; (./run/stage does this automatically). Both defines in version.nsh are !ifndef-guarded, so
; -DVERSION / -DVERSIONNUM on the makensis command line still override.
!include /NONFATAL "version.nsh"
!ifndef VERSION
  !error "VERSION is not defined: run  ./run/stage  (or pass -DVERSION)"
!endif
!ifndef VERSIONNUM
  !error "VERSIONNUM is not defined: run  ./run/stage  (or pass -DVERSIONNUM)"
!endif
!define APPNAME  "RIPtel Visual Telnet"
!define SHORTNAME "RIPtel"
!define PAYLOAD  "..\..\temp\staged"

Name "${APPNAME} ${VERSION}"
OutFile "..\..\temp\RIPtel-${VERSION}-setup.exe"
; per-user install: no admin prompt, no UAC virtualization of our writes
RequestExecutionLevel user
InstallDir "$LOCALAPPDATA\Programs\${SHORTNAME}"
InstallDirRegKey HKCU "Software\${SHORTNAME}" "InstallDir"
ShowInstDetails show
SetCompressor /SOLID lzma

; Version resource for the generated setup.exe. Note the original package had NONE — neither
; RTEL3100.EXE (16-bit NE) nor RIPTEL.EXE/Ripscrip.dll carry a VS_VERSION_INFO resource. The only
; version the original ever states is the bare string "3.1" (RIPTEL.EXE .data VMA 0x43f330, shown
; by Help > About as "Version 3.1 ... [Driver v3.0.07]"), echoed by FILE_ID.DIZ, the Wise install
; title "RIPtel 3.1 Visual Telnet Installation", and the 3100 in the installer's filename.
VIProductVersion "${VERSIONNUM}"
VIAddVersionKey /LANG=0 "ProductName"      "${APPNAME}"
VIAddVersionKey /LANG=0 "ProductVersion"   "${VERSION}"
VIAddVersionKey /LANG=0 "FileVersion"      "${VERSION}"
VIAddVersionKey /LANG=0 "FileDescription"  "${APPNAME} ${VERSION} setup"
VIAddVersionKey /LANG=0 "CompanyName"      "TeleGrafix Communications Inc."
VIAddVersionKey /LANG=0 "LegalCopyright"   "Copyright (c) 1997 TeleGrafix Communications Inc."
VIAddVersionKey /LANG=0 "Comments"         "Unofficial patched build. Not affiliated with or endorsed by TeleGrafix. See PATCH.txt."

!include "MUI2.nsh"
!include "FileFunc.nsh"    ; ${GetSize}
!include "WordFunc.nsh"    ; ${WordReplace}

!define UNINSTKEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\${SHORTNAME}"

!define MUI_ABORTWARNING
!insertmacro MUI_PAGE_LICENSE "${PAYLOAD}\license.txt"
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

;--------------------------------------------------------------------------------------
; Write an INI template out with {INSTALLDIR} resolved.
;
; The templates ship in the payload; the app reads the live copies from %WINDIR% by bare
; name. On Windows 7+ a per-user process writing a bare-name %WINDIR% .ini is redirected by
; UAC file virtualization into %LOCALAPPDATA%\VirtualStore\Windows, and reads fall back to
; the same place — so seeding the VirtualStore copy directly gives every user their own
; settings with no elevation. (research/install-findings.md §7.1.)
;--------------------------------------------------------------------------------------
!macro SeedIni FILENAME
  CreateDirectory "$LOCALAPPDATA\VirtualStore\Windows"
  ; NSIS has no in-place token replace; do it line-wise through the template.
  Push "${FILENAME}"
  Call SeedIniFunc
!macroend

Function SeedIniFunc
  Exch $R0                       ; file name
  Push $R1                       ; in handle
  Push $R2                       ; out handle
  Push $R3                       ; line
  FileOpen $R1 "$INSTDIR\$R0" r
  FileOpen $R2 "$LOCALAPPDATA\VirtualStore\Windows\$R0" w
  IfErrors seed_done
  seed_loop:
    FileRead $R1 $R3
    IfErrors seed_close
    ${WordReplace} "$R3" "{INSTALLDIR}" "$INSTDIR" "+" $R3
    FileWrite $R2 "$R3"
    Goto seed_loop
  seed_close:
    FileClose $R1
    FileClose $R2
  seed_done:
  Pop $R3
  Pop $R2
  Pop $R1
  Pop $R0
FunctionEnd

;--------------------------------------------------------------------------------------
Section "RIPtel" SecMain
  SectionIn RO
  SetOutPath "$INSTDIR"

  ; whole staged payload: RIPTEL.EXE, Ripscrip.dll, Ctl3d32.dll (app-local — the stock DLL's
  ; "must live in the Windows system directory" check is patched out), FONTS\, ICONS\,
  ; Files\, riptel.help.html, licenses, readme, blanked riptel.pho
  File /r "${PAYLOAD}\*.*"

  ; the app needs Files\ to exist for downloads/uploads even though it ships empty
  CreateDirectory "$INSTDIR\Files"

  !insertmacro SeedIni "RIPTEL.INI"
  !insertmacro SeedIni "RIPSCRIP.INI"

  ; Shortcuts. Help is riptel.help.html (RIPTEL.HLP converted by hlp2html.py) and opens in
  ; the default browser -- Windows 10/11 have no WinHelp viewer.
  ;   * Any help link/shortcut added here must target $INSTDIR\riptel.help.html, never a .HLP:
  ;     RIPTEL.HLP is no longer shipped (stage.py SKIP), and the app itself opens the HTML.
  ;   * No help registration is needed -- no HKLM/HKCU ...\Windows\Help entry, no winhlp32
  ;     association. The app finds riptel.help.html next to RIPTEL.EXE by itself.
  ;   * RIPSCRIP.HLP and MESSAGES.HLP are NOT help files (TeleGrafix string tables the app reads
  ;     at runtime, see research/): they ship, but get no shortcut.
  CreateDirectory "$SMPROGRAMS\${SHORTNAME}"
  CreateShortcut "$SMPROGRAMS\${SHORTNAME}\${APPNAME}.lnk" \
                 "$INSTDIR\RIPTEL.EXE" "" "$INSTDIR\RIPTEL.EXE" 0
  CreateShortcut "$SMPROGRAMS\${SHORTNAME}\RIPtel Help.lnk" "$INSTDIR\riptel.help.html"
  ; open the install folder in Explorer — the app writes its files here, so users need to
  ; be able to get at them easily (captures, downloads, phone book)
  CreateShortcut "$SMPROGRAMS\${SHORTNAME}\RIPtel Folder.lnk" \
                 "$WINDIR\explorer.exe" '"$INSTDIR"' "$WINDIR\explorer.exe" 0
  CreateShortcut "$SMPROGRAMS\${SHORTNAME}\Patch Notes.lnk" "$INSTDIR\PATCH.txt"
  CreateShortcut "$SMPROGRAMS\${SHORTNAME}\Uninstall ${SHORTNAME}.lnk" "$INSTDIR\Uninstall.exe"

  ; telnet:// URL handler, per-user (HKCU only — this is what makes the browser hand-off
  ; and the telnet://host launch argument work)
  WriteRegStr HKCU "Software\Classes\telnet" "" "URL:Telnet Protocol"
  WriteRegStr HKCU "Software\Classes\telnet" "URL Protocol" ""
  WriteRegStr HKCU "Software\Classes\telnet\DefaultIcon" "" "$INSTDIR\RIPTEL.EXE,0"
  WriteRegStr HKCU "Software\Classes\telnet\shell\open\command" "" '"$INSTDIR\RIPTEL.EXE" "%1"'

  WriteRegStr HKCU "Software\${SHORTNAME}" "InstallDir" "$INSTDIR"
  WriteRegStr HKCU "Software\${SHORTNAME}" "Version" "${VERSION}"

  ; Add/Remove Programs (per-user hive)
  WriteRegStr HKCU "${UNINSTKEY}" "DisplayName"     "${APPNAME}"
  WriteRegStr HKCU "${UNINSTKEY}" "DisplayVersion"  "${VERSION}"
  WriteRegStr HKCU "${UNINSTKEY}" "DisplayIcon"     "$INSTDIR\RIPTEL.EXE,0"
  WriteRegStr HKCU "${UNINSTKEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNINSTKEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegDWORD HKCU "${UNINSTKEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINSTKEY}" "NoRepair" 1
  ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
  IntFmt $0 "0x%08X" $0
  WriteRegDWORD HKCU "${UNINSTKEY}" "EstimatedSize" "$0"

  WriteUninstaller "$INSTDIR\Uninstall.exe"
SectionEnd

Section "Desktop shortcut" SecDesktop
  CreateShortcut "$DESKTOP\${APPNAME}.lnk" "$INSTDIR\RIPTEL.EXE" "" "$INSTDIR\RIPTEL.EXE" 0
SectionEnd

;--------------------------------------------------------------------------------------
Section "Uninstall"
  Delete "$DESKTOP\${APPNAME}.lnk"
  RMDir /r "$SMPROGRAMS\${SHORTNAME}"

  ; only drop the telnet handler if it still points at us
  ReadRegStr $0 HKCU "Software\Classes\telnet\shell\open\command" ""
  StrCmp $0 '"$INSTDIR\RIPTEL.EXE" "%1"' 0 +2
    DeleteRegKey HKCU "Software\Classes\telnet"

  Delete "$LOCALAPPDATA\VirtualStore\Windows\RIPTEL.INI"
  Delete "$LOCALAPPDATA\VirtualStore\Windows\RIPSCRIP.INI"

  DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\${SHORTNAME}"
  DeleteRegKey HKCU "Software\${SHORTNAME}"

  ; RMDir /r on $INSTDIR also takes user data (Files\, captures, riptel.pho). That is the
  ; consequence of the app insisting on writing into its own directory; leave it explicit
  ; rather than silently orphaning the folder.
  RMDir /r "$INSTDIR"
SectionEnd
