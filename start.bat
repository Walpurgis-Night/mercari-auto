@echo off
cd /d "%~dp0"
call .venv\Scriptsctivate.bat
python -m mercari_auto
if errorlevel 1 pause
