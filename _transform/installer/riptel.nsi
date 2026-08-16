; RIPtel 3.1 (patched) — per-user installer
;
; Replaces the original Wise installer, which targeted C:\Program Files (x86)\RIPtel.
; RIPtel writes into its own directory at run time (downloads, capture, scrollback,
; riptel.pho), which fails under Program Files on Windows 7+, so this installs to
;     %LOCALAPPDATA%\Programs\RIPtel
; entirely per-user: no elevation, no HKLM, no system-directory files.
;
; BUILD (not compiled in this repo — no NSIS toolchain here):
;     python3 _transform/scripts/stage.py            # populates temp/staged/
;     makensis -DVERSION=3.1.0 _transform/installer/riptel.nsi
; Output: temp/RIPtel-<VERSION>-setup.exe
;
; See research/install-findings.md for the original installer's manifest, INI layout and
; registry use, and PATCH.md for what differs from stock.

Unicode true

!ifndef VERSION
  !define VERSION "3.1.0"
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
  ; Files\, help files, licenses, readme, blanked riptel.pho
  File /r "${PAYLOAD}\*.*"

  ; the app needs Files\ to exist for downloads/uploads even though it ships empty
  CreateDirectory "$INSTDIR\Files"

  !insertmacro SeedIni "RIPTEL.INI"
  !insertmacro SeedIni "RIPSCRIP.INI"

  ; Shortcuts. NOTE: RIPSCRIP.HLP and MESSAGES.HLP are NOT WinHelp files — they are
  ; TeleGrafix string-table resources (see research/reverse-engineering.md), so WinHelp
  ; cannot open them and they get no shortcut. RIPTEL.HLP is the only real help file.
  CreateDirectory "$SMPROGRAMS\${SHORTNAME}"
  CreateShortcut "$SMPROGRAMS\${SHORTNAME}\${APPNAME}.lnk" \
                 "$INSTDIR\RIPTEL.EXE" "" "$INSTDIR\RIPTEL.EXE" 0
  CreateShortcut "$SMPROGRAMS\${SHORTNAME}\RIPtel Help.lnk" \
                 "$WINDIR\winhlp32.exe" '"$INSTDIR\RIPTEL.HLP"' "$INSTDIR\RIPTEL.HLP" 0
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
