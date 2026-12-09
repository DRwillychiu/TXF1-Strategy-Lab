@echo off
REM verify.bat - Willy's double-click entry. The checks live in tools\verify_suite.py.
REM GitHub Actions runs that same file on windows-latest.
REM   verify.bat
REM   verify.bat report.xlsx baseline.json
REM This file must stay pure ASCII + CRLF, or cmd.exe garbles it.
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
set PYTHONUTF8=1
cd /d %~dp0
if "%~1"=="" (
  python tools\verify_suite.py
) else (
  python tools\verify_suite.py "%~1" "%~2"
)
if errorlevel 1 goto FAIL
echo.
echo ALL PASS - OK to commit
exit /b 0
:FAIL
echo.
echo FAILED - STOP. Do not commit. Send the lines marked x to Claude.
exit /b 1
