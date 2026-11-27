# DCS Monitor Tool – import

Target location: `F:\@Claude\Game-PC\DCSMonitorTool` (any folder works; scripts use relative paths).

## Just use it (no Python)

`dist\DCS Monitor Tool.exe` is the ready build; `dist\DCS Monitor Tool.zip` is the release package (exe + end-user
readme). Copy the exe anywhere and run it. On first start it creates `%APPDATA%\DCSMonitorTool\settings.json`
with the standard DCS paths; check them on the **Settings** tab (each path shows ✓ / ✗).

The old PC's `settings.json` was **not** exported: it pointed at test folders under the old account's Downloads.
Backups go to `Documents\DCS Monitor Backups` by default.

## Run / develop from source

1. Install Python 3.12 (python.org, tick "Add python.exe to PATH"). tkinter comes with it.
2. Install the one extra package (used for the logo/header images and screenshots):
   ```powershell
   python -m pip install pillow
   ```
3. Unblock the files once:
   ```powershell
   Get-ChildItem F:\@Claude\Game-PC\DCSMonitorTool -Recurse -File | Unblock-File
   ```
4. Start: double-click `Start DCS Monitor Tool.bat` (or `pythonw dcs_monitor_tool.py`).

## Rebuild the exe

```powershell
python -m pip install pyinstaller pillow
.\build_exe.bat
```

Writes `dist\DCS Monitor Tool.exe` and `dist\DCS Monitor Tool.zip`. The `build\` folder (PyInstaller temp files) was
not exported; it is recreated by the build. Version number: `version_info.txt`.

## Other folders

| Folder | What |
|---|---|
| `demo\` | Fake DCS/user folder tree + `make_screenshots.py` for the release screenshots (`subst` it to a free drive letter, see the script header) |
| `logo\` | Logo sources (`make_logos.py` → SVG, `render.ps1` → PNG via Edge) |
| `release\` | Forum announcement and DCS User Files description texts |
