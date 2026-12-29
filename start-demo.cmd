@echo off
setlocal
cd /d "%~dp0"
set MEDISCRIBE_DEMO_MODE=true
set MEDISCRIBE_DATABASE_URL=sqlite:///./data/phase1.db
set MEDISCRIBE_STORAGE_DIR=./data/phase1-audio
set MEDISCRIBE_DEVICE=cpu
set VITE_API_URL=http://127.0.0.1:8000
if not exist .env copy .env.example .env >nul
if not exist .venv\Scripts\python.exe python -m venv .venv
if errorlevel 1 goto failed
set PY=.venv\Scripts\python.exe
%PY% -m pip install -r requirements.txt || goto failed
call npm.cmd install --no-audit --no-fund || goto failed
%PY% -m app.accounts setup || goto failed
%PY% -m pytest -q || goto failed
call npm.cmd run build || goto failed
%PY% launch_demo.py || goto failed
exit /b 0
:failed
echo Setup or checks failed. See the error above. Internet access is required for first installation.
pause
exit /b 1
