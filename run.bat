@echo off
REM 一键启动视频素材 AI 重命名工具
cd /d "%~dp0"

REM 优先使用本目录下的虚拟环境（若存在）
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -m app.main
) else (
    python -m app.main
)

if errorlevel 1 pause
