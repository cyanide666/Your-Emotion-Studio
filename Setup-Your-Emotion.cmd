@echo off
setlocal
cd /d "%~dp0"
title Your Emotion Studio Setup
where node >nul 2>&1 || (echo Install Node.js LTS from https://nodejs.org/en/download and reopen this setup. & goto failed)
py -3.12 -c "import sys; assert sys.maxsize > 2**32" >nul 2>&1 || (echo Install 64-bit Python 3.12 from https://www.python.org/downloads/windows/ and reopen this setup. & goto failed)
if not exist .venv\Scripts\python.exe py -3.12 -m venv .venv
if errorlevel 1 goto failed
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed
".venv\Scripts\python.exe" configure.py
if errorlevel 1 goto failed
".venv\Scripts\python.exe" setup_models.py
if errorlevel 1 goto failed
".venv\Scripts\python.exe" render.py --check
if errorlevel 1 goto failed
echo.
echo SETUP READY. Install Codex CLI if needed: npm install -g @openai/codex
echo Then open Start-Your-Emotion.cmd and connect your own accounts.
pause
exit /b 0
:failed
echo Setup stopped. Correct the message above and run setup again.
pause
exit /b 1
