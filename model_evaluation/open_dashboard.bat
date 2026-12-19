@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" run.py dashboard
".venv\Scripts\python.exe" run.py open-dashboard
