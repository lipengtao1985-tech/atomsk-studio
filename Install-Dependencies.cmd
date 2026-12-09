@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
py -3.11 -m venv .venv
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m pip --isolated install --no-cache-dir --progress-bar off --timeout 30 --retries 2 --require-hashes -r requirements-core.lock.txt
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m pip check
if errorlevel 1 goto failed
echo Installation finished. Start with Start-AtomskStudio.cmd
pause
exit /b 0
:failed
echo Installation failed. Python 3.11 x64 and internet access are required.
pause
exit /b 1
