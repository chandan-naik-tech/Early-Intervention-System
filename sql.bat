@echo off
cd /d "%~dp0backend"
python sql_shell.py || py sql_shell.py
pause
