@echo off
setlocal
cd /d "%~dp0"

where py >nul 2>&1
if %errorlevel%==0 (
    py app\chronotrace.py
    goto :end
)

where python >nul 2>&1
if %errorlevel%==0 (
    python app\chronotrace.py
    goto :end
)

echo.
echo Python was not found.
echo Please install Python 3.11 or later from https://www.python.org/
echo During installation, tick "Add Python to PATH".
echo.
pause

:end
endlocal
