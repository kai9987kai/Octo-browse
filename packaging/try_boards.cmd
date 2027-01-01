@echo off
setlocal
if exist "%~dp0OctoBrowse-4.6.exe" (
    start "" "%~dp0OctoBrowse-4.6.exe" --research-demo
    exit /b
)
if exist "%~dp0OctoBrowse-4.5.exe" (
    start "" "%~dp0OctoBrowse-4.5.exe" --research-demo
    exit /b
)
if exist "%~dp0OctoBrowse-4.4.exe" (
    start "" "%~dp0OctoBrowse-4.4.exe" --research-demo
    exit /b
)
if exist "%~dp0OctoBrowse-4.3.exe" (
    start "" "%~dp0OctoBrowse-4.3.exe" --research-demo
    exit /b
)
if exist "%~dp0OctoBrowse-4.2.exe" (
    start "" "%~dp0OctoBrowse-4.2.exe" --research-demo
    exit /b
)
if exist "%~dp0OctoBrowse-4.1.exe" (
    start "" "%~dp0OctoBrowse-4.1.exe" --research-demo
    exit /b
)
if exist "%~dp0OctoBrowse-4.0.exe" (
    start "" "%~dp0OctoBrowse-4.0.exe" --research-demo
    exit /b
)
pushd "%~dp0.." || exit /b 1
set "OCTO_PYTHON=python"
if exist ".venv\Scripts\python.exe" set "OCTO_PYTHON=.venv\Scripts\python.exe"
"%OCTO_PYTHON%" main.py --research-demo
set "OCTO_STATUS=%ERRORLEVEL%"
popd
exit /b %OCTO_STATUS%
