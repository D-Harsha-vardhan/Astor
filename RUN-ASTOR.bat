@echo off
title Astor
cd /d "%~dp0"
echo Starting Astor...
where py >nul 2>nul && set PY=py || set PY=python
if not exist ".venv" (%PY% -m venv .venv)
call ".venv\Scripts\activate.bat"
python -m pip install -q -r requirements.txt
start "" http://127.0.0.1:8772
python examples\demo_server.py
pause
