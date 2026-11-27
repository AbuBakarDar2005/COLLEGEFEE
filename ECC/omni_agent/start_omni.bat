@echo off
title OmniDesk Voice Assistant
cd /d "%~dp0"
echo ===================================================
echo Starting OmniDesk Voice Assistant...
echo ===================================================
if exist venv\Scripts\python.exe (
    call venv\Scripts\activate.bat
    python main.py
) else (
    python main.py
)
pause

