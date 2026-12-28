@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Parsis7 requires the project Python environment. See README.md.
    pause
    exit /b 1
)
".venv\Scripts\python.exe" -B "main.py" %*
set "RESULT=%ERRORLEVEL%"
if not "%RESULT%"=="0" pause
exit /b %RESULT%
