@echo off
rem Builds the distributable:
rem   dist\DCS Monitor Tool.exe   - the single .exe
rem   dist\DCS Monitor Tool.zip   - that .exe + the user readme
rem Requires:  pip install pyinstaller
cd /d "%~dp0"

python -m PyInstaller --noconfirm --onefile --windowed --noupx --name "DCS Monitor Tool" ^
  --icon "%~dp0icon.ico" --add-data "%~dp0icon.ico;." --add-data "%~dp0logo\header_logo_*.png;." --version-file "%~dp0version_info.txt" ^
  --distpath dist --workpath build --specpath build dcs_monitor_tool.py || exit /b 1

powershell -NoProfile -Command "Compress-Archive -Force -Path 'dist\DCS Monitor Tool.exe','README - DCS Monitor Tool.txt' -DestinationPath 'dist\DCS Monitor Tool.zip'"

echo.
echo Done:  dist\DCS Monitor Tool.zip   (DCS Monitor Tool.exe + README)
