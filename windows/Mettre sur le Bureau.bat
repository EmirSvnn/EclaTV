@echo off
setlocal
cd /d "%~dp0"
set "ENVDIR=%LOCALAPPDATA%\EclaTV-python"
if not exist "%ENVDIR%\pret-3.txt" set "ENVDIR=%LOCALAPPDATA%\Mirador-python"
if not exist "%ENVDIR%\pret-3.txt" goto pas_pret
set "ECLA=%CD%"
powershell -NoProfile -Command "$l=(New-Object -ComObject WScript.Shell).CreateShortcut([IO.Path]::Combine([Environment]::GetFolderPath('Desktop'),'EclaTV.lnk')); $l.TargetPath=$env:ENVDIR+'\Scripts\pythonw.exe'; $l.Arguments='-m eclatv'; $l.WorkingDirectory=$env:ECLA; $l.IconLocation=$env:ECLA+'\eclatv\images\eclatv.ico'; $l.Save()" || goto echec
echo Le raccourci EclaTV est sur ton Bureau. Ne deplace pas ce dossier, sinon relance ce fichier.
pause
exit /b 0
:pas_pret
echo Lance d'abord "Lancer EclaTV.bat" une fois, puis reviens ici.
pause
exit /b 1
:echec
echo Le raccourci n'a pas pu etre cree.
pause
exit /b 1
