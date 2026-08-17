@echo off
setlocal
cd /d "%~dp0"

where py >nul 2>&1
if %errorlevel%==0 (
    set PY=py
) else (
    set PY=python
)

echo Installing/updating runtime and build dependencies...
%PY% -m pip install --upgrade -r requirements.txt pyinstaller

echo.
echo Building ChronoTrace.exe...
%PY% -m PyInstaller ^
  --noconfirm ^
  --clean ^
  --windowed ^
  --collect-all tkinterdnd2 ^
  --name ChronoTrace ^
  app\chronotrace.py

echo.
echo ============================================
echo Build complete.
echo Executable location:
echo dist\ChronoTrace\ChronoTrace.exe
echo ============================================
pause
endlocal
