@echo off
setlocal
cd /d "%~dp0"

echo ============================================
echo ChronoTrace Windows Setup
echo ============================================
echo.

where py >nul 2>&1
if %errorlevel%==0 (
    set PY=py
    goto :found
)

where python >nul 2>&1
if %errorlevel%==0 (
    set PY=python
    goto :found
)

echo Python 3.11+ is required.
echo Download it from https://www.python.org/
echo Then run this file again.
pause
exit /b 1

:found
echo Python detected.
%PY% --version
echo.
echo ChronoTrace uses only Python standard-library modules.
echo No runtime packages are required.
echo.
echo Starting ChronoTrace...
%PY% app\chronotrace.py

endlocal
