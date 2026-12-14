@echo off
rem Builds the distributable  dist\DCS-Monitor-Tool.exe  (the only file a release needs).
rem Requires:  pip install pyinstaller
cd /d "%~dp0"

python -m PyInstaller --noconfirm --distpath dist --workpath build DCSMonitorTool.spec || exit /b 1

echo.
echo Done:  dist\DCS-Monitor-Tool.exe
