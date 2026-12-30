@echo off
cd /d "%~dp0"
py -3.12 launch_schedule_builder.py
if errorlevel 1 pause
