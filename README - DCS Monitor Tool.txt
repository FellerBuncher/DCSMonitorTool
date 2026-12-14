===============================================================================
  DCS MONITOR TOOL - User Guide
===============================================================================

Set up DCS World on several monitors without editing Lua files by hand, and
never lose that setup again when you replace a monitor.

What it does:

  * Backs up and restores your DCS monitor configs (MonitorSetup .lua files and
    the resolution settings in options.lua).
  * Backs up and restores where your monitors sit in Windows
    (Settings > System > Display).
  * Lets you place MFDs, TEDAC, ABRIS, RWR and other exported screens by
    dragging boxes around, also directly on your real monitors (perfect for
    Thrustmaster Cougar MFD packs).
  * Lets you choose per aircraft which displays are exported and where.
  * Moves your whole config to a new monitor layout in one click after you
    swap a monitor.


-------------------------------------------------------------------------------
 CONTENTS
-------------------------------------------------------------------------------
  1. Installing and starting
  2. First start: where are your DCS files?
  3. The tabs at a glance
  4. Replacing a monitor (Monitor Swap)
  5. Making or editing a monitor config
  6. Placing displays on your real monitors (Cougar MFDs)
  7. Saving and activating in DCS
  8. Backups
  9. Troubleshooting
 10. Where the tool keeps its files / uninstalling
 11. Credits


-------------------------------------------------------------------------------
 1. INSTALLING AND STARTING
-------------------------------------------------------------------------------

  Requirements: Windows 10 or 11 and DCS World. Nothing else; Python is NOT
  needed.

  1. Unzip the download and put "DCS Monitor Tool.exe" in any folder, for
     example C:\Tools
  2. Double-click "DCS Monitor Tool.exe". That's all. Nothing is installed.

  It takes a few seconds to start, because the program unpacks itself to a
  temporary folder each time.

  VIRUS SCANNER WARNING (FALSE POSITIVE)
    The tool is a Python program packed into one .exe file. Virus scanners
    (Windows Defender, Norton, Avast, ...) sometimes flag this kind of file
    as suspicious, even though it is safe. This is a known "false positive".
    The program only reads and writes your DCS monitor files, its own
    settings and backups, and the Windows monitor arrangement. The one
    internet connection it makes is to GitHub, to look for a new version
    (see UPDATES below).

    If your virus scanner blocks, quarantines or deletes the .exe:
      1. Restore it from quarantine
         (Windows Defender: Windows Security > Virus & threat protection >
         Protection history > select the item > Actions > Restore).
      2. Add it to the exclusions (whitelist) so it is not removed again
         (Windows Defender: Windows Security > Virus & threat protection >
         Manage settings > Exclusions > Add or remove exclusions > Add an
         exclusion > File, and pick "DCS Monitor Tool.exe").
      Other virus scanners have a similar "exclusion", "exception" or
      "allow list" setting.

  UPDATES
    When it starts, the tool asks GitHub whether there is a newer version.
    If there is, it asks you first; on "Yes" it downloads the new .exe,
    checks it, replaces itself and restarts. Your settings and backups stay.
    Nothing about you or your PC is sent beyond a normal download request.
    Turn the check off on the Settings tab, or check by hand there with
    "Check for updates now". Updating needs a folder you can write to; in
    C:\Program Files run the tool as administrator or download by hand.

  WINDOWS SMARTSCREEN
    Windows may show "Windows protected your PC" because the program is not
    signed by a publisher. Click "More info", then "Run anyway". Windows
    only asks this the first time.

  The tool opens in the middle of your main monitor and stays on top of other
  windows. The "Always on top" checkbox in the top-right corner (visible on
  every tab) switches this off for the current session; every time you start
  the tool it is on again.


-------------------------------------------------------------------------------
 2. FIRST START: WHERE ARE YOUR DCS FILES?
-------------------------------------------------------------------------------

  On the first start the tool asks where your DCS files are. The standard
  locations are already filled in and checked:

    DCS MonitorSetup folder
      C:\Program Files\Eagle Dynamics\DCS World\Config\MonitorSetup

    DCS options.lua
      C:\Users\<your name>\Saved Games\DCS\Config\options.lua

    Backup folder
      C:\Users\<your name>\Documents\DCS Monitor Backups

    This tool's settings file
      C:\Users\<your name>\AppData\Roaming\DCSMonitorTool\settings.json

  Each line shows a check result underneath:

    green  ✓  found and OK
    orange ✓  found, but read-only (see below)
    red    ✗  not found. Use the dropdown, type the path, or click Browse…

  Click "Save". You can change all of this later on the Settings tab.

  ABOUT PROGRAM FILES (orange line)
  Windows protects C:\Program Files, so normal programs cannot save there.
  You have two options:

    a) Click "Run as administrator" (next to the folder). The tool restarts
       with the rights to save there. Windows will ask for permission.
    b) Use  C:\Users\<your name>\Saved Games\DCS\Config\MonitorSetup  instead.
       DCS reads configs from there too, they survive DCS updates and repairs,
       and no administrator rights are needed. Create the folder if it does
       not exist yet.

  The "Edit" and "Reload" buttons next to the settings file open the tool's
  own settings in Notepad and read them back in after you saved them. With
  "Browse…" you can store that settings file somewhere else, for example in
  a cloud folder.


-------------------------------------------------------------------------------
 3. THE TABS AT A GLANCE
-------------------------------------------------------------------------------

  DCS backups       Make or restore a backup of your monitor configs.
  Config editor     Make or change a monitor config by dragging boxes.
  Windows displays  Save or restore the Windows monitor arrangement.
  Monitor Swap      Step-by-step help for replacing a monitor.
  Settings          Where your DCS files are, the tool's own settings file.


-------------------------------------------------------------------------------
 4. REPLACING A MONITOR (MONITOR SWAP)
-------------------------------------------------------------------------------

  This is what the tool was made for. Open the "Monitor Swap" tab.

  STEP 1 - BEFORE you unplug anything
    Click "Back up everything now". This saves your DCS configs, the
    resolution in options.lua AND the current Windows monitor arrangement.
    Do not skip this step: step 3 needs the saved arrangement to know where
    everything used to be.

  STEP 2 - Swap the monitor, then restore the Windows arrangement
    Connect the new monitor and start the tool. On "Windows displays", select
    the layout you saved and click "Restore selected…".
    - The old main monitor is matched to the new main monitor automatically.
      Check the other matches and correct them if needed.
    - Leave "Also restore resolution…" OFF when the new monitor has a
      different resolution.
    - Click "Apply". Windows rearranges the screens. A window then asks
      "Keep these display settings?". If you don't click "Keep changes"
      within 15 seconds, everything goes back to how it was.

  STEP 3 - Move your DCS config to the new layout
    On "Config editor", click "Open…" and pick your config (.lua). Then click
    "Migrate to new monitor layout…", choose the layout you saved in step 1,
    check the old monitor -> new monitor matches, and click "Migrate".
    Every display moves to the same spot on the monitor it was on. Displays
    that filled a whole monitor (like the main view) fill the new one.
    Fine-tune by dragging if needed.

  STEP 4 - Save and activate
    Click "Save", then "Activate in DCS" (see chapter 7). Close DCS before
    you do this.


-------------------------------------------------------------------------------
 5. MAKING OR EDITING A MONITOR CONFIG
-------------------------------------------------------------------------------

  Open the "Config editor" tab. Double-click a config in the list at the top
  left, click "Open…" to load one from anywhere, or "New" to start from
  scratch.

  YOUR MONITOR CONFIGS (top left)
    Lists every monitor config DCS can use, from the DCS install folder AND
    from Saved Games\DCS\Config\MonitorSetup.
      ★ (yellow)  the config DCS uses right now (set in options.lua)
      (open)      the config that is open in the editor
    Click a config to see the name DCS shows for it and where the file is.
      Open        open it in the editor (or double-click it)
      Rename…     change the file name and/or the name shown in DCS. Renaming
                  the active config also updates options.lua, so DCS keeps
                  using it.
      Delete      deletes the file. A copy is kept in the backup folder
                  (deleted_configs), so you can always get it back.
      Set active  makes DCS use this config (writes it to options.lua). The
                  resolution is not changed; to set that too, open the
                  config and click "Activate in DCS".
    Close DCS before you rename, delete or activate a config.

  THE SCREEN
    Left   - Your monitor configs, config name, the list of Modules
             (aircraft), layout tools.
    Middle - A picture of your monitors with all displays as boxes. Each box
             looks like the real display: the main view as a cockpit view,
             MFDs as A-10C style MFDs, TEDAC as a camera image, ABRIS as a
             map, RWR as a scope, and so on.
             The dashed yellow outline is the total DCS window.
    Right  - The list of exports (exported displays) and the position and size
             of the selected box.

  MONITORS USED BY DCS
    In the toolbar, "Used by DCS: 1 2 3" shows your monitors. Untick a monitor
    that DCS should leave alone (for example the one with Discord or SimHub).
    The tool then works out the DCS resolution for you; it is shown in the
    status bar at the bottom.

    Monitor to the LEFT of or ABOVE your main monitor? Tick "Displays table".
    DCS normally starts drawing at the top-left corner of your main monitor.
    With a displays table it can also use monitors to the left or above. All
    boxes stay where they are on your screens.

  MODULES (AIRCRAFT)
    "Default (all other modules)" is used for every aircraft that has no entry
    of its own. Click "Add module…" to give an aircraft its own layout, for
    example the AH-64D with the TEDAC on the MFD screen, or the F/A-18C with
    three MFDs. Pick it from the list; aircraft that come in several versions
    (F-14, Mirage F1, Gazelle, Ka-50) can be added in one go.
    The most common export positions are filled in for you; adjust them as
    you like.

    An entry for an aircraft only contains what you tick for it; everything
    from "Default" is switched off for that aircraft. If an entry holds a
    display that aircraft doesn't have (for example Harrier MFDs in another
    aircraft's entry), the exports list shows "⚠ not an export of this
    aircraft" next to it, and the status bar at the bottom lists it too.

    Some aircraft have no screens that DCS itself can export (for example
    the UH-1H, Mi-24P, OH-58D and the UH-60L mod). They are listed as
    "no native exports". Tools such as Helios can add exports by patching
    the module's files; the names those patches add only work with the
    patch installed, so they are not in the built-in list.

    F-15E: this module is no longer supported. When you open a config that
    still has F-15E settings, the tool offers to remove them: the F-15E entry
    and the F-15E-only displays (OUTER_LEFT_MFCD, OUTER_RIGHT_MFCD, UFC).
    Shared displays like LEFT_MFCD stay, because other aircraft use them.
    You can also do it at any time with "Remove all F-15E settings…" under
    Modules. Optionally the F-15E is then hidden from the module lists.
    Nothing is written until you click Save.

  THE EXPORTS LIST (right side)
    Exports are grouped by module. Click a group title to open or close it.
    At the top you see "Set in this config"; for an aircraft, its own group is
    opened too. Every export has:

      [In config]  Tick to put this display in the config for the selected
                   module. Untick to remove it.
      [Show]       Tick to see the box. Untick to hide it while you place
                   other boxes, so they don't get in the way. Hidden boxes are
                   still saved!
      [⧉]          Copy the position and size from another display, for
                   example give TEDAC exactly the spot of RIGHT_MFCD, or take
                   LEFT_MFCD from another aircraft.

    Buttons below the list:
      Show: All / None / Only selected   - show or hide boxes in one click
      + Custom…                          - add a display name that is not
                                           in the list
      Copy all from module…              - copy every box from another module

    Some displays have two possible names, for example "TEDAC (or CENTER_MFCD)".
    The first one is the standard DCS name.

  FIND ALL EXPORTS IN MY DCS INSTALL
    The built-in list of displays per aircraft comes from a community guide
    and can miss things, for example after a module update. Click "Find all
    exports in my DCS install…" (under the exports list) and the tool reads
    the scripts of every aircraft you have installed, in the DCS install
    folder and in Saved Games (mods). Every display a module really offers
    for export is then added to the lists, also aircraft the built-in list
    doesn't know (marked "found in your DCS").
    - A window shows what was found, with new names marked "+".
    - The result is remembered; scan again after a DCS or module update.
    - If the tool can't find your DCS folder, it asks for it (the main
      DCS World folder, the one that contains Mods\aircraft).
    - Some modules ship their scripts in a form that can't be read; they
      are listed as "could not be read".
    Nothing in your DCS folder is changed; the tool only reads.

  MOVING AND SIZING BOXES
    - Drag a box to move it.
    - Drag the white square in the bottom-right corner to resize it.
      Hold Shift to keep it square (MFDs are square).
    - Arrow keys move the selected box 1 pixel; Shift + arrow = 10 pixels.
    - Or type exact numbers in X, Y, W and H under "Selected box".
    - Boxes move freely, pixel by pixel; there is no snapping to edges.
    - Boxes at exactly the same spot form a stack and move together (for
      example LEFT_MFCD of every aircraft). Hold Ctrl while dragging to move
      only one of them.
    - With "Moving a box also moves the same export in other modules" ticked,
      moving LEFT_MFCD also moves LEFT_MFCD in the other modules where it was
      at the same spot.
    - Del removes the selected box from this module.

  HANDY BUTTONS
    Fill monitor / Make square / Center on monitor / Same in all modules
                              - quick actions for the selected box
    Arrange exports on a monitor… - places several displays neatly in a grid
                                   on one monitor
    Shift everything…         - moves all boxes at once. Handy when only the
                                width of the main monitor changed: going from
                                2560 to 3440 pixels wide = shift X by 880.
    Main view = primary monitor - makes the DCS main view fill your main
                                monitor


-------------------------------------------------------------------------------
 6. PLACING DISPLAYS ON YOUR REAL MONITORS (COUGAR MFDs)
-------------------------------------------------------------------------------

  To fit the exported displays exactly inside the frames of Thrustmaster
  Cougar MFD packs (or any small screen), place them on the real monitor:

  1. In the Config editor, select the module (or Default).
  2. Tick "Show on real monitors" in the toolbar.
     Every visible display now appears as a box on your actual screens, at
     exactly the pixels DCS will use.
  3. Drag the boxes on the real screen until they fit the MFD frames:
       - drag the box to move it
       - drag the white corner to resize (Shift = keep square)
       - arrow keys = 1 pixel, Shift + arrow = 10 pixels
       - Ctrl-drag moves one box out of a stack
  4. Tip: use the "Show" checkboxes or "Show: Only selected" to work on one
     MFD at a time.
  5. Press Esc (or untick "Show on real monitors") when you're done, and
     click "Save".

  This only works with "Monitor layout: Current Windows layout" selected in
  the toolbar.


-------------------------------------------------------------------------------
 7. SAVING AND ACTIVATING IN DCS
-------------------------------------------------------------------------------

  Save       Writes the config (.lua). The previous version is kept in the
             backup folder first.
  Save as…   Saves under a new name. Save it in your MonitorSetup folder,
             otherwise DCS won't find it.
  Preview Lua  Shows the file that will be written.

  Activate in DCS  (close DCS first!)
    Writes the new config name and the correct total resolution into
    options.lua, so DCS uses it the next time it starts. A backup of
    options.lua is made first.

  Or set it by hand in DCS: Options > System:
    - Monitors:   choose your config. DCS lists it by the Name you gave it in
                  the editor, not by the file name.
    - Resolution: the value shown in the tool's status bar. If it's not in the
                  list, type it in. This only works in the in-game options,
                  not in the launcher.
    - Full Screen: OFF. Otherwise DCS starts squeezed onto one monitor.


-------------------------------------------------------------------------------
 8. BACKUPS
-------------------------------------------------------------------------------

  DCS BACKUPS tab
    Create backup…      Makes one zip. You see a list of everything that can
                        go in, all ticked:
                          - options.lua (your DCS settings file)
                          - every monitor config, from the DCS install folder
                            and from Saved Games (★ = the active one)
                          - the Windows monitor arrangement
                        Untick what you don't want, give it a name, done.
    Restore selected…   Choose which monitor configs to restore. Each one
                        goes back to the folder it came from. Then choose
                        what to do with options.lua:
                          - Don't touch
                          - Only resolution + monitor setup (recommended)
                          - The whole file (also undoes all other DCS option
                            changes you made since)
                        You can also restore the Windows arrangement from the
                        same backup.
                        Before restoring, the tool backs up the current state
                        automatically ("auto before restore").

  WINDOWS DISPLAYS tab
    Save current layout…  Saves where your monitors are now.
    Restore selected…     Puts them back (with the 15-second safety
                          "Keep / Revert" question).
    Windows Display settings  Opens the normal Windows display settings.

  Every time the tool overwrites something (a config, options.lua), the old
  version is copied to the backup folder first. Backup folder contents:
    dcs_backups       full backups (zip)
    display_layouts   saved Windows monitor arrangements
    editor_autosave   previous versions of configs and options.lua
    deleted_configs   monitor configs you deleted in the tool


-------------------------------------------------------------------------------
 9. TROUBLESHOOTING
-------------------------------------------------------------------------------

  DCS says it must restart, and after the restart it's back to 1 monitor
    Two monitor configs have the same name inside (the name DCS shows), for
    example after saving a copy of a config under a new file name. DCS keeps
    only one config per name, can't find yours in its list, and falls back to
    its default. The tool marks these configs with "⚠ same name" in the list
    (top left of the Config editor). Select one, click "Rename…" and give it
    its own "Name shown in DCS", then "Set active" again. The tool also warns
    about this when you save or activate a config.

  My config doesn't show up in DCS
    - Is the .lua file in a MonitorSetup folder (Program Files or Saved Games,
      see chapter 2)?
    - In DCS, look for the Name you gave it in the editor, not the file name.

  DCS is squeezed onto one monitor
    Turn off Full Screen in DCS (Options > System). If you want to keep full
    screen: click once on another monitor, or press Left Alt + Enter.

  Displays end up in the wrong place / a monitor stays black
    - Check the resolution in DCS matches the one in the tool's status bar.
    - A monitor to the left of or above your main monitor? Tick
      "Displays table" in the editor, or make the left/top monitor your main
      monitor in Windows.

  An MFD is exported but stays empty
    The display name may be wrong for that aircraft. Check the names under
    that aircraft's group in the exports list. Modded aircraft files sometimes
    use other names; add those with "+ Custom…".

  "Windows does not allow writing to …"
    You are saving into C:\Program Files. Use Settings > "Run as
    administrator", or save to Saved Games\DCS\Config\MonitorSetup.

  Restoring the Windows layout looks wrong
    Don't click anything: after 15 seconds it switches back by itself. Then
    check the monitor matches in the restore window, or leave "Also restore
    resolution" off.

  The tool window covers something
    Untick "Always on top" in the top-right corner of the window.

  The program disappeared, won't start, or "contains a virus"
    That's the virus scanner false positive described in chapter 1. Restore
    "DCS Monitor Tool.exe" from quarantine and add it to the exclusions
    (whitelist) of your virus scanner.


-------------------------------------------------------------------------------
 10. WHERE THE TOOL KEEPS ITS FILES / UNINSTALLING
-------------------------------------------------------------------------------

  Program            wherever you put "DCS Monitor Tool.exe"
  Tool settings      C:\Users\<you>\AppData\Roaming\DCSMonitorTool\
                     (or wherever you moved settings.json to)
  Backups            Documents\DCS Monitor Backups (or the folder you chose)

  The tool does not install anything. To remove it:
    1. Delete "DCS Monitor Tool.exe".
    2. Delete C:\Users\<you>\AppData\Roaming\DCSMonitorTool
       (type %APPDATA% in the Explorer address bar to get there).
    3. Keep or delete the backup folder; your choice.

  Your DCS configs stay where they are.


-------------------------------------------------------------------------------
 11. CREDITS
-------------------------------------------------------------------------------

  The list of exportable displays per aircraft is based on jonsky7's
  "Multi monitor MFCD display export set-up guide" on the ED forums:
  https://forum.dcs.world/topic/258724-how-to-multi-monitor-mfcd-display-export-set-up-guide-jan-2025-updated/

  DCS World is a product of Eagle Dynamics. This tool is not made by or
  affiliated with Eagle Dynamics or Thrustmaster.
===============================================================================
