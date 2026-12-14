# DCS Monitor Tool

A small Windows tool for DCS World multi-monitor setups. It lets you:

1. **Back up and restore DCS monitor configs**: every `*.lua` in your MonitorSetup folder, plus the resolution and monitor-setup values in `options.lua`, saved as one zip.
2. **Back up and restore the Windows monitor arrangement** (Settings > System > Display): positions, plus resolution, refresh rate and orientation if you want them. After applying a layout you get a Windows-style "Keep / Revert" countdown.
3. **Remember where your DCS files are.** The Settings tab starts with the standard locations filled in and checks each one live:
   * MonitorSetup: `C:\Program Files\Eagle Dynamics\DCS World\Config\MonitorSetup`
   * options.lua: `C:\Users\<you>\Saved Games\DCS\Config\options.lua`

   Each path shows ✓ / ✗, and the Browse buttons stay.
   Program Files is write-protected. When that's the case, the check says so and offers **Run as administrator**. The alternative is a folder in `Saved Games\DCS\Config\MonitorSetup`.
   The tool's own settings file is listed there too. You can move it (Browse…), open it in Notepad (**Edit**) and **Reload** it after editing. The default location is `%APPDATA%\DCSMonitorTool\settings.json`.
4. **Edit configs visually.** Every box is drawn to look like the DCS display it exports:
   * the main view as a cockpit view
   * MFCDs as A-10C MFCDs (TAD on the left, targeting pod on the right)
   * TEDAC, map, RWR, radar and HSI screens each with their own look

   Drag the boxes onto your monitors, and use checkboxes to choose which exports each module gets.

**Download:** get `DCS-Monitor-Tool.exe` from the [latest release](https://github.com/FellerBuncher/DCSMonitorTool/releases/latest).
How to install and use it: [user guide](<README - DCS Monitor Tool.txt>).

**Updates:** the `.exe` checks that release page when it starts and, after asking, replaces itself and restarts.
To publish an update: raise `VERSION` in `updater.py` and the numbers in `version_info.txt`, run `build_exe.bat`,
and create a release tagged `v<version>` with `dist\DCS-Monitor-Tool.exe` attached.

Tabs: **DCS backups · Config editor · Windows displays · Monitor Swap · Settings**.

**Distribution:** a single `DCS-Monitor-Tool.exe` (no Python needed), attached to each GitHub release.
To build it, run `build_exe.bat`, which needs `pip install pyinstaller`. It writes the `.exe` to `dist\`.

You can also run it from source with Python 3.9+, using `Start DCS Monitor Tool.bat` or `pythonw dcs_monitor_tool.py`.

The export names suggested for each module come from jonsky7's
[multi-monitor MFCD export guide](https://forum.dcs.world/topic/258724-how-to-multi-monitor-mfcd-display-export-set-up-guide-jan-2025-updated/).
Where the guide lists an alternative name, the editor shows it as "(or …)", for example `TEDAC (or CENTER_MFCD)`.

**Monitor left of or above your main display?** Tick **Displays table** in the editor. The saved config then gets a `displays = {...}` table, which moves DCS's (0,0) to the top-left of all your monitors. The editor moves every box along with it, so nothing changes position on screen.

## Replacing your main monitor (the hours-of-work scenario)

1. **Before swapping:** open the **Monitor Swap** tab and click **Back up everything now**.
2. Swap the monitor. Then go to **Windows displays**, select the saved layout and click **Restore selected…**.
   The old primary is automatically matched to the new primary. Leave "also restore resolution" off when the new screen has a different resolution.
3. In **Config editor**, open your `.lua` and click **Migrate to new monitor layout…**.
   Every box moves to the same spot on the monitor it was on. A box that filled a whole monitor, like the main view, fills the new one.
4. Fine-tune by dragging, then **Save** and **Activate in DCS**. Activate writes the file name and the new total resolution into `options.lua`. Close DCS before you do this.

## Positioning on the real monitors (Cougar MFD packs)

Tick **Show on real monitors** in the editor toolbar. Every visible export of the selected module then appears as a borderless box on your actual screens, at exactly the pixels DCS will use. That lets you fit each box precisely inside the Thrustmaster Cougar MFD bezels:

* Drag a box to move it. Drag the white corner to resize it; hold Shift to keep it square.
* Arrow keys move the selected box 1 px, or 10 px with Shift. Esc stops live mode.
* Boxes on the same spot move together; Ctrl-drag moves just one.
* Use the **Show** checkboxes to see one box at a time while fitting it.
* Everything updates the editor right away. Click **Save** when you're done.

Live mode only works with the monitor layout set to *Current Windows layout*.

The tool opens centred on the Windows main display and stays on top of other windows. You can turn always-on-top off on the Settings tab.

## Editor tips

* **Modules:** "Default" applies to every module that has no entry of its own. Add modules with *Add module…*, for example AH-64D or F-15E.
  These are written as `function reconfigure_for_unit(unit_type)` branches, the same structure as your BAR.lua.
* **Exports panel:** exports are grouped per module. "Set in this config" is shown first, then the selected module's own group, then all other modules (click a header to open or close it). Every export has:
  * **In config:** whether it is written to the .lua for this module.
  * **Show:** whether its box is drawn, so you can hide overlapping boxes while placing others. *Show: All / None / Only selected* do this in one click. Hidden boxes are still saved.
  * **⧉ Copy:** copy position and size from another export, for example give `TEDAC` the spot of `RIGHT_MFCD`, or take `LEFT_MFCD` from another module.
* Add any name the catalog doesn't know with *+ Custom…*.
* **Moving boxes:**
  * Boxes at exactly the same spot form a stack and move together. Ctrl-drag moves just one.
  * Shift while resizing keeps a box square.
  * Arrow keys nudge a box by 1 px, or 10 px with Shift.
* **Moving boxes in every module:** with *Moving a box also moves the same export in other modules* on, dragging LEFT_MFCD moves it in every module where it was at the same spot.
* **Arrange exports on a monitor…** lays out the selected exports in a grid on one monitor. Square boxes are the default.
* **Shift everything…** is a quick fix when the main monitor only got wider. For example, going from 2560 to 3440 px wide means X = 880.
* **DCS window position:** without a displays table, DCS draws its window from the **primary monitor's top-left**. Keep the primary as the left-most and top-most screen, or tick **Displays table**. The status bar warns you when needed.

## Safety

* Every overwrite is copied to the backup folder first: `.lua` saves, `options.lua` changes and restores.
* The editor re-reads its own output before writing, as a check.
* Folders inside the backup folder:
  * `dcs_backups`
  * `display_layouts`
  * `editor_autosave`

## Files

| File | Purpose |
|---|---|
| `dcs_monitor_tool.py` | The GUI |
| `updater.py` | Version number and self-update from the GitHub releases |
| `DCSMonitorTool.spec` | PyInstaller recipe; leaves out what the tool never uses to keep the `.exe` small |
| `luacfg.py` | Reads and writes MonitorSetup Lua files, including `reconfigure_for_unit` |
| `dcsscan.py` | Reads every `try_find_assigned_viewport("…")` and `make_flyable("…")` from `<DCS>\Mods\aircraft\*` (install + Saved Games); results cached in `%APPDATA%\DCSMonitorTool\scanned_exports.json` and merged into the catalog by `luacfg.apply_scan` |
| `windisplay.py` | Reads and applies the Windows display layout through the Win32 API |
| `icon.ico` | .exe and window icon (16–256 px), made from `logo\logo_icon_1024.png` |
| `logo\make_logos.py` | Generates the cartoon logos as SVG: `logo_tool` (with name), `logo_icon` (no text, for the icon), `logo_discord` (server icon) |
| `logo\render.ps1` | Renders the SVGs to PNG with Edge (`-Scale 2` for 1024 px) |

## License

[MIT](LICENSE). DCS World is a product of Eagle Dynamics; this tool is not made by or affiliated with Eagle Dynamics or Thrustmaster.
