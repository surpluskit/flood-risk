@echo off
title Flood risk
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0pc\floodrisk.ps1" %*
echo.
pause
