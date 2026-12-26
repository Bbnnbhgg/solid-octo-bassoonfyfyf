@echo off
rem AnimForge setup: makes .venv in this folder and puts six Python packages into it (about 400 MB). Nothing outside this folder changes.
setlocal
cd /d "%~dp0"
set "PYEXE="
for %%P in ("py -3" "python") do if not defined PYEXE (%%~P -c "import sys; sys.exit(sys.version_info < (3, 12))" >nul 2>nul && set "PYEXE=%%~P")
if not defined PYEXE (
  echo Python 3.12 or newer was not found. Get it from python.org, tick "Add python.exe to PATH", then run setup.cmd again.
  if not defined AF_NOPAUSE pause
  exit /b 1
)
if not exist ".venv\Scripts\python.exe" (%PYEXE% -m venv .venv || goto bad)
".venv\Scripts\python.exe" -m pip install --disable-pip-version-check -r requirements.txt || goto bad
".venv\Scripts\python.exe" setup_check.py || goto bad
if not defined AF_NOPAUSE pause
exit /b 0
:bad
echo.
echo Setup did not finish. The lines above say why. Fix that and run setup.cmd again.
if not defined AF_NOPAUSE pause
exit /b 1
