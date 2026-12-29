@echo off
setlocal
cd /d "%~dp0"
set "PY=.venv-real\Scripts\python.exe"
if not exist "%PY%" (
  echo Set up .venv-real first. See docs\PHASE2.md.
  exit /b 1
)
set "MEDISCRIBE_DEMO_MODE=false"
set "MEDISCRIBE_DATABASE_URL=sqlite:///./data/phase2.db"
set "MEDISCRIBE_STORAGE_DIR=./data/phase2-audio"
set "MEDISCRIBE_DEVICE=cpu"
set "MEDISCRIBE_CORS_ORIGINS=http://127.0.0.1:8001"
set "HF_HUB_OFFLINE=1"
set "HF_HUB_DISABLE_TELEMETRY=1"
if not "%~1"=="" goto smoke
"%PY%" -m app.accounts setup || exit /b 1
set "VITE_API_URL=http://127.0.0.1:8001"
call npm.cmd run build -- --outDir dist-real || exit /b 1
"%PY%" launch_real.py
exit /b %errorlevel%
:smoke
"%PY%" -m app.smoke %*
exit /b %errorlevel%
