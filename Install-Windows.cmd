@echo off
cd /d "%~dp0"
where uv >nul 2>nul
if errorlevel 1 (
  echo Install uv from https://docs.astral.sh/uv/ then reopen this file.
  pause
  exit /b 1
)
set PYTHONIOENCODING=utf-8
uv run --python 3.12 --script install.py
pause
