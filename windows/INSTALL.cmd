@echo off
rem KJ6TTN server for Windows (31 Oct 2026): starts Install-KJ6TTN.ps1 beside this file.
rem Right-click this file and choose "Run as administrator".
title KJ6TTN server install
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Install-KJ6TTN.ps1" %*
echo.
pause
