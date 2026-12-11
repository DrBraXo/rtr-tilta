@echo off
rem Tilta configurator: runs TiltaConfig.jar with the game's own Java, without a
rem console window (javaw). Falls back to a Java installed on the system.
setlocal
cd /d "%~dp0"
set "TILTA_JAVAW=%~dp0jre\windows64\bin\javaw.exe"
if exist "%TILTA_JAVAW%" goto run
set "TILTA_JAVAW=javaw"
where javaw >nul 2>nul && goto run
echo Java not found: no jre\windows64 next to this file and no javaw on PATH.
echo Run TiltaConfig.bat from the Rise to Ruins folder, or reinstall Tilta.
pause
exit /b 1
:run
start "" "%TILTA_JAVAW%" -jar "%~dp0TiltaConfig.jar" %*
