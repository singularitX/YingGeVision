@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul
cd /d "%~dp0" || exit /b 1
if not exist ".venv\Scripts\python.exe" (
  echo 请先双击 安装依赖.bat，完成项目环境安装。
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -I -B deepseek_credentials.py
if errorlevel 1 (
  echo 无法打开配置窗口，请检查 Python 是否包含 Tkinter。
  pause
  exit /b 1
)
