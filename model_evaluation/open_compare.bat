@echo off
cd /d "%~dp0"
echo Starting. Your browser opens by itself. Close this window to stop.
".venv\Scripts\python.exe" run.py compare --open
pause
