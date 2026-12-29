@echo off
rem Opens the window. "START-HERE.bat text" opens the text menu instead; "START-HERE.bat download" downloads the data.
title Flood risk
if not "%~1"=="" goto text
start "" powershell -NoProfile -ExecutionPolicy Bypass -STA -WindowStyle Hidden -File "%~dp0pc\window.ps1"
exit /b

:text
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0pc\floodrisk.ps1" %*
echo.
pause
