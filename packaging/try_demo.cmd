@echo off
setlocal
pushd "%~dp0.." || exit /b 1
set "OCTO_PYTHON=python"
if exist ".venv\Scripts\python.exe" set "OCTO_PYTHON=.venv\Scripts\python.exe"
"%OCTO_PYTHON%" examples\compare_tabs.py %*
set "OCTO_STATUS=%ERRORLEVEL%"
popd
exit /b %OCTO_STATUS%
