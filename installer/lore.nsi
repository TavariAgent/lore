; Built by build.py, which says where everything is.
; It installs for one person, without asking for an administrator, and never touches world_saves.

Unicode true
SetCompressor /SOLID lzma
!include MUI2.nsh
!include nsDialogs.nsh
!include LogicLib.nsh
!include x64.nsh
!include WinVer.nsh

!define KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\lore"
Name "lore"
OutFile "${OUT}"
RequestExecutionLevel user
ManifestDPIAware true
BrandingText "lore ${VERSION}, by Tavari"
InstallDir "$LOCALAPPDATA\Programs\lore"
InstallDirRegKey HKCU "Software\lore" "Folder"
VIProductVersion "${VERSION}.0"
VIAddVersionKey ProductName "lore"
VIAddVersionKey FileDescription "lore, a survival game on one enormous planet"
VIAddVersionKey FileVersion "${VERSION}"
VIAddVersionKey CompanyName "Tavari"
VIAddVersionKey LegalCopyright "Tavari and the lore contributors, MIT licence"

Var Found  ; the folder it is in already, or nothing
Var Update
Var Remove
Var Left  ; what the last page says about the worlds

!define MUI_ICON "${HERE}\lore.ico"
!define MUI_UNICON "${HERE}\lore.ico"
!define MUI_WELCOMEFINISHPAGE_BITMAP "${HERE}\side.bmp"
!define MUI_UNWELCOMEFINISHPAGE_BITMAP "${HERE}\side.bmp"
!define MUI_ABORTWARNING
!define MUI_WELCOMEPAGE_TITLE "lore ${VERSION}"
!define MUI_WELCOMEPAGE_TEXT "This puts the game and all it needs on your computer, for you alone. Nothing else is changed.$\r$\n$\r$\nIf you have it already, your worlds, your keys and your name stay as they are.$\r$\n$\r$\nClose the game first if it is running."
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_TEXT "Play now"
!define MUI_FINISHPAGE_RUN_FUNCTION play
!define MUI_FINISHPAGE_NOAUTOCLOSE
Page custom ask answered  ; first of all, if it is here already: update, or remove?
!define MUI_PAGE_CUSTOMFUNCTION_PRE only_new
!insertmacro MUI_PAGE_WELCOME
!define MUI_PAGE_CUSTOMFUNCTION_PRE only_new
!insertmacro MUI_PAGE_LICENSE "${GAME}\LICENSE"
!insertmacro MUI_PAGE_COMPONENTS
!define MUI_PAGE_CUSTOMFUNCTION_PRE only_new
!define MUI_PAGE_CUSTOMFUNCTION_LEAVE ours
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!define MUI_COMPONENTSPAGE_TEXT_TOP "This removes lore from your computer. Your worlds, and the key that proves your name is yours, stay unless you tick them."
!insertmacro MUI_UNPAGE_COMPONENTS
!insertmacro MUI_UNPAGE_INSTFILES
!define MUI_FINISHPAGE_TITLE "lore is gone"
!define MUI_FINISHPAGE_TEXT "$Left"
!insertmacro MUI_UNPAGE_FINISH
!insertmacro MUI_LANGUAGE "English"

Function .onInit
  ${IfNot} ${RunningX64}
  ${OrIfNot} ${AtLeastWin10}
    MessageBox MB_ICONSTOP "lore needs Windows 10 or 11, with 64 bits." /SD IDOK
    Abort
  ${EndIf}
  ReadRegStr $Found HKCU "Software\lore" "Folder"
  ${IfNot} ${FileExists} "$Found\uninstall.exe"
    StrCpy $Found ""
  ${EndIf}
FunctionEnd

Function ask
  ${If} $Found == ""
    Abort
  ${EndIf}
  !insertmacro MUI_HEADER_TEXT "lore is on this computer already" "$Found"
  nsDialogs::Create 1018
  Pop $0
  ${NSD_CreateFirstRadioButton} 0 10u 100% 12u "Update it, or repair it"
  Pop $Update
  ${NSD_CreateLabel} 12u 24u 95% 20u "Puts version ${VERSION} in its place. Your worlds, your keys and your name stay as they are."
  Pop $0
  ${NSD_CreateAdditionalRadioButton} 0 56u 100% 12u "Remove it"
  Pop $Remove
  ${NSD_CreateLabel} 12u 70u 95% 20u "Opens the uninstaller. It asks whether your worlds should go as well."
  Pop $0
  ${NSD_Check} $Update
  ${NSD_SetFocus} $Update
  nsDialogs::Show
FunctionEnd

Function answered
  ${NSD_GetState} $Remove $0
  ${If} $0 == ${BST_CHECKED}
    Exec '"$Found\uninstall.exe"'
    Quit
  ${EndIf}
  StrCpy $INSTDIR $Found
FunctionEnd

Function only_new
  ${If} $Found != ""
    Abort  ; which leaves out this page, and not the whole thing
  ${EndIf}
FunctionEnd

; A folder is ours if it is new, empty, or has our own uninstaller in it. An update empties it, so it must never be somebody's copy of the source, or their documents.
!macro ours
  ${If} ${FileExists} "$INSTDIR\*.*"
  ${AndIfNot} ${FileExists} "$INSTDIR\uninstall.exe"
    FindFirst $0 $1 "$INSTDIR\*.*"
    ${DoWhile} $1 != ""
      ${If} $1 != "."
      ${AndIf} $1 != ".."
      ${AndIf} $1 != "world_saves"  ; what stays behind if one uninstalls and keeps their worlds
        FindClose $0
        MessageBox MB_ICONEXCLAMATION "There is something else in this folder. Please choose an empty one, or a new one." /SD IDOK
        Abort
      ${EndIf}
      FindNext $0 $1
    ${Loop}
    FindClose $0
  ${EndIf}
!macroend

Function ours
  !insertmacro ours
FunctionEnd

Function play
  SetOutPath "$INSTDIR"
  Exec '"$INSTDIR\python\pythonw.exe" "$INSTDIR\play.pyw"'
FunctionEnd

!macro clear
  ; All of ours and nothing else: what people made is in world_saves
  RMDir /r "$INSTDIR\python"
  RMDir /r "$INSTDIR\world_base"
  RMDir /r "$INSTDIR\world_assets"
  RMDir /r "$INSTDIR\engine_tools"
  RMDir /r "$INSTDIR\site"
  RMDir /r "$INSTDIR\documents"
  Delete "$INSTDIR\play.pyw"
  Delete "$INSTDIR\lore.ico"
  Delete "$INSTDIR\servers.txt"
  Delete "$INSTDIR\LICENSE"
  Delete "$INSTDIR\README.md"
  Delete "$INSTDIR\CHANGES.md"
!macroend

; Windows deletes no library that is in use, so that is how to find out. It would be deleted a moment later anyway.
!macro closed
  ${If} ${FileExists} "$INSTDIR\python\python314t.dll"
    ClearErrors
    Delete "$INSTDIR\python\python314t.dll"
    ${If} ${Errors}
      MessageBox MB_ICONEXCLAMATION "lore is still running, or a server of yours. Close it, then try again." /SD IDOK
      Abort
    ${EndIf}
  ${EndIf}
!macroend

Section "lore" main
  SectionIn RO
  !insertmacro ours  ; again, for those who install without a window
  !insertmacro closed
  !insertmacro clear
  SetOutPath "$INSTDIR"
  File /r "${GAME}\*.*"
  WriteUninstaller "$INSTDIR\uninstall.exe"
  WriteRegStr HKCU "Software\lore" "Folder" "$INSTDIR"
  CreateShortcut "$SMPROGRAMS\lore.lnk" "$INSTDIR\python\pythonw.exe" '"$INSTDIR\play.pyw"' "$INSTDIR\lore.ico" 0 SW_SHOWNORMAL "" "A survival game on one enormous planet"
  CreateShortcut "$SMPROGRAMS\Uninstall lore.lnk" "$INSTDIR\uninstall.exe"
  WriteRegStr HKCU "${KEY}" "DisplayName" "lore"
  WriteRegStr HKCU "${KEY}" "Publisher" "Tavari"
  WriteRegStr HKCU "${KEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${KEY}" "DisplayIcon" "$INSTDIR\lore.ico"
  WriteRegStr HKCU "${KEY}" "URLInfoAbout" "https://loregame.online"
  WriteRegStr HKCU "${KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${KEY}" "UninstallString" '"$INSTDIR\uninstall.exe"'
  WriteRegStr HKCU "${KEY}" "QuietUninstallString" '"$INSTDIR\uninstall.exe" /S'
  WriteRegDWORD HKCU "${KEY}" "EstimatedSize" ${KILOBYTES}
  WriteRegDWORD HKCU "${KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${KEY}" "NoRepair" 1
SectionEnd

Section "Shortcut on the desktop" desk
  SetOutPath "$INSTDIR"
  CreateShortcut "$DESKTOP\lore.lnk" "$INSTDIR\python\pythonw.exe" '"$INSTDIR\play.pyw"' "$INSTDIR\lore.ico" 0
SectionEnd

!insertmacro MUI_FUNCTION_DESCRIPTION_BEGIN
  !insertmacro MUI_DESCRIPTION_TEXT ${main} "The game, with the Python it runs on."
  !insertmacro MUI_DESCRIPTION_TEXT ${desk} "It is in the Start menu either way."
!insertmacro MUI_FUNCTION_DESCRIPTION_END

Section "un.The game" un_main
  SectionIn RO
  SetOutPath "$TEMP"  ; Windows removes no folder that somebody stands in
  !insertmacro closed
  !insertmacro clear
  Delete "$SMPROGRAMS\lore.lnk"
  Delete "$SMPROGRAMS\Uninstall lore.lnk"
  Delete "$DESKTOP\lore.lnk"
  ; A server that begins with the computer goes too, if it is this copy that it runs from. Its second line says so.
  ${If} ${FileExists} "$SMSTARTUP\lore-server.cmd"
    FileOpen $0 "$SMSTARTUP\lore-server.cmd" r
    FileRead $0 $1
    FileRead $0 $1
    FileClose $0
    ${If} $1 == 'cd /d "$INSTDIR"$\r$\n'
      Delete "$SMSTARTUP\lore-server.cmd"
    ${EndIf}
  ${EndIf}
  DeleteRegKey HKCU "${KEY}"
  DeleteRegKey HKCU "Software\lore"
SectionEnd

Section /o "un.My worlds and my key" un_worlds
  RMDir /r "$INSTDIR\world_saves"
SectionEnd

Section "-un.last"
  StrCpy $Left "Nothing of it is left on this computer."
  ${If} ${FileExists} "$INSTDIR\world_saves\*.*"
    StrCpy $Left "Your worlds and your key are still in$\r$\n$\r$\n$INSTDIR\world_saves$\r$\n$\r$\nIf you install lore there again, it finds them."
  ${EndIf}
  Delete "$INSTDIR\uninstall.exe"
  RMDir "$INSTDIR"  ; only if it is empty
SectionEnd

!insertmacro MUI_UNFUNCTION_DESCRIPTION_BEGIN
  !insertmacro MUI_DESCRIPTION_TEXT ${un_main} "The game, its shortcuts, and the Python it runs on."
  !insertmacro MUI_DESCRIPTION_TEXT ${un_worlds} "This cannot be undone. Without the key, nobody can take back a name you have on a server."
!insertmacro MUI_UNFUNCTION_DESCRIPTION_END
