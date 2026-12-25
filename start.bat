@echo off
setlocal
cd /d "%~dp0"

echo == Keryx 启动器 ==
if not exist ".venv\Scripts\python.exe" (
  echo 创建虚拟环境 .venv ...
  py -3 -m venv .venv 2>nul
  if errorlevel 1 python -m venv .venv
)

if exist ".venv\Scripts\python.exe" (
  set "PY=.venv\Scripts\python.exe"
) else (
  set "PY=python"
)

%PY% -m pip install -r requirements.txt -e .
if errorlevel 1 (
  echo 依赖安装失败，请检查网络和 Python 版本。
  exit /b 1
)

echo 启动后打开：http://127.0.0.1:8000
echo API 文档：http://127.0.0.1:8000/api/docs
%PY% -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
