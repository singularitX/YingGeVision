@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul
cd /d "%~dp0" || goto failed
title 英歌舞 AI 教学
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
set "APP_PY=.venv\Scripts\python.exe"
if not exist "check_runtime.py" (
  echo 缺少 check_runtime.py，请从完整软件包恢复。
  goto failed
)
if not exist "%APP_PY%" (
  echo 没有找到项目虚拟环境，正在检查默认 Python。
  set "APP_PY=python"
)
"%APP_PY%" check_runtime.py --start
if errorlevel 1 (
  echo 请检查上方提示，环境异常时请先双击 安装依赖.bat。
  goto failed
)
"%APP_PY%" -u app.py
if errorlevel 1 goto failed
exit /b 0
:failed
echo 启动失败，请保留窗口中的错误信息。
pause
exit /b 1
