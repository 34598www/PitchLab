@echo off
rem Build smstretch.dll with MinGW-w64 g++ (put g++ on PATH or set MINGW_BIN).
setlocal
cd /d "%~dp0"
if defined MINGW_BIN set "PATH=%MINGW_BIN%;%PATH%"
g++ -O3 -std=c++17 -shared -static -static-libgcc -static-libstdc++ -I. smstretch.cpp -o smstretch.dll
if errorlevel 1 (
  echo Build failed. Is g++ on PATH? e.g. set MINGW_BIN=C:\mingw64\bin
  exit /b 1
)
echo Built: %cd%\smstretch.dll
