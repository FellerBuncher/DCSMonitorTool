@echo off
rem Builds the distributable:
rem   dist\DCS Monitor Tool.exe   - the single .exe
rem   dist\DCS Monitor Tool.zip   - that .exe + the user readme
rem   dist\DCS-Monitor-Tool.exe   - copy of the .exe for the self-update
rem Requires:  pip install pyinstaller
cd /d "%~dp0"

python -m PyInstaller --noconfirm --distpath dist --workpath build DCSMonitorTool.spec || exit /b 1

rem the bare .exe under this name is what the self-update downloads: attach it to every release
copy /y "dist\DCS Monitor Tool.exe" "dist\DCS-Monitor-Tool.exe" >nul

powershell -NoProfile -Command "Compress-Archive -Force -Path 'dist\DCS Monitor Tool.exe','README - DCS Monitor Tool.txt' -DestinationPath 'dist\DCS Monitor Tool.zip'"

echo.
echo Done:  dist\DCS Monitor Tool.zip   (DCS Monitor Tool.exe + README)
