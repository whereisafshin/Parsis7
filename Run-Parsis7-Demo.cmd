@echo off
setlocal
cd /d "%~dp0"
call Run-Parsis7.cmd --demo %*
exit /b %ERRORLEVEL%
