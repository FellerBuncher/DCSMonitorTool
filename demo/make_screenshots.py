"""
Builds a demo environment and captures screenshots of DCS Monitor Tool for the DCS User Files page.

Everything shown is demo data: a "Pilot" user, a main 1440p screen plus two 1024x768 screens
for Thrustmaster Cougar MFDs, and a few demo monitor configs. Nothing from the real PC is used.

Usage (from the project folder):
    subst D: F:\\@Claude\\Game-PC\\DCSMonitorTool\\demo\\drive     (any free drive letter, see DRIVE)
    python demo\\make_screenshots.py
    subst D: /D
"""
import ctypes
import json
import os
import shutil
import sys
from ctypes import wintypes

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
OUT = os.path.join(HERE, "screenshots")
DRIVE = "D:\\"

INSTALL = DRIVE + r"Program Files\Eagle Dynamics\DCS World"
SAVED = DRIVE + r"Users\Pilot\Saved Games"
APPDATA = DRIVE + r"Users\Pilot\AppData\Roaming\DCSMonitorTool"
BACKUPS = DRIVE + r"Users\Pilot\Documents\DCS Monitor Backups"

DISPLAYS = [
    {"device": "\\\\.\\DISPLAY1", "adapter": "NVIDIA GeForce RTX 4080", "monitor": "LG 27GP850",
     "monitor_id": "\\\\?\\DISPLAY#GSM5BEE#1", "x": 0, "y": 0, "width": 2560, "height": 1440,
     "frequency": 165, "bpp": 32, "orientation": 0, "primary": True},
    {"device": "\\\\.\\DISPLAY2", "adapter": "NVIDIA GeForce RTX 4080", "monitor": "Cougar MFD screen L",
     "monitor_id": "\\\\?\\DISPLAY#LIL0808#2", "x": 2560, "y": 672, "width": 1024, "height": 768,
     "frequency": 60, "bpp": 32, "orientation": 0, "primary": False},
    {"device": "\\\\.\\DISPLAY3", "adapter": "NVIDIA GeForce RTX 4080", "monitor": "Cougar MFD screen R",
     "monitor_id": "\\\\?\\DISPLAY#LIL0808#3", "x": 3584, "y": 672, "width": 1024, "height": 768,
     "frequency": 60, "bpp": 32, "orientation": 0, "primary": False},
]


def mfd(screen, size=700):
    """A square MFD box centred on one of the Cougar screens."""
    m = DISPLAYS[screen]
    return {"x": m["x"] + (m["width"] - size) // 2, "y": m["y"] + (m["height"] - size) // 2,
            "width": size, "height": size}


def build_env():
    import luacfg
    root = DRIVE
    for sub in ("Program Files", "Users"):
        shutil.rmtree(os.path.join(root, sub), ignore_errors=True)
    ms_install = os.path.join(INSTALL, "Config", "MonitorSetup")
    ms_saved = os.path.join(SAVED, "DCS", "Config", "MonitorSetup")
    for d in (ms_install, ms_saved, APPDATA, BACKUPS):
        os.makedirs(d, exist_ok=True)

    center = {"x": 0, "y": 0, "width": 2560, "height": 1440}
    main = luacfg.new_config("Cockpit + 2 Cougar MFDs", center)
    main["description"] = "Main view on the 1440p screen, MFDs on the two Cougar screens"
    main["profiles"] = [
        {"units": [], "exports": {"LEFT_MFCD": mfd(1), "RIGHT_MFCD": mfd(2)}},
        {"units": ["AH-64D_BLK_II"], "exports": {
            "LEFT_MFCD": mfd(1), "RIGHT_MFCD": mfd(2),
            "TEDAC": {"x": 40, "y": 860, "width": 540, "height": 540}}},
        {"units": ["FA-18C_hornet"], "exports": {
            "LEFT_MFCD": mfd(1), "RIGHT_MFCD": mfd(2),
            "CENTER_MFCD": {"x": 1010, "y": 1040, "width": 540, "height": 400}}},
        {"units": ["F-14A-135-GR-Early", "F-14A-135-GR", "F-14B", "F-14BU"], "exports": {
            "F14_TID": mfd(1), "F14_DDD": mfd(2)}},
        {"units": ["Ka-50", "Ka-50_3"], "exports": {"Shkval": mfd(1), "ABRIS": mfd(2, 640)}},
        {"units": ["F-4E-45MC"], "exports": {
            "F4E_Dscg_Pilot": mfd(1), "F4E_Rwr": mfd(2, 560),
            "F4E_Dscg_Tv": {"x": 3583, "y": 1439, "width": 1, "height": 1}}},
    ]
    main["_resolution"] = "4608 x 1440"
    open(os.path.join(ms_saved, "Cockpit + 2 Cougar MFDs.lua"), "w", encoding="utf-8").write(luacfg.generate(main))

    single = luacfg.new_config("Single screen", center)
    open(os.path.join(ms_saved, "Single screen.lua"), "w", encoding="utf-8").write(luacfg.generate(single))
    apache = luacfg.new_config("Apache night ops", center)
    apache["profiles"] = [{"units": [], "exports": {"LEFT_MFCD": mfd(1), "RIGHT_MFCD": mfd(2),
                                                    "TEDAC": {"x": 3200, "y": 0, "width": 600, "height": 600}}}]
    open(os.path.join(ms_saved, "Apache night ops.lua"), "w", encoding="utf-8").write(luacfg.generate(apache))
    for stock, nm in (("1camera", "1 Screen"), ("Camera+LMFCD", "Camera + LMFCD"),
                      ("Camera+LMFCD+RMFCD", "Camera + LMFCD + RMFCD")):
        open(os.path.join(ms_install, stock + ".lua"), "w").write(
            f"_ = function(p) return p; end;\nname = _('{nm}');\nViewports = {{ Center = {{ x = 0; y = 0; "
            f"width = screen.width; height = screen.height; aspect = screen.aspect; }} }}\n")

    opt = os.path.join(SAVED, "DCS", "Config", "options.lua")
    open(opt, "w").write('options = {\n\t["graphics"] = {\n\t\t["fullScreen"] = false,\n\t\t["height"] = 1440,\n'
                         '\t\t["multiMonitorSetup"] = "Cockpit + 2 Cougar MFDs",\n\t\t["width"] = 4608,\n\t},\n}\n')
    json.dump({"monitorsetup_dir": ms_saved, "options_lua": opt, "backup_dir": BACKUPS},
              open(os.path.join(APPDATA, "settings.json"), "w"), indent=2)
    return ms_saved


# --------------------------------------------------------------------------- window capture
user32, gdi32, dwm = ctypes.windll.user32, ctypes.windll.gdi32, ctypes.windll.dwmapi


def frame(img, title):
    """Put a clean Windows 11 style title bar, border and soft shadow around a client-area capture."""
    from PIL import Image, ImageDraw, ImageFilter, ImageFont
    tb = 44
    w, h = img.size
    win = Image.new("RGB", (w, h + tb), "#f3f3f3")
    win.paste(img, (0, tb))
    d = ImageDraw.Draw(win)
    try:
        f = ImageFont.truetype("segoeui.ttf", 17)
        fs = ImageFont.truetype("segoeui.ttf", 20)
    except OSError:
        f = fs = ImageFont.load_default()
    ico = Image.open(os.path.join(os.path.dirname(HERE), "icon.ico")).convert("RGBA").resize((24, 24), Image.LANCZOS)
    win.paste(ico, (14, (tb - 24) // 2), ico)
    d.text((48, tb // 2), title, font=f, fill="#1b1b1b", anchor="lm")
    cy, s = tb // 2, 6                                   # window buttons: close, maximise, minimise
    cx = w - 34
    d.line((cx - s, cy - s, cx + s, cy + s), fill="#1b1b1b", width=2)
    d.line((cx - s, cy + s, cx + s, cy - s), fill="#1b1b1b", width=2)
    cx -= 58
    d.rectangle((cx - s, cy - s, cx + s, cy + s), outline="#1b1b1b", width=2)
    cx -= 58
    d.line((cx - s, cy, cx + s, cy), fill="#1b1b1b", width=2)
    d.rectangle((0, 0, w - 1, h + tb - 1), outline="#9a9a9a")
    # soft shadow on a light background
    pad = 28
    canvas = Image.new("RGB", (w + 2 * pad, h + tb + 2 * pad), "#e9edf2")
    shadow = Image.new("L", canvas.size, 0)
    ImageDraw.Draw(shadow).rectangle((pad, pad + 6, pad + w, pad + h + tb + 6), fill=110)
    shadow = shadow.filter(ImageFilter.GaussianBlur(12))
    canvas.paste(Image.new("RGB", canvas.size, "#5a6470"), (0, 0), shadow)
    canvas.paste(win, (pad, pad))
    return canvas


def capture(widget, path, pad=0):
    """Capture a Tk window with PrintWindow (works even when other windows cover it)."""
    from PIL import Image
    widget.update()
    hwnd = int(widget.winfo_toplevel().wm_frame(), 16)
    cr = wintypes.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(cr))
    w, h = cr.right, cr.bottom
    hdc = user32.GetDC(hwnd)
    mdc = gdi32.CreateCompatibleDC(hdc)
    bmp = gdi32.CreateCompatibleBitmap(hdc, w, h)
    gdi32.SelectObject(mdc, bmp)
    user32.PrintWindow(hwnd, mdc, 3)             # PW_CLIENTONLY | PW_RENDERFULLCONTENT

    class BMI(ctypes.Structure):
        _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                    ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                    ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
                    ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD),
                    ("biClrImportant", wintypes.DWORD)]
    bmi = BMI(ctypes.sizeof(BMI), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
    buf = ctypes.create_string_buffer(w * h * 4)
    gdi32.GetDIBits(mdc, bmp, 0, h, buf, ctypes.byref(bmi), 0)
    gdi32.DeleteObject(bmp)
    gdi32.DeleteDC(mdc)
    user32.ReleaseDC(hwnd, hdc)
    img = Image.frombuffer("RGB", (w, h), buf, "raw", "BGRX", 0, 1)
    if os.environ.get("GRAB") == "screen":       # read the pixels from the screen instead (window must be visible)
        from PIL import ImageGrab
        pt = wintypes.POINT(0, 0)
        user32.ClientToScreen(hwnd, ctypes.byref(pt))
        widget.winfo_toplevel().lift()
        widget.update()
        img = ImageGrab.grab((pt.x, pt.y, pt.x + w, pt.y + h), all_screens=True)
    img = frame(img, widget.winfo_toplevel().title())
    os.makedirs(OUT, exist_ok=True)
    img.save(os.path.join(OUT, path))
    print("saved", path, img.size)
    return img


def main():
    if not os.path.isdir(DRIVE):
        sys.exit(f"Map the demo drive first:  subst {DRIVE[:2]} {os.path.join(HERE, 'drive')}")
    ms_saved = build_env()

    import dcs_monitor_tool as t
    import windisplay
    t.APP_DIR = APPDATA
    t.saved_games_dir = lambda: SAVED
    t.DEFAULT_DCS_INSTALL = INSTALL
    t.install_dirs = lambda: [INSTALL]
    windisplay.get_displays = lambda: [dict(d) for d in DISPLAYS]
    windisplay.snapshot = lambda note="": {"type": "windows_display_layout", "created": "2026-11-12T20:15:00",
                                           "note": note, "displays": [dict(d) for d in DISPLAYS]}

    app = t.App()
    r = app.root
    r.geometry("1860x1110+10+10")
    r.update()

    # demo backups and saved Windows layouts
    bt, dt = app.backups_tab, app.displays_tab
    import datetime as _dt
    real_dt = t.datetime.datetime

    class FakeClock(real_dt):          # spread the demo backups over a few weeks
        when = real_dt(2026, 10, 24, 19, 42, 10)

        @classmethod
        def now(cls, tz=None):
            return cls.when
    t.datetime = type("dtmod", (), {"datetime": FakeClock})
    for label, when in (("Weekly backup", real_dt(2026, 10, 24, 19, 42, 10)),
                        ("Apache TEDAC tuning", real_dt(2026, 11, 3, 21, 5, 33)),
                        ("Before monitor swap", real_dt(2026, 11, 12, 20, 14, 2))):
        FakeClock.when = when
        bt.create_backup(label)
    t.datetime = _dt
    for note in ("Before monitor swap", "3 screens - Cougars right"):
        dt.save_layout(note)
    bt.refresh()
    dt.refresh()

    ed = app.editor_tab
    ed.open_file(os.path.join(ms_saved, "Cockpit + 2 Cougar MFDs.lua"))
    ed.refresh_config_files()
    for i, c in enumerate(ed.config_files):
        if c["active"]:
            ed.files_lb.selection_clear(0, "end")
            ed.files_lb.selection_set(i)
            ed._file_selected()

    # 1. editor - Apache entry with TEDAC selected
    app.nb.select(ed)
    ed.prof_lb.selection_clear(0, "end")
    ed.prof_lb.selection_set(1)
    ed._profile_selected()
    ed.select("TEDAC")
    r.update()
    capture(r, "01_config_editor_apache.png")

    # 2. editor - F-14 entry, TID selected
    ed.prof_lb.selection_clear(0, "end")
    ed.prof_lb.selection_set(3)
    ed._profile_selected()
    ed.select("F14_TID")
    capture(r, "02_config_editor_f14.png")

    # 3. editor - Default entry
    ed.prof_lb.selection_clear(0, "end")
    ed.prof_lb.selection_set(0)
    ed._profile_selected()
    ed.select("LEFT_MFCD")
    capture(r, "03_config_editor_default.png")

    # 4. backups tab + 5. create-backup dialog
    app.nb.select(bt)
    kids = bt.tree.get_children()
    if kids:
        bt.tree.selection_set(kids[0])
        bt.show_details()
    capture(r, "04_dcs_backups.png")

    def shoot_dialog(cls, name):
        def walk(w):
            for c in w.winfo_children():
                yield c
                yield from walk(c)
        dlg = [w for w in walk(r) if isinstance(w, cls)]
        if dlg:
            dlg[0].geometry("+300+120")
            capture(dlg[0], name)
            dlg[0].destroy()
    r.after(900, lambda: shoot_dialog(t.CreateBackupDialog, "05_create_backup.png"))
    bt.ask_create()

    # 6. windows displays tab
    app.nb.select(dt)
    kids = dt.tree.get_children()
    if kids:
        dt.tree.selection_set(kids[0])
        dt.preview_selected()
    capture(r, "06_windows_displays.png")

    # 7. monitor swap tab, 8. settings
    app.nb.select(app.swap_tab)
    capture(r, "07_monitor_swap.png")
    app.nb.select(app.settings_tab)
    app.settings_tab.recheck()
    capture(r, "08_settings.png")

    ed.dirty = False
    r.destroy()


if __name__ == "__main__":
    main()
