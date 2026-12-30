@echo off
cd /d "%~dp0"
py -3.12 schedule_builder_startup.py
if errorlevel 1 pause
