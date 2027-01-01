@echo off
setlocal
cd /d "%~dp0"
title Your Emotion Studio
if not exist ".venv\Scripts\python.exe" (echo Run Setup-Your-Emotion.cmd first. & pause & exit /b 1)
if not exist "channel-profile.json" (echo Run Setup-Your-Emotion.cmd first. & pause & exit /b 1)
".venv\Scripts\python.exe" -u ye_studio.py
if errorlevel 1 pause
