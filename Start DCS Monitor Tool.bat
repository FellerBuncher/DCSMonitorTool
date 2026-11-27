@echo off
rem Starts the DCS Monitor Tool without a console window.
cd /d "%~dp0"
where pythonw >nul 2>nul
if errorlevel 1 (
    echo Python 3 is required. Install it from https://www.python.org/downloads/ ^(tick "Add python.exe to PATH"^).
    pause
    exit /b 1
)
start "" pythonw "%~dp0dcs_monitor_tool.py"
