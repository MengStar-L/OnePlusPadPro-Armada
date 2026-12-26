@echo off
setlocal
cd /d "%~dp0"
chcp 65001 >nul
set "PYTHONUTF8=1"
set "PYTHONPATH="
set "PYTHONOPTIMIZE="
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" -X utf8 -IB flash.py %*
) else (
  python -X utf8 -IB flash.py %*
)
set "RC=%ERRORLEVEL%"
pause
exit /b %RC%
