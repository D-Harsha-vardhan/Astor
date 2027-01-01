@echo off
REM ============================================================
REM  Astor - your own browser for AI agents (desktop app)
REM  Double-click this file. Astor opens in its OWN window.
REM  No Chrome, no Edge, no browser tab needed.
REM  Requires Node.js 18+ from https://nodejs.org
REM ============================================================
cd /d "%~dp0"
title Astor Browser

where node >nul 2>nul
if errorlevel 1 (
  echo.
  echo  Astor needs Node.js ^(free^) to run its built-in engine.
  echo  Download it from https://nodejs.org  ^(choose the LTS version^),
  echo  install it, then double-click this file again.
  echo.
  pause
  exit /b 1
)

if not exist "node_modules\electron\dist\electron.exe" (
  echo.
  echo  First run: installing Astor's browser engine ^(one time, ~1 minute^)...
  echo.
  call npm install --no-audit --no-fund
  if errorlevel 1 (
    echo.
    echo  Install failed. Check your internet connection and try again.
    pause
    exit /b 1
  )
)

echo.
echo  Starting Astor browser...
start "" "node_modules\electron\dist\electron.exe" .
exit /b 0
