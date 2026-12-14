@echo off
chcp 65001 >nul
cd /d "%~dp0"
where py >nul 2>nul
if %errorlevel% equ 0 (
  py -3 scripts\start_gui.py
) else (
  python scripts\start_gui.py
)
if errorlevel 1 pause
