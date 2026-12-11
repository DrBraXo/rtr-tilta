@echo off
rem Tilta uninstaller wrapper. Restores the vanilla Core.jar from backup.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0uninstall.ps1" %*
echo.
pause
