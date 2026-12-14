@echo off
rem Rebuild PitchLab (onedir) with PyInstaller.
setlocal
cd /d "%~dp0"
python -m PyInstaller --noconfirm --clean app.spec
if errorlevel 1 (
  echo Build failed.
  exit /b 1
)
echo.
echo Output: %~dp0dist\PitchLab\PitchLab.exe
