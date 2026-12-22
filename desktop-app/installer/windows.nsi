; Print Guard installer for 64-bit Windows 10 and 11.
; Installs for every user of the computer and starts the app when anyone signs in.
; Silent install for many computers:  PrintGuard-x.y.z.exe /S
Unicode true
!include "MUI2.nsh"
!include "x64.nsh"
!include "FileFunc.nsh"
!define UNINSTALL "Software\Microsoft\Windows\CurrentVersion\Uninstall\PrintGuard"
!define RUN "Software\Microsoft\Windows\CurrentVersion\Run"

Name "Print Guard"
OutFile "${OUTPUT}"
InstallDir "$PROGRAMFILES64\Print Guard"
RequestExecutionLevel admin
SetCompressor /SOLID zlib
VIProductVersion "${VERSION}.0"
VIAddVersionKey ProductName "Print Guard"
VIAddVersionKey FileDescription "Print Guard installer"
VIAddVersionKey FileVersion "${VERSION}"
VIAddVersionKey LegalCopyright "Internal use"
!define MUI_ICON "${ICON}"
!define MUI_UNICON "${ICON}"
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_FUNCTION StartApp
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

Function .onInit
  ${IfNot} ${RunningX64}
    MessageBox MB_ICONSTOP "Print Guard needs 64-bit Windows 10 or 11." /SD IDOK
    Abort
  ${EndIf}
  SetRegView 64
FunctionEnd
Function un.onInit
  SetRegView 64
FunctionEnd

; Through Explorer, so the app runs as the signed-in person and not as administrator.
Function StartApp
  Exec '"$WINDIR\explorer.exe" "$INSTDIR\Print Guard.exe"'
FunctionEnd

Section
  nsExec::Exec 'taskkill /F /IM "Print Guard.exe"'
  Pop $0
  Sleep 500
  RMDir /r "$INSTDIR\resources"
  SetOutPath "$INSTDIR"
  File /r "${SOURCE}/*"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  SetShellVarContext all
  CreateShortcut "$SMPROGRAMS\Print Guard.lnk" "$INSTDIR\Print Guard.exe"
  WriteRegStr HKLM "${RUN}" "PrintGuard" '"$INSTDIR\Print Guard.exe"'
  WriteRegStr HKLM "${UNINSTALL}" "DisplayName" "Print Guard"
  WriteRegStr HKLM "${UNINSTALL}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKLM "${UNINSTALL}" "DisplayIcon" "$INSTDIR\Print Guard.exe"
  WriteRegStr HKLM "${UNINSTALL}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr HKLM "${UNINSTALL}" "QuietUninstallString" '"$INSTDIR\Uninstall.exe" /S'
  WriteRegDWORD HKLM "${UNINSTALL}" "NoModify" 1
  WriteRegDWORD HKLM "${UNINSTALL}" "NoRepair" 1
  ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
  WriteRegDWORD HKLM "${UNINSTALL}" "EstimatedSize" $0
SectionEnd

Section Uninstall
  nsExec::Exec 'taskkill /F /IM "Print Guard.exe"'
  Pop $0
  Sleep 500
  SetShellVarContext all
  Delete "$SMPROGRAMS\Print Guard.lnk"
  DeleteRegValue HKLM "${RUN}" "PrintGuard"
  DeleteRegKey HKLM "${UNINSTALL}"
  RMDir /r "$INSTDIR"
SectionEnd
