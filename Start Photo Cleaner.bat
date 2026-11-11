@echo off
rem Double-click to start Photo Cleaner. Keep this window open while you use it.
cd /d "%~dp0"
if exist venv\Scripts\python.exe (
  venv\Scripts\python.exe scripts\start_ui.py
) else (
  python scripts\start_ui.py
)
if errorlevel 1 pause
