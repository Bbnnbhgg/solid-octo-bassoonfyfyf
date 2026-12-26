@echo off
if not exist "%~dp0.venv\Scripts\python.exe" (echo ERROR E_NOT_SET_UP: AnimForge is not set up yet. Run "%~dp0setup.cmd" once.& exit /b 1)
"%~dp0.venv\Scripts\python.exe" "%~dp0af.py" %*
