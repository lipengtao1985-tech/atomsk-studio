@echo off
setlocal
cd /d "%~dp0"
where conda >nul 2>nul
if errorlevel 1 goto missing
call conda create --yes --prefix "%~dp0.materials-conda" --file "%~dp0materials-conda-win64.lock.txt"
if errorlevel 1 goto failed
echo Material tools installed.
pause
exit /b 0
:missing
echo Install Miniforge, then run this script from Miniforge Prompt.
echo Official source: https://github.com/conda-forge/miniforge
pause
exit /b 1
:failed
echo Installation failed. The existing application has not been modified.
pause
exit /b 1
