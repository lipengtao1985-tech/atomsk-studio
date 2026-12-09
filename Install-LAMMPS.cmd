@echo off
setlocal
cd /d "%~dp0"
set PYTHONUTF8=1
".venv\Scripts\python.exe" -m pip --isolated install --require-hashes -r requirements-lammps.lock.txt
if errorlevel 1 (pause & exit /b 1)
echo LAMMPS installed separately under its upstream license.
pause
