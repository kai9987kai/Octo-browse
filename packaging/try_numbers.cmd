@echo off
setlocal
if exist "%~dp0OctoBrowse-4.6.exe" (
    start "" "%~dp0OctoBrowse-4.6.exe" --numbers-demo
    exit /b
)
if exist "%~dp0OctoBrowse-4.5.exe" (
    start "" "%~dp0OctoBrowse-4.5.exe" --numbers-demo
    exit /b
)
if exist "%~dp0OctoBrowse-4.4.exe" (
    start "" "%~dp0OctoBrowse-4.4.exe" --numbers-demo
    exit /b
)
pushd "%~dp0.." || exit /b 1
set "OCTO_PYTHON=python"
if exist ".venv\Scripts\python.exe" set "OCTO_PYTHON=.venv\Scripts\python.exe"
"%OCTO_PYTHON%" main.py --numbers-demo
set "OCTO_STATUS=%ERRORLEVEL%"
popd
exit /b %OCTO_STATUS%
