@echo off
setlocal
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
if not exist "%~dp0.venv\Scripts\python.exe" (
 echo Run Install-Dependencies.cmd first.
 pause
 exit /b 1
)
"%~dp0.venv\Scripts\python.exe" "%~dp0launch.py"
if errorlevel 1 pause
