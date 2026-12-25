@echo off
setlocal
cd /d "%~dp0"
set "ENVDIR=%LOCALAPPDATA%\EclaTV-python"
if not exist "%ENVDIR%\pret-3.txt" if exist "%LOCALAPPDATA%\Mirador-python\pret-3.txt" set "ENVDIR=%LOCALAPPDATA%\Mirador-python"
if exist "%ENVDIR%\pret-3.txt" goto lancer
echo Installation de EclaTV. Cela peut prendre quelques minutes.
echo.
set "PY=py -3"
%PY% --version >nul 2>&1 || set "PY=python"
%PY% -c "import sys; sys.exit(sys.version_info < (3, 10) or sys.maxsize < 2**32)" || goto pas_python
%PY% -m venv "%ENVDIR%" || goto echec
"%ENVDIR%\Scripts\python.exe" -m pip install --disable-pip-version-check --only-binary=:all: -r requirements.txt || goto echec
echo ok> "%ENVDIR%\pret-3.txt"
:lancer
start "" "%ENVDIR%\Scripts\pythonw.exe" -m eclatv
exit /b 0
:pas_python
echo Il faut Python 3.10 ou plus recent, en 64 bits.
pause
exit /b 1
:echec
echo.
echo L'installation a echoue. Verifie ta connexion Internet, puis relance ce fichier.
pause
exit /b 1
