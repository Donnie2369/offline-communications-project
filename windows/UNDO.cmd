@echo off
rem Undo what INSTALL.cmd changed in Windows (keeps the server and its messages).  Run as administrator.
title KJ6TTN server undo
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Undo-KJ6TTN.ps1" %*
echo.
pause
