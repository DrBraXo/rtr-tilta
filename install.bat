@echo off
rem Tilta installer wrapper. Passes everything through to install.ps1.
rem If the game lives under Program Files, right-click this file -> Run as administrator.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" %*
echo.
pause
