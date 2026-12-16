@echo off
rem Runs the Belib collector every 5 minutes on this PC (keep the window open, PC awake).
rem Use it as a backup to GitHub Actions, or instead of it. Needs Python on PATH, nothing to install.
cd /d "%~dp0"
title Belib collector
:loop
python collect.py
timeout /t 300 /nobreak >nul
goto loop
