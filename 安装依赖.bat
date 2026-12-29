@echo off
setlocal EnableExtensions DisableDelayedExpansion
chcp 65001 >nul
cd /d "%~dp0" || goto failed
title 安装英歌舞教学软件依赖
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
set "VENV_PY=.venv\Scripts\python.exe"
set "PIP_DISABLE_PIP_VERSION_CHECK=1"
if not exist "check_runtime.py" goto incomplete
if not exist "requirements.txt" goto incomplete
if exist "%VENV_PY%" goto verify
if exist ".venv" goto broken
echo 正在查找 Python 3.12 64 位...
python check_runtime.py >nul 2>nul
if not errorlevel 1 goto defaultpy
py -3.12 check_runtime.py >nul 2>nul
if not errorlevel 1 goto launcher
set "UV_PY="
for /f "delims=" %%I in ('uv python find --no-python-downloads --system 3.12 2^>nul') do set "UV_PY=%%I"
if not defined UV_PY goto missing
"%UV_PY%" check_runtime.py || goto missing
"%UV_PY%" -m venv .venv || goto broken
goto verify
:defaultpy
python -m venv .venv || goto broken
goto verify
:launcher
py -3.12 -m venv .venv || goto broken
:verify
"%VENV_PY%" check_runtime.py || goto broken
"%VENV_PY%" -m pip --version || goto broken
echo 正在检查项目依赖，首次安装需要联网，请耐心等待...
"%VENV_PY%" -m pip install --retries 3 --timeout 45 -r requirements.txt
if errorlevel 1 (
  echo 依赖安装失败，请检查网络、磁盘空间和上方的包名。网络恢复后可再次双击此脚本。
  goto failed
)
"%VENV_PY%" -m pip check || goto failed
"%VENV_PY%" check_runtime.py --ffmpeg || goto failed
echo 环境检查通过，请双击 启动.cmd。
pause
exit /b 0
:incomplete
echo 安装文件不完整，请恢复 check_runtime.py 和 requirements.txt。
goto failed
:missing
echo 未找到 Python 3.12 64 位。请安装并勾选 Add python.exe to PATH 后重试。
goto failed
:broken
echo 请确认 .venv 使用 Python 3.12 64 位并包含 pip。请先备份已有环境，不会自动覆盖。
:failed
echo 安装未完成，请查看上方提示。
pause
exit /b 1
