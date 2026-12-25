@echo off
rem Copy or update the library from a station, with a code from its Manager.
cd /d "%~dp0"
set ARCH=amd64
if /I "%PROCESSOR_ARCHITECTURE%"=="ARM64" set ARCH=arm64
title KJ6TTN offline library: get or update
"bin\windows-%ARCH%\kj6ttn-personal.exe" get %*
pause
