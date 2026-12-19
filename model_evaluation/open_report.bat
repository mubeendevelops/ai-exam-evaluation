@echo off
cd /d "%~dp0"
".venv\Scripts\python.exe" run.py report
".venv\Scripts\python.exe" run.py open-report
