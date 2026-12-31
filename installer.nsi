Unicode true
SetCompressor /SOLID lzma

!ifndef VERSION
  !define VERSION "0.4.0"
!endif
!define APPNAME "MSHLbar"
!define EXE "MSHLbar.exe"
!define UNINST_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\MSHLbar"

Name "${APPNAME}"
OutFile "dist\MSHLbar_Setup_${VERSION}.exe"
RequestExecutionLevel user
InstallDir "$LOCALAPPDATA\Programs\MSHLbar"
InstallDirRegKey HKCU "${UNINST_KEY}" "InstallLocation"
BrandingText "${APPNAME} ${VERSION}"

VIProductVersion "${VERSION}.0"
VIAddVersionKey /LANG=1042 "ProductName" "${APPNAME}"
VIAddVersionKey /LANG=1042 "FileDescription" "${APPNAME} 설치 프로그램"
VIAddVersionKey /LANG=1042 "FileVersion" "${VERSION}"
VIAddVersionKey /LANG=1042 "ProductVersion" "${VERSION}"
VIAddVersionKey /LANG=1042 "CompanyName" "MSHL"
VIAddVersionKey /LANG=1042 "LegalCopyright" "© 2026 MSHL"

!define RUN_KEY "Software\Microsoft\Windows\CurrentVersion\Run"

!include "MUI2.nsh"
!include "FileFunc.nsh"
!include "Sections.nsh"

Var IsUpdate
Var After

!define MUI_ICON "icon.ico"
!define MUI_UNICON "icon.ico"
!define MUI_ABORTWARNING
!define MUI_WELCOMEPAGE_TITLE "${APPNAME} 설치"
!define MUI_WELCOMEPAGE_TEXT "${APPNAME}는 흩어져 있는 게임을 한 화면에 모아 주는 앱이에요.$\r$\n컴퓨터를 켜면 PC방처럼 바탕화면 아래에 바로 나와요.$\r$\n$\r$\n[다음]을 눌러 계속하세요."
!define MUI_COMPONENTSPAGE_NODESC
!define MUI_FINISHPAGE_RUN "$INSTDIR\${EXE}"
!define MUI_FINISHPAGE_RUN_TEXT "${APPNAME} 실행하기"

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "Korean"

; Up to 0.3.0 the app was called Maeshil Game. Its updater runs this installer, which then
; takes the old one away. The app itself brings the list over (core.adopt_old_data).
!define OLD_NAME "Maeshil Game"
!define OLD_EXE "MaeshilGame.exe"
!define OLD_RUN "MaeshilGame"
!define OLD_UNINST_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\MaeshilGame"

!macro RemoveOldName
  nsExec::Exec 'taskkill /F /IM ${OLD_EXE}'
  Pop $0
  ReadRegStr $R5 HKCU "${OLD_UNINST_KEY}" "InstallLocation"
  StrCmp $R5 "" old_files_done
  IfFileExists "$R5\${OLD_EXE}" 0 old_files_done
    Sleep 800
    Delete "$R5\${OLD_EXE}"
    RMDir /r "$R5\_internal"
    Delete "$R5\icon.ico"
    Delete "$R5\uninstall.exe"
    RMDir "$R5"
  old_files_done:
  Delete "$SMPROGRAMS\${OLD_NAME}\${OLD_NAME}.lnk"
  Delete "$SMPROGRAMS\${OLD_NAME}\${OLD_NAME} 제거.lnk"
  RMDir "$SMPROGRAMS\${OLD_NAME}"
  DeleteRegValue HKCU "${RUN_KEY}" "${OLD_RUN}"
  DeleteRegKey HKCU "${OLD_UNINST_KEY}"
!macroend

!macro CloseApp
  nsExec::Exec 'taskkill /F /IM ${EXE}'
  Pop $0
  Sleep 800
!macroend

Section "${APPNAME} (필수)" SecMain
  SectionIn RO
  !insertmacro CloseApp
  !insertmacro RemoveOldName
  SetOutPath "$INSTDIR"
  ; the old version's files must not mix with the new ones
  RMDir /r "$INSTDIR\_internal"
  File /r "dist\MSHLbar\*.*"
  File "icon.ico"
  WriteUninstaller "$INSTDIR\uninstall.exe"

  ; the old icon on the desktop turns into the new one, also when updating
  IfFileExists "$DESKTOP\${OLD_NAME}.lnk" 0 no_old_icon
    Delete "$DESKTOP\${OLD_NAME}.lnk"
    CreateShortcut "$DESKTOP\${APPNAME}.lnk" "$INSTDIR\${EXE}" "" "$INSTDIR\icon.ico"
  no_old_icon:

  CreateDirectory "$SMPROGRAMS\${APPNAME}"
  CreateShortcut "$SMPROGRAMS\${APPNAME}\${APPNAME}.lnk" "$INSTDIR\${EXE}" "" "$INSTDIR\icon.ico"
  CreateShortcut "$SMPROGRAMS\${APPNAME}\${APPNAME} 제거.lnk" "$INSTDIR\uninstall.exe"

  WriteRegStr HKCU "${UNINST_KEY}" "DisplayName" "${APPNAME}"
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${UNINST_KEY}" "Publisher" "MSHL"
  WriteRegStr HKCU "${UNINST_KEY}" "DisplayIcon" "$INSTDIR\icon.ico"
  WriteRegStr HKCU "${UNINST_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNINST_KEY}" "UninstallString" '"$INSTDIR\uninstall.exe"'
  WriteRegStr HKCU "${UNINST_KEY}" "QuietUninstallString" '"$INSTDIR\uninstall.exe" /S'
  WriteRegDWORD HKCU "${UNINST_KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINST_KEY}" "NoRepair" 1
  WriteRegDWORD HKCU "${UNINST_KEY}" "EstimatedSize" 30000
SectionEnd

Section "바탕화면 바로가기" SecDesktop
  CreateShortcut "$DESKTOP\${APPNAME}.lnk" "$INSTDIR\${EXE}" "" "$INSTDIR\icon.ico"
SectionEnd

Section "컴퓨터를 켤 때 같이 켜기 (권장)" SecAutostart
  WriteRegStr HKCU "${RUN_KEY}" "MSHLbar" '"$INSTDIR\${EXE}" --bar'
SectionEnd

Section "Uninstall"
  !insertmacro CloseApp
  DeleteRegValue HKCU "${RUN_KEY}" "MSHLbar"
  ; only our own files: the user may have picked a folder that holds other things
  Delete "$INSTDIR\${EXE}"
  RMDir /r "$INSTDIR\_internal"
  Delete "$INSTDIR\icon.ico"
  Delete "$INSTDIR\uninstall.exe"
  RMDir "$INSTDIR"
  Delete "$DESKTOP\${APPNAME}.lnk"
  Delete "$SMPROGRAMS\${APPNAME}\${APPNAME}.lnk"
  Delete "$SMPROGRAMS\${APPNAME}\${APPNAME} 제거.lnk"
  RMDir "$SMPROGRAMS\${APPNAME}"
  DeleteRegKey HKCU "${UNINST_KEY}"

  IfSilent keep_data
  MessageBox MB_YESNO|MB_ICONQUESTION "MSHLbar에 정리해 둔 게임 목록도 지울까요?$\r$\n(게임은 지워지지 않아요. 아니요를 누르면 다시 설치할 때 그대로 나와요)" IDNO keep_data
    RMDir /r "$PROFILE\.mshlbar"
  keep_data:
SectionEnd

; The app updates itself with "setup /S /UPDATE [/BAR | /SHOW]". The desktop shortcut and
; autostart stay the way the user left them. /BAR and /SHOW say how to start the app again.
Function .onInit
  StrCpy $IsUpdate 0
  StrCpy $After ""
  ${GetParameters} $R0
  ClearErrors
  ${GetOptions} $R0 "/UPDATE" $R1
  IfErrors done
  StrCpy $IsUpdate 1
  !insertmacro UnselectSection ${SecDesktop}
  ReadRegStr $R2 HKCU "${RUN_KEY}" "MSHLbar"
  StrCmp $R2 "" 0 keep_autostart
  ReadRegStr $R2 HKCU "${RUN_KEY}" "${OLD_RUN}"
  StrCmp $R2 "" 0 keep_autostart
    !insertmacro UnselectSection ${SecAutostart}
  keep_autostart:
  ClearErrors
  ${GetOptions} $R0 "/BAR" $R1
  IfErrors +2
    StrCpy $After "bar"
  ClearErrors
  ${GetOptions} $R0 "/SHOW" $R1
  IfErrors +2
    StrCpy $After "show"
  done:
FunctionEnd

Function .onInstSuccess
  StrCmp $IsUpdate 1 0 end
  StrCmp $After "bar" 0 +3
    Exec '"$INSTDIR\${EXE}" --bar'
    Goto end
  StrCmp $After "show" 0 end
    Exec '"$INSTDIR\${EXE}"'
  end:
FunctionEnd
