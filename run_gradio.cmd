@echo off
setlocal
cd /d "%~dp0"

set "RUNNER="
where uv >nul 2>nul
if not errorlevel 1 set "RUNNER=uv run --extra ui main.py"

if not defined RUNNER if exist ".venv\Scripts\python.exe" set "RUNNER=.venv\Scripts\python.exe main.py"

if not defined RUNNER (
    echo 未找到 uv 或 .venv，请先安装 uv 并执行: uv sync --extra ui
    pause
    exit /b 1
)

%RUNNER%
if errorlevel 1 pause
endlocal
