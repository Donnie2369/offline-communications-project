@echo off
rem KJ6TTN offline library, personal edition: start it and open the browser.
cd /d "%~dp0"
set ARCH=amd64
if /I "%PROCESSOR_ARCHITECTURE%"=="ARM64" set ARCH=arm64
title KJ6TTN offline library (leave this window open)
"bin\windows-%ARCH%\kj6ttn-personal.exe" %*
if errorlevel 1 pause
