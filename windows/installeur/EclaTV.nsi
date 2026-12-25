; Installeur d'EclaTV. Sans droits d'administrateur : tout va dans le dossier de l'utilisateur.
; makensis -DVERSION=1.5.0 -DDOSSIER=dist\EclaTV -DSORTIE=EclaTV-Setup.exe EclaTV.nsi
Unicode true
ManifestDPIAware true
SetCompressor /SOLID lzma
!include MUI2.nsh
!include FileFunc.nsh
!include LogicLib.nsh
!include x64.nsh

Name "EclaTV"
OutFile "${SORTIE}"
RequestExecutionLevel user
InstallDir "$LOCALAPPDATA\Programs\EclaTV"
InstallDirRegKey HKCU "Software\EclaTV" "Dossier"
BrandingText "EclaTV ${VERSION}"
VIProductVersion "${VERSION}.0"
VIAddVersionKey "ProductName" "EclaTV"
VIAddVersionKey "FileDescription" "Installation d'EclaTV"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "ProductVersion" "${VERSION}"
VIAddVersionKey "LegalCopyright" "EclaTV"

!define FICHE "Software\Microsoft\Windows\CurrentVersion\Uninstall\EclaTV"
!define MUI_ICON "..\eclatv\images\eclatv.ico"
!define MUI_UNICON "..\eclatv\images\eclatv.ico"
!define MUI_WELCOMEFINISHPAGE_BITMAP "cote.bmp"
!define MUI_UNWELCOMEFINISHPAGE_BITMAP "cote.bmp"
!define MUI_HEADERIMAGE
!define MUI_HEADERIMAGE_BITMAP "haut.bmp"
!define MUI_ABORTWARNING
!define MUI_FINISHPAGE_RUN "$INSTDIR\EclaTV.exe"

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "French"
!insertmacro MUI_LANGUAGE "English"
!insertmacro MUI_LANGUAGE "Turkish"

LangString OUVERT ${LANG_FRENCH} "EclaTV est encore ouvert. Ferme-le, puis réessaie."
LangString OUVERT ${LANG_ENGLISH} "EclaTV is still open. Close it, then try again."
LangString OUVERT ${LANG_TURKISH} "EclaTV hâlâ açık. Kapat, sonra tekrar dene."
LangString BITS ${LANG_FRENCH} "EclaTV demande Windows 10 ou 11, en 64 bits."
LangString BITS ${LANG_ENGLISH} "EclaTV needs 64-bit Windows 10 or 11."
LangString BITS ${LANG_TURKISH} "EclaTV için 64 bit Windows 10 veya 11 gerekir."
LangString BUREAU ${LANG_FRENCH} "Raccourci sur le Bureau"
LangString BUREAU ${LANG_ENGLISH} "Desktop shortcut"
LangString BUREAU ${LANG_TURKISH} "Masaüstü kısayolu"

; Attend jusqu'à 30 secondes qu'EclaTV se ferme : son fichier devient alors modifiable.
!macro ATTENDRE un
Function ${un}Attendre
  StrCpy $R0 0
  ${DoWhile} ${FileExists} "$INSTDIR\EclaTV.exe"
    ClearErrors
    FileOpen $R1 "$INSTDIR\EclaTV.exe" a
    ${IfNot} ${Errors}
      FileClose $R1
      Return
    ${EndIf}
    IntOp $R0 $R0 + 1
    ${If} $R0 > 60
      ${If} ${Silent}
        SetErrorLevel 2
        Abort
      ${EndIf}
      MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "$(OUVERT)" IDRETRY encore
      Abort
      encore:
      StrCpy $R0 40
    ${EndIf}
    Sleep 500
  ${Loop}
FunctionEnd
!macroend
!insertmacro ATTENDRE ""
!insertmacro ATTENDRE "un."

Function .onInit
  ${IfNot} ${RunningX64}
    MessageBox MB_OK|MB_ICONSTOP "$(BITS)" /SD IDOK
    Abort
  ${EndIf}
FunctionEnd

Section "EclaTV" PRINCIPAL
  SectionIn RO
  Call Attendre
  ; Les anciens fichiers partent : ceux d'une autre version de Qt se mélangeraient aux nouveaux.
  RMDir /r "$INSTDIR\_internal"
  RMDir /r "$INSTDIR\lecteur"
  SetOutPath "$INSTDIR"
  File /r "${DOSSIER}\*.*"
  WriteUninstaller "$INSTDIR\Desinstaller.exe"
  CreateShortcut "$SMPROGRAMS\EclaTV.lnk" "$INSTDIR\EclaTV.exe"
  WriteRegStr HKCU "Software\EclaTV" "Dossier" "$INSTDIR"
  WriteRegStr HKCU "${FICHE}" "DisplayName" "EclaTV"
  WriteRegStr HKCU "${FICHE}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${FICHE}" "DisplayIcon" "$INSTDIR\EclaTV.exe"
  WriteRegStr HKCU "${FICHE}" "Publisher" "EclaTV"
  WriteRegStr HKCU "${FICHE}" "URLInfoAbout" "https://github.com/EmirSvnn/EclaTV"
  WriteRegStr HKCU "${FICHE}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${FICHE}" "UninstallString" '"$INSTDIR\Desinstaller.exe"'
  WriteRegStr HKCU "${FICHE}" "QuietUninstallString" '"$INSTDIR\Desinstaller.exe" /S'
  WriteRegDWORD HKCU "${FICHE}" "NoModify" 1
  WriteRegDWORD HKCU "${FICHE}" "NoRepair" 1
  ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
  IntFmt $0 "0x%08X" $0
  WriteRegDWORD HKCU "${FICHE}" "EstimatedSize" "$0"
SectionEnd

Section "$(BUREAU)" ICONE
  ; Une mise à jour ne remet pas un raccourci que l'on a supprimé.
  ${GetParameters} $0
  ClearErrors
  ${GetOptions} $0 "/RELANCE" $1
  ${If} ${Errors}
    CreateShortcut "$DESKTOP\EclaTV.lnk" "$INSTDIR\EclaTV.exe"
  ${EndIf}
SectionEnd

Function .onInstSuccess
  ${GetParameters} $0
  ClearErrors
  ${GetOptions} $0 "/RELANCE" $1
  ${IfNot} ${Errors}
    Exec '"$INSTDIR\EclaTV.exe"'
  ${EndIf}
FunctionEnd

Section "Uninstall"
  Call un.Attendre
  Delete "$DESKTOP\EclaTV.lnk"
  Delete "$SMPROGRAMS\EclaTV.lnk"
  RMDir /r "$INSTDIR\_internal"
  RMDir /r "$INSTDIR\lecteur"
  Delete "$INSTDIR\EclaTV.exe"
  Delete "$INSTDIR\Desinstaller.exe"
  RMDir "$INSTDIR"
  DeleteRegKey HKCU "${FICHE}"
  DeleteRegKey HKCU "Software\EclaTV"
  ; Les sources et réglages restent dans %APPDATA%\EclaTV.
SectionEnd
