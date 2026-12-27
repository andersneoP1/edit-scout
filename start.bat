@echo off
setlocal
pushd "%~dp0" || exit /b 1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0start.ps1" %*
if errorlevel 1 (
    popd
    echo EditScout could not start.
    if "%~1"=="" pause
    exit /b 1
)
popd
exit /b 0
