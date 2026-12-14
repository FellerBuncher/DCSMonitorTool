"""
DCS Monitor Tool
================
* Back up / restore DCS MonitorSetup .lua files (+ options.lua resolution settings)
* Back up / restore the Windows monitor arrangement (Settings > System > Display)
* Visual editor for MonitorSetup files: drag MFD / TEDAC / other export boxes onto
  your monitors, choose per module which exports are configured, migrate a config
  to a new monitor layout.

Run:  pythonw dcs_monitor_tool.py
"""

import ctypes
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog

try:  # crisp rendering + real pixel coordinates on high-DPI screens
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import luacfg      # noqa: E402
import windisplay  # noqa: E402
import dcsscan     # noqa: E402
import updater     # noqa: E402
import threading   # noqa: E402

APP_NAME = "DCS Monitor Tool"
APP_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "DCSMonitorTool")
DEFAULT_DCS_INSTALL = r"C:\Program Files\Eagle Dynamics\DCS World"


def default_settings_file():
    return os.path.join(APP_DIR, "settings.json")


def pointer_file():
    """Small file in %APPDATA% that remembers a user-chosen location of settings.json."""
    return os.path.join(APP_DIR, "settings_location.txt")

PALETTE = ["#e6774a", "#4fb3a9", "#d6b04c", "#a57be0", "#5aa9e6", "#e05c8a", "#7cc76b",
           "#c98a4b", "#4bc0d9", "#d97ad9", "#9fb04c", "#e0a07b", "#6f8be8", "#d9534f"]
CENTER_KEY, UI_KEY = "__CENTER__", "__UI__"


def now_stamp():
    return datetime.datetime.now().strftime("%Y-%m-%d_%H%M%S")


def open_in_explorer(path):
    if os.path.exists(path):
        os.startfile(path)


def safe_name(s):
    return re.sub(r"[^A-Za-z0-9_.\- ]+", "_", s).strip() or "backup"


# ==========================================================================
# Settings + DCS folder detection
# ==========================================================================
def saved_games_dir():
    try:
        from ctypes import wintypes

        class GUID(ctypes.Structure):
            _fields_ = [("d1", wintypes.DWORD), ("d2", wintypes.WORD), ("d3", wintypes.WORD), ("d4", ctypes.c_ubyte * 8)]
        g = GUID(0x4C5C32FF, 0xBB9D, 0x43B0, (ctypes.c_ubyte * 8)(0xB5, 0xB4, 0x2D, 0x72, 0xE5, 0x4E, 0xAA, 0xA4))
        p = ctypes.c_wchar_p()
        if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(g), 0, None, ctypes.byref(p)) == 0:
            return p.value
    except Exception:
        pass
    return os.path.join(os.path.expanduser("~"), "Saved Games")


def install_dirs():
    out = []
    try:
        import winreg
        for key in (r"Software\Eagle Dynamics\DCS World", r"Software\Eagle Dynamics\DCS World OpenBeta"):
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
                    out.append(winreg.QueryValueEx(k, "Path")[0])
            except OSError:
                pass
    except Exception:
        pass
    for p in (r"C:\Program Files\Eagle Dynamics\DCS World", r"C:\Program Files\Eagle Dynamics\DCS World OpenBeta",
              r"C:\Program Files (x86)\Steam\steamapps\common\DCSWorld"):
        if os.path.isdir(p) and p not in out:
            out.append(p)
    return out


def default_monitorsetup_dir():
    return os.path.join(DEFAULT_DCS_INSTALL, "Config", "MonitorSetup")


def default_options_lua():
    return os.path.join(saved_games_dir(), "DCS", "Config", "options.lua")


def default_backup_dir():
    return os.path.join(os.path.expanduser("~"), "Documents", "DCS Monitor Backups")


def detect_candidates():
    """Return (monitor_setup_dirs, options_lua_files) for the dropdowns; defaults first."""
    sg = saved_games_dir()
    ms, opts = [default_monitorsetup_dir()], [default_options_lua()]
    for d in install_dirs():
        p = os.path.join(d, "Config", "MonitorSetup")
        if os.path.isdir(p) and p not in ms:
            ms.append(p)
    for v in ("DCS", "DCS.openbeta", "DCS.release_server"):
        base = os.path.join(sg, v, "Config")
        if os.path.isdir(base):
            p = os.path.join(base, "MonitorSetup")
            if p not in ms:
                ms.append(p)
            o = os.path.join(base, "options.lua")
            if os.path.isfile(o) and o not in opts:
                opts.append(o)
    return ms, opts


def pick_default(default, candidates, isok):
    """The default path if it exists, otherwise the first candidate that does, otherwise the default."""
    if isok(default):
        return default
    return next((c for c in candidates if isok(c)), default)


def is_writable_dir(path):
    # one attempt only (tempfile retries thousands of times on 'access denied' in Program Files)
    probe = os.path.join(path, f".dcsmt_write_test_{os.getpid()}")
    try:
        fd = os.open(probe, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except OSError:
        return False
    os.close(fd)
    try:
        os.remove(probe)
    except OSError:
        pass
    return True


def check_path(kind, path):
    """Return (level, message); level is 'ok', 'warn' or 'bad'."""
    path = (path or "").strip()
    if not path:
        return "bad", "✗ not set"
    if kind == "monitorsetup":
        if not os.path.isdir(path):
            return "bad", "✗ folder not found"
        n = len([f for f in os.listdir(path) if f.lower().endswith(".lua")])
        if not is_writable_dir(path):
            return "warn", (f"✓ found, {n} .lua file(s) - but read-only: saving or restoring here "
                            "needs 'Run as administrator'")
        return "ok", f"✓ found, {n} .lua file(s), writable"
    if kind == "options":
        if not os.path.isfile(path):
            return "bad", "✗ file not found"
        try:
            g = read_graphics(path)
        except Exception as e:
            return "bad", f"✗ cannot read: {e}"
        if not g:
            return "warn", "✓ found, but no [\"graphics\"] section"
        return "ok", (f"✓ found - resolution {g.get('width', '?')}×{g.get('height', '?')}, "
                      f"monitor setup '{g.get('multiMonitorSetup', '?')}'")
    if kind == "backup":
        if os.path.isdir(path):
            return "ok", "✓ exists"
        return "ok", "will be created"
    if kind == "settings":
        if os.path.isfile(path):
            return "ok", "✓ exists"
        return "ok", "will be created when you save"
    return "ok", ""


def folder_label(path):
    """Short, friendly name for a MonitorSetup folder."""
    p = os.path.normcase(os.path.normpath(path))
    sg = os.path.normcase(os.path.normpath(saved_games_dir()))
    if p.startswith(sg):
        rest = os.path.relpath(path, saved_games_dir()).split(os.sep)[0]
        return f"Saved Games ({rest})"
    return "DCS install folder"


def monitor_setup_dirs(settings):
    """Every MonitorSetup folder DCS reads: the configured one, Saved Games and the install folder(s)."""
    cands = [settings["monitorsetup_dir"]] if settings["monitorsetup_dir"] else []
    sg = saved_games_dir()
    for v in ("DCS", "DCS.openbeta", "DCS.release_server"):
        cands.append(os.path.join(sg, v, "Config", "MonitorSetup"))
    cands.append(default_monitorsetup_dir())
    cands += [os.path.join(d, "Config", "MonitorSetup") for d in install_dirs()]
    out, seen = [], set()
    for c in cands:
        k = os.path.normcase(os.path.normpath(c))
        if k not in seen and os.path.isdir(c):
            seen.add(k)
            out.append(os.path.normpath(c))
    return out


_NAME_RE = re.compile(r"""^\s*name\s*=\s*_?\(?\s*(['"])(.*?)\1""", re.M)


def config_display_name(path):
    """The name DCS shows for a MonitorSetup file (the  name = _('...')  line), or None."""
    try:
        with open(path, "r", encoding="utf-8-sig", errors="replace") as f:
            m = _NAME_RE.search(f.read(20000))
        return m.group(2) if m else None
    except OSError:
        return None


def active_monitor_setup(settings):
    """Value of multiMonitorSetup in options.lua, or None."""
    opt = settings["options_lua"]
    if opt and os.path.isfile(opt):
        try:
            return read_graphics(opt).get("multiMonitorSetup")
        except Exception:
            return None
    return None


def list_monitor_configs(settings):
    """All MonitorSetup .lua files with their DCS name and whether options.lua has them active."""
    active = active_monitor_setup(settings)
    out = []
    for d in monitor_setup_dirs(settings):
        for fn in sorted(os.listdir(d), key=str.lower):
            if not fn.lower().endswith(".lua"):
                continue
            p = os.path.join(d, fn)
            name = config_display_name(p)
            stem = os.path.splitext(fn)[0]
            out.append({"path": p, "file": fn, "stem": stem, "name": name, "folder": d,
                        "folder_label": folder_label(d),
                        "active": active is not None and active in (stem, name)})
    return out


def scan_cache_file():
    return os.path.join(APP_DIR, "scanned_exports.json")


def load_scan_cache():
    try:
        with open(scan_cache_file(), "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def save_scan_cache(roots, modules):
    os.makedirs(APP_DIR, exist_ok=True)
    with open(scan_cache_file(), "w", encoding="utf-8") as f:
        json.dump({"scanned": datetime.datetime.now().isoformat(timespec="seconds"), "roots": roots,
                   "modules": modules}, f, indent=1)


def install_roots(settings):
    """DCS folders that have Mods\\aircraft: the install folder(s) and Saved Games (user mods)."""
    cands = []
    if settings["dcs_install_dir"]:
        cands.append(settings["dcs_install_dir"])
    for d in monitor_setup_dirs(settings):           # ...\<root>\Config\MonitorSetup
        cands.append(os.path.dirname(os.path.dirname(d)))
    cands += install_dirs() + [DEFAULT_DCS_INSTALL]
    sg = saved_games_dir()
    cands += [os.path.join(sg, v) for v in ("DCS", "DCS.openbeta")]
    out, seen = [], set()
    for c in cands:
        k = os.path.normcase(os.path.normpath(c))
        if k not in seen and os.path.isdir(os.path.join(c, "Mods", "aircraft")):
            seen.add(k)
            out.append(os.path.normpath(c))
    return out


def visible_groups(settings):
    """Module catalog without the retired modules the user chose to hide."""
    hidden = set()
    for key in settings["hidden_modules"] or []:
        hidden |= set(luacfg.RETIRED.get(key, {}).get("units", []))
    return [g for g in luacfg.MODULE_GROUPS if not set(g[1]) <= hidden]


def name_conflicts(path, name, configs):
    """Other monitor configs that use the same DCS name. DCS lists configs by that name and keeps only
    one of each, so a duplicate makes DCS reset to its default single-screen setup after a restart."""
    if not name:
        return []
    key = name.strip().lower()
    me = os.path.normcase(os.path.normpath(path)) if path else None
    return [c for c in configs
            if (c["name"] or "").strip().lower() == key and os.path.normcase(os.path.normpath(c["path"])) != me]


def unique_name(base, path, configs):
    name, i = base, 2
    while name_conflicts(path, name, configs):
        name = f"{base} {i}"
        i += 1
    return name


def rename_config_name(path, new_name):
    """Change the  name = _('...')  line (the name DCS shows) inside a MonitorSetup file."""
    with open(path, "r", encoding="utf-8-sig", errors="replace") as f:
        text = f.read()
    esc = new_name.replace("\\", "\\\\").replace("'", "\\'")
    new, n = re.subn(r"""^(\s*name\s*=\s*)_?\(?\s*(['"]).*?\2\s*\)?""", lambda m: f"{m.group(1)}_('{esc}')",
                     text, count=1, flags=re.M)
    if not n:
        new = f"name = _('{esc}');\n" + text
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(new)


def relaunch_as_admin():
    """Start a new elevated copy of this program. Returns True if it was started."""
    if getattr(sys, "frozen", False):
        exe, params = sys.executable, ""
    else:
        exe = sys.executable
        if exe.lower().endswith("python.exe"):
            exe = exe[:-10] + "pythonw.exe"
        params = f'"{os.path.abspath(__file__)}"'
    return ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, params, None, 1) > 32


class Settings:
    def __init__(self):
        self.data = {"monitorsetup_dir": "", "options_lua": "", "backup_dir": "", "link_moves": True}
        self.path = default_settings_file()
        try:
            with open(pointer_file(), "r", encoding="utf-8") as f:
                p = f.read().strip()
                if p:
                    self.path = p
        except OSError:
            pass
        self.exists = False
        self.reload()

    def reload(self):
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                self.data.update(json.load(f))
                self.exists = True
        except FileNotFoundError:
            pass

    def __getitem__(self, k):
        return self.data.get(k)

    def __setitem__(self, k, v):
        self.data[k] = v

    def save(self):
        os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(self.data, f, indent=2)
        self.exists = True

    def move_to(self, new_path):
        """Store settings.json somewhere else; %APPDATA% keeps a pointer to it."""
        new_path = os.path.normpath(new_path)
        self.path = new_path
        self.save()
        os.makedirs(APP_DIR, exist_ok=True)
        if os.path.normcase(new_path) == os.path.normcase(default_settings_file()):
            try:
                os.remove(pointer_file())
            except OSError:
                pass
        else:
            with open(pointer_file(), "w", encoding="utf-8") as f:
                f.write(new_path)

    def backup_dir(self, sub=""):
        base = self.data.get("backup_dir") or default_backup_dir()
        p = os.path.join(base, sub) if sub else base
        os.makedirs(p, exist_ok=True)
        return p


# ==========================================================================
# options.lua helpers (only the graphics resolution / monitor setup values)
# ==========================================================================
GRAPHICS_KEYS = ("width", "height", "multiMonitorSetup", "fullScreen")


def _graphics_block(text):
    m = re.search(r'\[\s*"graphics"\s*\]\s*=\s*\{', text)
    if not m:
        return None
    depth, i = 1, m.end()
    while i < len(text) and depth:
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
        i += 1
    return m.end(), i - 1


def read_graphics(path):
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        text = f.read()
    blk = _graphics_block(text)
    out = {}
    if not blk:
        return out
    depth = 0
    for line in text[blk[0]:blk[1]].splitlines():
        if depth == 0:
            m = re.match(r'\s*\[\s*"(\w+)"\s*\]\s*=\s*(.+?),?\s*$', line)
            if m and m.group(1) in GRAPHICS_KEYS:
                v = m.group(2).strip()
                out[m.group(1)] = v.strip('"') if v.startswith('"') else (v == "true" if v in ("true", "false") else
                                                                           int(float(v)) if re.match(r"^-?[\d.]+$", v) else v)
        depth += line.count("{") - line.count("}")
    return out


def write_graphics(path, changes):
    """changes: {"width": 4000, "multiMonitorSetup": "BAR", ...}"""
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        text = f.read()
    blk = _graphics_block(text)
    if not blk:
        raise ValueError('No ["graphics"] section found in options.lua')
    lines = text[blk[0]:blk[1]].split("\n")
    done = set()
    depth = 0
    for i, line in enumerate(lines):
        if depth == 0:
            m = re.match(r'(\s*\[\s*"(\w+)"\s*\]\s*=\s*)(.+?)(,?\s*)$', line)
            if m and m.group(2) in changes:
                v = changes[m.group(2)]
                lit = f'"{v}"' if isinstance(v, str) else ("true" if v is True else "false" if v is False else str(v))
                lines[i] = m.group(1) + lit + m.group(4)
                done.add(m.group(2))
        depth += line.count("{") - line.count("}")
    missing = [k for k in changes if k not in done]
    if missing:
        indent = "\t\t"
        extra = []
        for k in missing:
            v = changes[k]
            lit = f'"{v}"' if isinstance(v, str) else ("true" if v is True else "false" if v is False else str(v))
            extra.append(f'{indent}["{k}"] = {lit},')
        lines.insert(1 if lines and not lines[0].strip() else 0, "\n".join(extra))
    new = text[:blk[0]] + "\n".join(lines) + text[blk[1]:]
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(new)


# ==========================================================================
# Small UI helpers
# ==========================================================================
class ScrollFrame(ttk.Frame):
    def __init__(self, master, height=200, **kw):
        super().__init__(master, **kw)
        bg = ttk.Style().lookup("TFrame", "background") or "SystemButtonFace"
        self.canvas = tk.Canvas(self, highlightthickness=0, borderwidth=0, height=height, background=bg)
        vsb = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = ttk.Frame(self.canvas)
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self._win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._win, width=e.width))
        self.canvas.configure(yscrollcommand=vsb.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")
        self.canvas.bind("<Enter>", lambda e: self.canvas.bind_all("<MouseWheel>", self._wheel))
        self.canvas.bind("<Leave>", lambda e: self.canvas.unbind_all("<MouseWheel>"))

    def _wheel(self, e):
        self.canvas.yview_scroll(int(-e.delta / 120), "units")

    def clear(self):
        for w in self.inner.winfo_children():
            w.destroy()


class Dialog(tk.Toplevel):
    """Modal dialog base: override body(frame) and apply() -> bool."""

    def __init__(self, master, title, ok_text="OK"):
        super().__init__(master)
        self.title(title)
        self.transient(master.winfo_toplevel())
        self.resizable(True, True)
        self.result = None
        outer = ttk.Frame(self, padding=14)
        outer.pack(fill="both", expand=True)
        self.body(outer)
        bar = ttk.Frame(self, padding=(14, 0, 14, 14))
        bar.pack(fill="x")
        ttk.Button(bar, text="Cancel", command=self.destroy).pack(side="right")
        ttk.Button(bar, text=ok_text, command=self._ok).pack(side="right", padx=6)
        self.bind("<Escape>", lambda e: self.destroy())
        self.update_idletasks()
        p = master.winfo_toplevel()
        x = p.winfo_rootx() + (p.winfo_width() - self.winfo_reqwidth()) // 2
        y = p.winfo_rooty() + (p.winfo_height() - self.winfo_reqheight()) // 3
        self.geometry(f"+{max(x, 0)}+{max(y, 0)}")
        self.grab_set()
        self.wait_window(self)

    def body(self, f):
        pass

    def apply(self):
        return True

    def _ok(self):
        try:
            if self.apply():
                self.destroy()
        except PermissionError as e:
            messagebox.showerror(APP_NAME, f"{e}\n\nWindows blocks writing there without administrator rights. "
                                           "Use Settings > 'Run as administrator', or pick a folder in Saved Games.",
                                 parent=self)
        except Exception as e:
            messagebox.showerror(APP_NAME, str(e), parent=self)


def int_entry(parent, var, width=7):
    return ttk.Spinbox(parent, from_=-20000, to=20000, increment=1, textvariable=var, width=width)


class MonitorPreview(tk.Canvas):
    """Read-only drawing of a list of displays."""

    def __init__(self, master, **kw):
        super().__init__(master, bg="#1e1f24", highlightthickness=0, **kw)
        self.displays = []
        self.bind("<Configure>", lambda e: self.redraw())

    def show(self, displays, title=""):
        self.displays = displays or []
        self.title = title
        self.redraw()

    def redraw(self):
        self.delete("all")
        W, H = self.winfo_width(), self.winfo_height()
        if not self.displays or W < 20:
            self.create_text(W // 2, H // 2, text="(no displays)", fill="#888")
            return
        minx = min(d["x"] for d in self.displays)
        miny = min(d["y"] for d in self.displays)
        maxx = max(d["x"] + d["width"] for d in self.displays)
        maxy = max(d["y"] + d["height"] for d in self.displays)
        pad = 20
        s = min((W - 2 * pad) / max(1, maxx - minx), (H - 2 * pad - 16) / max(1, maxy - miny))
        ox = (W - (maxx - minx) * s) / 2 - minx * s
        oy = (H - 16 - (maxy - miny) * s) / 2 - miny * s + 16
        if getattr(self, "title", ""):
            self.create_text(8, 6, text=self.title, anchor="nw", fill="#bbb", font=("Segoe UI", 9))
        for n, d in enumerate(self.displays):
            x0, y0 = ox + d["x"] * s, oy + d["y"] * s
            x1, y1 = x0 + d["width"] * s, y0 + d["height"] * s
            self.create_rectangle(x0, y0, x1, y1, fill="#2f3340" if not d.get("primary") else "#28405e",
                                  outline="#8fa3c0", width=2)
            txt = f"{n + 1}{'  ★ primary' if d.get('primary') else ''}\n{d.get('monitor', '')}\n" \
                  f"{d['width']}×{d['height']}\npos {d['x']},{d['y']}"
            self.create_text((x0 + x1) / 2, (y0 + y1) / 2, text=txt, fill="#e8ecf2", justify="center",
                             font=("Segoe UI", 9), width=max(40, x1 - x0 - 6))


# ==========================================================================
# Windows display layout: restore dialog with keep / revert countdown
# ==========================================================================
class RestoreDisplaysDialog(Dialog):
    def __init__(self, master, snapshot):
        self.snap = snapshot
        self.current = windisplay.get_displays()
        super().__init__(master, "Restore Windows display layout", ok_text="Apply")

    def body(self, f):
        ttk.Label(f, text="Match each saved display to a display that is connected now.\n"
                          "A replaced monitor is matched to the display that is now in its place "
                          "(the primary is matched to the new primary).", justify="left").grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 10))
        mapping = windisplay.auto_map(self.snap["displays"], self.current)
        choices = ["(skip)"] + [windisplay.label(c) for c in self.current]
        self.vars = []
        for i, s in enumerate(self.snap["displays"]):
            ttk.Label(f, text="Saved: " + windisplay.label(s)).grid(row=i + 1, column=0, sticky="w", padx=(0, 10), pady=2)
            v = tk.StringVar()
            dev = mapping.get(i)
            v.set(next((windisplay.label(c) for c in self.current if c["device"] == dev), "(skip)"))
            ttk.Combobox(f, textvariable=v, values=choices, state="readonly", width=60).grid(row=i + 1, column=1, sticky="ew")
            self.vars.append(v)
        self.mode = tk.BooleanVar(value=False)
        ttk.Checkbutton(f, text="Also restore resolution, refresh rate and orientation "
                                "(leave off when the new monitor has a different resolution)",
                        variable=self.mode).grid(row=99, column=0, columnspan=2, sticky="w", pady=(10, 0))
        f.columnconfigure(1, weight=1)

    def apply(self):
        assigns = []
        lbl2dev = {windisplay.label(c): c["device"] for c in self.current}
        for s, v in zip(self.snap["displays"], self.vars):
            dev = lbl2dev.get(v.get())
            if dev:
                if any(a[0] == dev for a in assigns):
                    raise ValueError(f"{dev} is selected twice")
                assigns.append((dev, s))
        if not assigns:
            raise ValueError("No displays selected")
        ok, msg = windisplay.apply_layout(assigns, include_mode=self.mode.get(), test_only=True)
        if not ok:
            raise ValueError("Windows rejected this layout:\n" + msg)
        before = windisplay.get_displays()
        ok, msg = windisplay.apply_layout(assigns, include_mode=self.mode.get())
        if not ok:
            messagebox.showwarning(APP_NAME, msg, parent=self)
        self.result = ok
        self.destroy()
        KeepOrRevert(self.master, before)
        return False


class KeepOrRevert(tk.Toplevel):
    SECONDS = 15

    def __init__(self, master, before):
        super().__init__(master)
        self.before = before
        self.title("Keep these display settings?")
        self.attributes("-topmost", True)
        self.left = self.SECONDS
        f = ttk.Frame(self, padding=18)
        f.pack()
        ttk.Label(f, text="Keep these display settings?", font=("Segoe UI", 12, "bold")).pack(anchor="w")
        self.lbl = ttk.Label(f, text="")
        self.lbl.pack(anchor="w", pady=8)
        b = ttk.Frame(f)
        b.pack(fill="x")
        ttk.Button(b, text="Keep changes", command=self.keep).pack(side="left")
        ttk.Button(b, text="Revert", command=self.revert).pack(side="left", padx=8)
        self.protocol("WM_DELETE_WINDOW", self.revert)
        self.tick()

    def tick(self):
        if self.left <= 0:
            self.revert()
            return
        self.lbl.configure(text=f"Reverting to the previous layout in {self.left} seconds.")
        self.left -= 1
        self._job = self.after(1000, self.tick)

    def keep(self):
        self.after_cancel(self._job)
        self.destroy()

    def revert(self):
        try:
            self.after_cancel(self._job)
        except Exception:
            pass
        windisplay.apply_layout([(d["device"], d) for d in self.before], include_mode=True)
        self.destroy()


# ==========================================================================
# Tab: Monitor Swap (guided workflow)
# ==========================================================================
class SwapTab(ttk.Frame):
    def __init__(self, master, app):
        super().__init__(master, padding=24)
        self.app = app
        ttk.Label(self, text="Monitor Swap - replace a monitor without losing your DCS setup",
                  font=("Segoe UI", 16, "bold")).pack(anchor="w")
        ttk.Label(self, text="Follow these steps. Every step that changes something makes a backup first.",
                  foreground="#555").pack(anchor="w", pady=(2, 18))
        steps = [
            ("1.  BEFORE swapping the monitor: back up everything",
             "Saves your MonitorSetup .lua files, the resolution settings in options.lua and the Windows "
             "monitor arrangement in one backup.", "Back up everything now", self.full_backup),
            ("2.  Swap the monitor, then restore the Windows arrangement",
             "Puts your MFD / TEDAC monitors back where they were relative to the new main monitor.",
             "Restore Windows layout…", lambda: app.show_tab(app.displays_tab)),
            ("3.  Move your DCS config to the new layout",
             "Open your config in the editor and use 'Migrate to new layout…'. It moves every export box "
             "to the same spot on the monitor it was on, then you can fine-tune by dragging.",
             "Open the editor", lambda: app.show_tab(app.editor_tab)),
            ("4.  Save and activate",
             "Save the .lua and click 'Activate in DCS' to update options.lua with the new resolution.",
             None, None),
        ]
        for title, text, btn, cmd in steps:
            box = ttk.Frame(self, padding=(0, 6))
            box.pack(fill="x", pady=4)
            ttk.Label(box, text=title, font=("Segoe UI", 11, "bold")).pack(anchor="w")
            ttk.Label(box, text=text, wraplength=900, justify="left").pack(anchor="w", pady=2)
            if btn:
                ttk.Button(box, text=btn, command=cmd).pack(anchor="w", pady=4)
        self.info = ttk.Label(self, text="", foreground="#555", justify="left")
        self.info.pack(anchor="w", pady=(20, 0))
        self.refresh()

    def refresh(self):
        s = self.app.settings
        self.info.configure(text=f"MonitorSetup folder:  {s['monitorsetup_dir'] or '(not set)'}\n"
                                 f"options.lua:  {s['options_lua'] or '(not set)'}\n"
                                 f"Backups:  {s.backup_dir()}")

    def full_backup(self):
        label = simpledialog.askstring(APP_NAME, "Name for this backup:", initialvalue="Before monitor swap",
                                       parent=self)
        if label is None:
            return
        path = self.app.backups_tab.create_backup(label)
        snap_path = self.app.displays_tab.save_layout(label)
        if path:
            messagebox.showinfo(APP_NAME, f"Backup created:\n{path}\n\nWindows layout saved:\n{snap_path}", parent=self)


# ==========================================================================
# Tab: DCS backups
# ==========================================================================
class BackupsTab(ttk.Frame):
    def __init__(self, master, app):
        super().__init__(master, padding=12)
        self.app = app
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(0, 8))
        ttk.Button(bar, text="Create backup…", command=self.ask_create).pack(side="left")
        ttk.Button(bar, text="Restore selected…", command=self.restore).pack(side="left", padx=6)
        ttk.Button(bar, text="Delete", command=self.delete).pack(side="left")
        ttk.Button(bar, text="Open backup folder", command=lambda: open_in_explorer(self.folder())).pack(side="right")
        ttk.Button(bar, text="Refresh", command=self.refresh).pack(side="right", padx=6)

        pw = ttk.PanedWindow(self, orient="horizontal")
        pw.pack(fill="both", expand=True)
        left = ttk.Frame(pw)
        self.tree = ttk.Treeview(left, columns=("date", "label", "files"), show="headings", selectmode="browse")
        for c, w, t in (("date", 150, "Created"), ("label", 240, "Name"), ("files", 170, "Contents")):
            self.tree.heading(c, text=t)
            self.tree.column(c, width=w, stretch=(c == "label"))
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.show_details())
        pw.add(left, weight=1)
        right = ttk.Frame(pw)
        self.details = tk.Text(right, wrap="none", height=10, font=("Consolas", 9), relief="flat")
        self.details.pack(fill="both", expand=True)
        pw.add(right, weight=1)
        self.refresh()

    def folder(self):
        return self.app.settings.backup_dir("dcs_backups")

    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        for fn in sorted(os.listdir(self.folder()), reverse=True):
            if not fn.lower().endswith(".zip"):
                continue
            p = os.path.join(self.folder(), fn)
            try:
                with zipfile.ZipFile(p) as z:
                    man = json.loads(z.read("manifest.json"))
                n = len(man.get("files") or man.get("lua_files", []))
                what = f"{n} config(s)" + (" + options.lua" if man.get("options_lua") or man.get("graphics") else "")
                self.tree.insert("", "end", iid=p, values=(man.get("created", "").replace("T", " "),
                                                           man.get("label", ""), what))
            except Exception:
                self.tree.insert("", "end", iid=p, values=("?", fn, "?"))

    def selected(self):
        sel = self.tree.selection()
        return sel[0] if sel else None

    def show_details(self):
        p = self.selected()
        self.details.delete("1.0", "end")
        if not p:
            return
        try:
            with zipfile.ZipFile(p) as z:
                man = json.loads(z.read("manifest.json"))
                lines = [f"File: {p}", f"Created: {man.get('created')}", f"Name: {man.get('label')}",
                         f"From MonitorSetup folder: {man.get('monitorsetup_dir')}",
                         f"From options.lua: {man.get('options_lua') or '-'}", ""]
                if man.get("graphics"):
                    lines.append("options.lua graphics: " + ", ".join(f"{k}={v}" for k, v in man["graphics"].items()))
                lines.append("")
                lines.append("Monitor configs:")
                for e in backup_entries(man):
                    lines.append(f"  {'* ' if e.get('active') else '  '}{e['file']:<32} {e.get('name') or '':<24} -> {e['path']}")
                lines.append("  (* = active in options.lua at the time of the backup)")
                if "windows_displays.json" in z.namelist():
                    snap = json.loads(z.read("windows_displays.json"))
                    lines.append("")
                    lines.append("Windows displays:")
                    lines += ["  " + windisplay.label(d) for d in snap["displays"]]
            self.details.insert("1.0", "\n".join(lines))
        except Exception as e:
            self.details.insert("1.0", f"Cannot read backup: {e}")

    def ask_create(self):
        CreateBackupDialog(self)

    def backup_items(self):
        """Everything that can go into a backup: options.lua and every MonitorSetup .lua file."""
        return list_monitor_configs(self.app.settings)

    def create_backup(self, label, quiet=False, files=None, include_options=True, include_windows=True):
        """files: list of full paths of MonitorSetup files to include (None = all of them)."""
        s = self.app.settings
        configs = self.backup_items()
        if files is not None:
            wanted = {os.path.normcase(p) for p in files}
            configs = [c for c in configs if os.path.normcase(c["path"]) in wanted]
        opt = s["options_lua"] if include_options and s["options_lua"] and os.path.isfile(s["options_lua"]) else None
        if not configs and not opt and not include_windows:
            if not quiet:
                messagebox.showerror(APP_NAME, "Nothing selected to back up.", parent=self)
            return None
        path = os.path.join(self.folder(), f"{now_stamp()}_{safe_name(label)[:40]}.zip")
        folders = []
        entries = []
        for c in configs:
            if c["folder"] not in folders:
                folders.append(c["folder"])
            entries.append({"zip": f"MonitorSetup/{folders.index(c['folder']) + 1}/{c['file']}",
                            "path": c["path"], "file": c["file"], "folder_label": c["folder_label"],
                            "name": c["name"], "active": c["active"]})
        man = {"tool": APP_NAME, "version": 2, "created": datetime.datetime.now().isoformat(timespec="seconds"),
               "label": label, "monitorsetup_dir": s["monitorsetup_dir"], "options_lua": opt,
               "files": entries, "lua_files": [e["file"] for e in entries]}
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            for e in entries:
                z.write(e["path"], e["zip"])
            if opt:
                z.write(opt, "options.lua")
                try:
                    man["graphics"] = read_graphics(opt)
                except Exception:
                    pass
            if include_windows:
                z.writestr("windows_displays.json", json.dumps(windisplay.snapshot(label), indent=2))
            z.writestr("manifest.json", json.dumps(man, indent=2))
        self.refresh()
        return path

    def delete(self):
        p = self.selected()
        if p and messagebox.askyesno(APP_NAME, f"Delete this backup?\n{os.path.basename(p)}", parent=self):
            os.remove(p)
            self.refresh()
            self.show_details()

    def restore(self):
        p = self.selected()
        if not p:
            messagebox.showinfo(APP_NAME, "Select a backup first.", parent=self)
            return
        RestoreBackupDialog(self, p)


def backup_entries(man):
    """Files in a backup: new manifests list them with their original path; old ones only by name."""
    if man.get("files"):
        return man["files"]
    msdir = man.get("monitorsetup_dir") or ""
    return [{"zip": "MonitorSetup/" + f, "path": os.path.join(msdir, f), "file": f,
             "folder_label": folder_label(msdir) if msdir else "", "name": None, "active": False}
            for f in man.get("lua_files", [])]


class CheckList(ScrollFrame):
    """Scrollable list of checkboxes with section titles."""

    def __init__(self, master, height=260):
        super().__init__(master, height=height)
        self.vars = []

    def section(self, text):
        ttk.Label(self.inner, text=text, font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(6, 0))

    def add(self, text, value, checked=True, bold=False, note=""):
        v = tk.BooleanVar(value=checked)
        row = ttk.Frame(self.inner)
        row.pack(fill="x")
        ttk.Checkbutton(row, text=text, variable=v, style="Bold.TCheckbutton" if bold else "TCheckbutton").pack(
            side="left")
        if note:
            ttk.Label(row, text=note, foreground="#777").pack(side="left", padx=6)
        self.vars.append((v, value))
        return v

    def set_all(self, on):
        for v, _ in self.vars:
            v.set(on)

    def checked(self):
        return [val for v, val in self.vars if v.get()]


class CreateBackupDialog(Dialog):
    def __init__(self, tab):
        self.tab = tab
        super().__init__(tab, "Create DCS backup", ok_text="Create backup")

    def body(self, f):
        s = self.tab.app.settings
        self.minsize(820, 560)
        ttk.Label(f, text="Name for this backup:").pack(anchor="w")
        self.label = tk.StringVar(value=f"Backup {datetime.datetime.now():%Y-%m-%d %H:%M}")
        e = ttk.Entry(f, textvariable=self.label, width=60)
        e.pack(fill="x", pady=(2, 10))
        e.focus_set()
        ttk.Label(f, text="What to include:").pack(anchor="w")
        self.cl = CheckList(f, height=300)
        self.cl.pack(fill="both", expand=True, pady=(2, 4))
        opt = s["options_lua"]
        self.cl.section("DCS settings")
        if opt and os.path.isfile(opt):
            g = {}
            try:
                g = read_graphics(opt)
            except Exception:
                pass
            self.cl.add("options.lua", "__options__",
                        note=f"{opt}   (resolution {g.get('width', '?')}x{g.get('height', '?')}, "
                             f"monitor setup '{g.get('multiMonitorSetup', '?')}')")
        else:
            ttk.Label(self.cl.inner, text="   options.lua not found - set it on the Settings tab",
                      foreground="#c62828").pack(anchor="w")
        configs = self.tab.backup_items()
        last = None
        for c in configs:
            if c["folder"] != last:
                self.cl.section(f"Monitor configs - {c['folder_label']}:  {c['folder']}")
                last = c["folder"]
            note = (f"'{c['name']}'" if c["name"] else "") + ("   active in DCS" if c["active"] else "")
            self.cl.add(("★ " if c["active"] else "") + c["file"], c["path"], bold=c["active"], note=note)
        if not configs:
            ttk.Label(self.cl.inner, text="   no MonitorSetup files found", foreground="#c62828").pack(anchor="w")
        self.cl.section("Windows")
        self.cl.add("Windows monitor arrangement (Settings > System > Display)", "__windows__")
        bar = ttk.Frame(f)
        bar.pack(fill="x")
        ttk.Button(bar, text="All", width=6, command=lambda: self.cl.set_all(True)).pack(side="left")
        ttk.Button(bar, text="None", width=6, command=lambda: self.cl.set_all(False)).pack(side="left", padx=4)

    def apply(self):
        sel = self.cl.checked()
        files = [p for p in sel if p not in ("__options__", "__windows__")]
        p = self.tab.create_backup(self.label.get().strip() or "backup", files=files,
                                   include_options="__options__" in sel, include_windows="__windows__" in sel)
        if p:
            messagebox.showinfo(APP_NAME, f"Backup created:\n{p}", parent=self)
            return True
        return False


class RestoreBackupDialog(Dialog):
    def __init__(self, tab, zpath):
        self.tab = tab
        self.zpath = zpath
        with zipfile.ZipFile(zpath) as z:
            self.man = json.loads(z.read("manifest.json"))
            self.names = z.namelist()
        super().__init__(tab, "Restore DCS backup", ok_text="Restore")

    def body(self, f):
        s = self.tab.app.settings
        self.minsize(820, 600)
        ttk.Label(f, text=f"Backup: {self.man.get('label')}  ({self.man.get('created', '').replace('T', ' ')})",
                  font=("Segoe UI", 10, "bold")).pack(anchor="w")
        ttk.Label(f, text="Monitor configs are put back in the folder they came from.",
                  foreground="#555").pack(anchor="w", pady=(2, 6))
        self.cl = CheckList(f, height=240)
        self.cl.pack(fill="both", expand=True)
        last = None
        for e in backup_entries(self.man):
            if e["zip"] not in self.names:
                continue
            folder = os.path.dirname(e["path"])
            if folder != last:
                self.cl.section(f"{e.get('folder_label') or ''}:  {folder}")
                last = folder
            note = "overwrites the current file" if os.path.isfile(e["path"]) else "file is gone now - will be recreated"
            self.cl.add(("★ " if e.get("active") else "") + e["file"], e, bold=bool(e.get("active")), note=note)
        bar = ttk.Frame(f)
        bar.pack(fill="x", pady=(4, 8))
        ttk.Button(bar, text="All", width=6, command=lambda: self.cl.set_all(True)).pack(side="left")
        ttk.Button(bar, text="None", width=6, command=lambda: self.cl.set_all(False)).pack(side="left", padx=4)
        self.opt = tk.StringVar(value="values" if "options.lua" in self.names else "none")
        lf = ttk.LabelFrame(f, text=f"options.lua  ->  {s['options_lua'] or '(not set)'}", padding=8)
        lf.pack(fill="x")
        st = "normal" if "options.lua" in self.names else "disabled"
        ttk.Radiobutton(lf, text="Don't touch", value="none", variable=self.opt).pack(anchor="w")
        ttk.Radiobutton(lf, text="Restore only resolution + monitor setup (recommended)", value="values",
                        variable=self.opt, state=st).pack(anchor="w")
        ttk.Radiobutton(lf, text="Restore the whole file (also reverts all other DCS options)", value="full",
                        variable=self.opt, state=st).pack(anchor="w")
        self.win = tk.BooleanVar(value=False)
        ttk.Checkbutton(f, text="Also restore the Windows display arrangement from this backup",
                        variable=self.win, state="normal" if "windows_displays.json" in self.names else "disabled"
                        ).pack(anchor="w", pady=(10, 0))

    def apply(self):
        s = self.tab.app.settings
        entries = self.cl.checked()
        opt = self.opt.get()
        if opt != "none" and not s["options_lua"]:
            raise ValueError("options.lua location is not set (Settings tab)")
        pre = self.tab.create_backup("auto before restore", quiet=True)
        with zipfile.ZipFile(self.zpath) as z:
            for e in entries:
                os.makedirs(os.path.dirname(e["path"]), exist_ok=True)
                with open(e["path"], "wb") as out:
                    out.write(z.read(e["zip"]))
            if opt == "full":
                with open(s["options_lua"], "wb") as out:
                    out.write(z.read("options.lua"))
            elif opt == "values":
                g = self.man.get("graphics") or {}
                changes = {k: g[k] for k in ("width", "height", "multiMonitorSetup") if k in g}
                if changes:
                    write_graphics(s["options_lua"], changes)
            snap = json.loads(z.read("windows_displays.json")) if self.win.get() else None
        msg = (f"Restored {len(entries)} monitor config(s)" + (" and options.lua" if opt != "none" else "") + "."
               + (f"\nThe state before the restore was saved as:\n{pre}" if pre else ""))
        messagebox.showinfo(APP_NAME, msg, parent=self)
        self.destroy()
        if snap:
            RestoreDisplaysDialog(self.tab, snap)
        self.tab.app.displays_tab.refresh()
        self.tab.app.editor_tab.refresh_config_files()
        return False


# ==========================================================================
# Tab: Windows displays
# ==========================================================================
class DisplaysTab(ttk.Frame):
    def __init__(self, master, app):
        super().__init__(master, padding=12)
        self.app = app
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=(0, 8))
        ttk.Button(bar, text="Save current layout…", command=self.ask_save).pack(side="left")
        ttk.Button(bar, text="Restore selected…", command=self.restore).pack(side="left", padx=6)
        ttk.Button(bar, text="Delete", command=self.delete).pack(side="left")
        ttk.Button(bar, text="Windows Display settings", command=lambda: os.startfile("ms-settings:display")
                   ).pack(side="right")
        ttk.Button(bar, text="Open folder", command=lambda: open_in_explorer(self.folder())).pack(side="right", padx=6)
        ttk.Button(bar, text="Refresh", command=self.refresh).pack(side="right")

        pw = ttk.PanedWindow(self, orient="horizontal")
        pw.pack(fill="both", expand=True)
        left = ttk.Frame(pw)
        ttk.Label(left, text="Saved layouts", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        self.tree = ttk.Treeview(left, columns=("date", "note", "n"), show="headings", selectmode="browse")
        for c, w, t in (("date", 140, "Saved"), ("note", 200, "Name"), ("n", 60, "Displays")):
            self.tree.heading(c, text=t)
            self.tree.column(c, width=w, stretch=(c == "note"))
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", lambda e: self.preview_selected())
        pw.add(left, weight=1)
        right = ttk.Frame(pw)
        self.cur = MonitorPreview(right, height=260)
        self.cur.pack(fill="both", expand=True)
        self.saved = MonitorPreview(right, height=260)
        self.saved.pack(fill="both", expand=True, pady=(6, 0))
        pw.add(right, weight=2)
        self.refresh()

    def folder(self):
        return self.app.settings.backup_dir("display_layouts")

    def list_snapshots(self):
        out = []
        for fn in sorted(os.listdir(self.folder()), reverse=True):
            if fn.lower().endswith(".json"):
                p = os.path.join(self.folder(), fn)
                try:
                    out.append((p, windisplay.load_snapshot(p)))
                except Exception:
                    pass
        return out

    def refresh(self):
        self.cur.show(windisplay.get_displays(), "Current Windows layout")
        self.tree.delete(*self.tree.get_children())
        for p, snap in self.list_snapshots():
            self.tree.insert("", "end", iid=p, values=(snap.get("created", "").replace("T", " "),
                                                       snap.get("note", ""), len(snap["displays"])))
        self.preview_selected()

    def preview_selected(self):
        sel = self.tree.selection()
        if sel:
            snap = windisplay.load_snapshot(sel[0])
            self.saved.show(snap["displays"], f"Saved: {snap.get('note', '')}  ({snap.get('created', '')})")
        else:
            self.saved.show([], "Select a saved layout")

    def save_layout(self, note):
        p = os.path.join(self.folder(), f"{now_stamp()}_{safe_name(note)[:40]}.json")
        windisplay.save_snapshot(p, note)
        self.refresh()
        return p

    def ask_save(self):
        note = simpledialog.askstring(APP_NAME, "Name for this layout:", parent=self)
        if note is not None:
            self.save_layout(note)

    def delete(self):
        sel = self.tree.selection()
        if sel and messagebox.askyesno(APP_NAME, "Delete this saved layout?", parent=self):
            os.remove(sel[0])
            self.refresh()

    def restore(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo(APP_NAME, "Select a saved layout first.", parent=self)
            return
        RestoreDisplaysDialog(self, windisplay.load_snapshot(sel[0]))
        self.after(500, self.refresh)


# ==========================================================================
# Tab: Settings
# ==========================================================================
class SettingsTab(ttk.Frame):
    def __init__(self, master, app):
        super().__init__(master, padding=18)
        self.app = app
        s = app.settings
        ttk.Label(self, text="Where are your DCS files?", font=("Segoe UI", 13, "bold")).grid(
            row=0, column=0, columnspan=4, sticky="w")
        ttk.Label(self, text="Filled in with the standard locations and checked. Change them with the dropdown, "
                             "by typing, or with Browse…", foreground="#555").grid(
            row=1, column=0, columnspan=4, sticky="w", pady=(2, 14))
        ms, opts = detect_candidates()
        self.ms = tk.StringVar(value=s["monitorsetup_dir"] or pick_default(default_monitorsetup_dir(), ms, os.path.isdir))
        self.opt = tk.StringVar(value=s["options_lua"] or pick_default(default_options_lua(), opts, os.path.isfile))
        self.bk = tk.StringVar(value=s["backup_dir"] or default_backup_dir())
        self.sf = tk.StringVar(value=s.path)
        rows = (("DCS MonitorSetup folder", self.ms, ms, "dir", "monitorsetup"),
                ("DCS options.lua", self.opt, opts, "file", "options"),
                ("Backup folder", self.bk, [default_backup_dir()], "dir", "backup"),
                ("This tool's settings file", self.sf, [default_settings_file()], "json", "settings"))
        self.checks = []
        r = 2
        for lbl, var, cands, browse_kind, check_kind in rows:
            ttk.Label(self, text=lbl).grid(row=r, column=0, sticky="w", pady=(6, 0), padx=(0, 10))
            ttk.Combobox(self, textvariable=var, values=cands, width=90).grid(row=r, column=1, sticky="ew", pady=(6, 0))
            ttk.Button(self, text="Browse…", command=lambda v=var, k=browse_kind: self.browse(v, k)).grid(
                row=r, column=2, padx=6, pady=(6, 0))
            chk = ttk.Label(self, text="")
            chk.grid(row=r + 1, column=1, sticky="w")
            self.checks.append((chk, var, check_kind))
            var.trace_add("write", lambda *a: self.after_idle(self.recheck))
            r += 2
        # extra buttons for the settings file and admin rights
        sfb = ttk.Frame(self)
        sfb.grid(row=r - 2, column=3, sticky="w", pady=(6, 0))
        ttk.Button(sfb, text="Edit", command=self.edit_settings_file).pack(side="left")
        ttk.Button(sfb, text="Reload", command=self.reload_settings_file).pack(side="left", padx=4)
        self.admin_btn = ttk.Button(self, text="Run as administrator", command=self.run_as_admin)
        self.columnconfigure(1, weight=1)
        bar = ttk.Frame(self)
        bar.grid(row=r, column=1, sticky="w", pady=14)
        ttk.Button(bar, text="Save settings", command=self.save).pack(side="left")
        ttk.Button(bar, text="Check again", command=self.recheck).pack(side="left", padx=6)
        ttk.Button(bar, text="Reset to standard locations", command=self.reset_defaults).pack(side="left")
        self.status = ttk.Label(self, text="", foreground="#555")
        self.status.grid(row=r + 1, column=0, columnspan=4, sticky="w")
        ttk.Label(self, text="Note: DCS also reads MonitorSetup files from Saved Games\\DCS\\Config\\MonitorSetup. "
                             "Files there survive DCS updates/repairs and need no administrator rights.",
                  foreground="#555").grid(row=r + 2, column=0, columnspan=4, sticky="w", pady=(10, 0))
        upd = ttk.Frame(self)
        upd.grid(row=r + 3, column=0, columnspan=4, sticky="w", pady=(18, 0))
        self.check_updates = tk.BooleanVar(value=s["check_updates"] is not False)
        ttk.Checkbutton(upd, text="Look for a new version on GitHub when the tool starts",
                        variable=self.check_updates, command=self.toggle_updates).pack(side="left")
        ttk.Button(upd, text="Check for updates now",
                   command=lambda: app.check_for_updates(manual=True, parent=self)).pack(side="left", padx=10)
        ttk.Label(upd, text=f"Version {updater.VERSION}", foreground="#555").pack(side="left")
        self.recheck()

    def toggle_updates(self):
        s = self.app.settings
        s["check_updates"] = self.check_updates.get()
        if s.exists:                       # on first start this is saved by the Save button
            s.save()

    COLORS = {"ok": "#1a7f37", "warn": "#b35900", "bad": "#c62828"}

    def recheck(self):
        for lbl, var, kind in self.checks:
            level, msg = check_path(kind, var.get())
            lbl.configure(text=msg, foreground=self.COLORS[level])
            if kind == "monitorsetup":
                if level == "warn":
                    self.admin_btn.grid(row=3, column=2, padx=6, sticky="w")
                else:
                    self.admin_btn.grid_remove()

    def reset_defaults(self):
        ms, opts = detect_candidates()
        self.ms.set(pick_default(default_monitorsetup_dir(), ms, os.path.isdir))
        self.opt.set(pick_default(default_options_lua(), opts, os.path.isfile))
        self.bk.set(default_backup_dir())
        self.sf.set(default_settings_file())

    def browse(self, var, kind):
        cur = var.get().strip()
        if kind == "dir":
            p = filedialog.askdirectory(initialdir=cur if os.path.isdir(cur) else saved_games_dir(), parent=self)
        elif kind == "json":
            p = filedialog.asksaveasfilename(initialdir=os.path.dirname(cur) if cur else APP_DIR,
                                             initialfile=os.path.basename(cur) or "settings.json",
                                             defaultextension=".json", confirmoverwrite=False,
                                             filetypes=[("Settings", "*.json")], parent=self)
        else:
            p = filedialog.askopenfilename(initialdir=os.path.dirname(cur) if cur else saved_games_dir(),
                                           filetypes=[("options.lua", "options.lua"), ("Lua", "*.lua")], parent=self)
        if p:
            var.set(os.path.normpath(p))

    def edit_settings_file(self):
        s = self.app.settings
        if not os.path.isfile(s.path):
            s.save()
        subprocess.Popen(["notepad.exe", s.path])
        self.status.configure(text="After editing and saving in Notepad, click Reload.")

    def reload_settings_file(self):
        s = self.app.settings
        try:
            s.reload()
        except Exception as e:
            messagebox.showerror(APP_NAME, f"Could not read {s.path}:\n{e}", parent=self)
            return
        self.ms.set(s["monitorsetup_dir"] or "")
        self.opt.set(s["options_lua"] or "")
        self.bk.set(s["backup_dir"] or default_backup_dir())
        self.app.on_settings_changed()
        self.status.configure(text=f"Reloaded {s.path}")

    def run_as_admin(self):
        if self.app.editor_tab.dirty and not messagebox.askyesno(
                APP_NAME, "The config editor has unsaved changes that will be lost. Continue?", parent=self):
            return
        self.save()
        if relaunch_as_admin():
            self.app.root.destroy()

    def save(self, quiet=False):
        s = self.app.settings
        ms = self.ms.get().strip()
        if ms and not os.path.isdir(ms):
            if messagebox.askyesno(APP_NAME, f"{ms}\ndoes not exist. Create it?", parent=self):
                try:
                    os.makedirs(ms, exist_ok=True)
                except OSError as e:
                    messagebox.showerror(APP_NAME, f"Could not create it:\n{e}", parent=self)
                    return False
            else:
                return False
        s["monitorsetup_dir"] = ms
        s["options_lua"] = self.opt.get().strip()
        s["backup_dir"] = self.bk.get().strip()
        new_sf = self.sf.get().strip() or default_settings_file()
        if os.path.normcase(os.path.normpath(new_sf)) != os.path.normcase(os.path.normpath(s.path)):
            s.move_to(new_sf)
        else:
            s.save()
        self.status.configure(text=f"Saved to {s.path}")
        self.recheck()
        self.app.on_settings_changed()
        return True


class FirstRunDialog(Dialog):
    def __init__(self, app):
        self.app = app
        super().__init__(app.root, "Welcome - where are your DCS monitor configs?", ok_text="Save")

    def body(self, f):
        self.tab = SettingsTab(f, self.app)
        self.tab.pack(fill="both", expand=True)

    def apply(self):
        return self.tab.save()


# ==========================================================================
# Editor
# ==========================================================================
def r_center(r):
    return r["x"] + r["width"] / 2, r["y"] + r["height"] / 2


def overlap(a, b):
    w = min(a["x"] + a["width"], b["x"] + b["width"]) - max(a["x"], b["x"])
    h = min(a["y"] + a["height"], b["y"] + b["height"]) - max(a["y"], b["y"])
    return max(0, w) * max(0, h)


def monitor_of(r, monitors):
    best, area = None, 0
    for m in monitors:
        a = overlap(r, m)
        if a > area:
            best, area = m, a
    return best


# --------------------------------------------------------------------------
# Drawings that make each box look like the DCS display it exports.
# MFCDs default to the A-10C look: square bezel, 5 push-buttons per side,
# LEFT = TAD page, RIGHT = targeting pod page.
# --------------------------------------------------------------------------
def display_kind(name):
    if name == CENTER_KEY:
        return "cockpit"
    if name == UI_KEY:
        return None
    n = name.upper()
    if "TEDAC" in n:
        return "tedac"
    if n == "SHKVAL" or n.endswith("_TV") or "DSCG_TV" in n:
        return "tv"
    if "ABRIS" in n or "WAYPOINT" in n or n == "VIGGEN_NAV" or "CDNU" in n:
        return "map"
    if "RWR" in n or "ALR" in n or "ECMD" in n:
        return "rwr"
    if "RADAR" in n or "DDD" in n or "RP22" in n or "MIG29_HDD" in n or "DSCG_PILOT" in n:
        return "radar"
    if "TID" in n or "HSD" in n or "EHSI" in n:
        return "hsi"
    if "HUD" in n or "VDI" in n:
        return "hud"
    if "MFCD" in n or "MFD" in n or "HDD" in n or "SFD" in n:
        return "mfcd"
    if "JESTER" in n:
        return "menu"
    return "panel"


def display_side(name):
    n = name.upper()
    if "CENTER" in n or "CENTRE" in n:
        return "center"
    if "LEFT" in n or n.endswith("L_MFCD") or "LMFD" in n or n.endswith("_1"):
        return "left"
    if "RIGHT" in n or n.endswith("R_MFCD") or "RMFD" in n or n.endswith("_2"):
        return "right"
    return "center"


GREEN, AMBER = "#3fe36b", "#f0a832"


def draw_display_art(cv, kind, side, x0, y0, x1, y1):
    w, h = x1 - x0, y1 - y0
    if w < 10 or h < 10 or not kind:
        return
    lw = 1 if min(w, h) < 120 else 2
    if kind == "cockpit":
        hor = y0 + h * 0.48
        cv.create_rectangle(x0, y0, x1, hor, fill="#4f7fb5", outline="")
        cv.create_rectangle(x0, hor, x1, y1, fill="#6b5a3e", outline="")
        cx = (x0 + x1) / 2
        # HUD symbology
        for k in (-2, -1, 1, 2):
            yy = hor - k * h * 0.07
            cv.create_line(cx - w * 0.07, yy, cx - w * 0.02, yy, fill=GREEN, width=lw)
            cv.create_line(cx + w * 0.02, yy, cx + w * 0.07, yy, fill=GREEN, width=lw)
        cv.create_line(cx - w * 0.12, hor, cx + w * 0.12, hor, fill=GREEN, width=lw)
        r = min(w, h) * 0.015
        cv.create_oval(cx - r, hor - r, cx + r, hor + r, outline=GREEN, width=lw)
        # dashboard + canopy frame
        d = y0 + h * 0.74
        cv.create_polygon(x0, y1, x0, d, x0 + w * 0.28, d - h * 0.06, x1 - w * 0.28, d - h * 0.06, x1, d, x1, y1,
                          fill="#2a2c30", outline="#17181a")
        cv.create_line(x0 + w * 0.06, y0, x0 + w * 0.2, d - h * 0.03, fill="#1f2023", width=max(2, int(w / 120)))
        cv.create_line(x1 - w * 0.06, y0, x1 - w * 0.2, d - h * 0.03, fill="#1f2023", width=max(2, int(w / 120)))
        return

    bezel = {"mfcd": 0.11, "tedac": 0.10}.get(kind, 0.05)
    pad = min(w, h) * bezel
    cv.create_rectangle(x0, y0, x1, y1, fill="#3a3c40", outline="#1d1e20")
    sx0, sy0, sx1, sy1 = x0 + pad, y0 + pad, x1 - pad, y1 - pad
    sw, sh = sx1 - sx0, sy1 - sy0
    scx, scy = (sx0 + sx1) / 2, (sy0 + sy1) / 2
    screen_bg = {"tedac": "#262626", "tv": "#2b2b2b", "map": "#c9c0a0", "panel": "#101010"}.get(kind, "#040804")
    cv.create_rectangle(sx0, sy0, sx1, sy1, fill=screen_bg, outline="#000")

    # push buttons around the screen (A-10C MFCD: 5 per side)
    if kind in ("mfcd", "tedac") and pad > 4:
        bs = pad * 0.45
        for i in range(5):
            f = (i + 1) / 6
            bx = sx0 + sw * f
            by = sy0 + sh * f
            for (cx_, cy_) in ((bx, y0 + pad / 2), (bx, y1 - pad / 2), (x0 + pad / 2, by), (x1 - pad / 2, by)):
                cv.create_rectangle(cx_ - bs / 2, cy_ - bs / 2, cx_ + bs / 2, cy_ + bs / 2, fill="#5e6166",
                                    outline="#202124")
    if min(sw, sh) < 14:
        return

    if kind == "mfcd" and side == "left":            # A-10C TAD
        for f in (0.15, 0.3, 0.45):
            r = min(sw, sh) * f
            cv.create_oval(scx - r, scy - r, scx + r, scy + r, outline="#1f8f3d", width=lw)
        s = min(sw, sh) * 0.04
        cv.create_polygon(scx, scy - s * 1.6, scx - s, scy + s, scx + s, scy + s, fill=GREEN)
        b = min(sw, sh) * 0.03
        bx, by = scx + sw * 0.18, scy - sh * 0.2
        cv.create_oval(bx - b, by - b, bx + b, by + b, outline="#4fb3ff", width=lw)
        cv.create_line(scx, scy, bx, by, fill="#4fb3ff", dash=(3, 2))
        _osb_labels(cv, sx0, sy0, sx1, sy1, ["TAD", "TGP", "DSMS", "MSG", "STAT"])
    elif kind == "mfcd" and side == "right":         # A-10C targeting pod
        cv.create_rectangle(sx0 + 1, sy0 + 1, sx1 - 1, sy1 - 1, fill="#1c231c", outline="")
        cv.create_line(sx0 + sw * 0.15, scy, sx1 - sw * 0.15, scy, fill="white", width=lw)
        cv.create_line(scx, sy0 + sh * 0.15, scx, sy1 - sh * 0.15, fill="white", width=lw)
        g = min(sw, sh) * 0.07
        cv.create_rectangle(scx - g, scy - g, scx + g, scy + g, outline="white", width=lw)
        _osb_labels(cv, sx0, sy0, sx1, sy1, ["A-G", "CCD", "WHOT", "STBY", "TGP"])
    elif kind == "mfcd":                             # centre/other MFCD: moving map
        _map(cv, sx0, sy0, sx1, sy1, dark=True)
    elif kind in ("tedac", "tv"):                    # FLIR / TV image
        for i in range(6):
            yy = sy0 + sh * (0.55 + i * 0.075)
            cv.create_rectangle(sx0 + 1, yy, sx1 - 1, min(sy1 - 1, yy + sh * 0.08),
                                fill=["#3a3a3a", "#444", "#4e4e4e", "#575757", "#616161", "#6b6b6b"][i], outline="")
        cv.create_line(scx - sw * 0.2, scy, scx - sw * 0.05, scy, fill="white", width=lw)
        cv.create_line(scx + sw * 0.05, scy, scx + sw * 0.2, scy, fill="white", width=lw)
        cv.create_line(scx, scy - sh * 0.2, scx, scy - sh * 0.05, fill="white", width=lw)
        cv.create_line(scx, scy + sh * 0.05, scx, scy + sh * 0.2, fill="white", width=lw)
    elif kind == "map":
        _map(cv, sx0, sy0, sx1, sy1, dark=False)
    elif kind == "rwr":
        for f in (0.15, 0.3, 0.45):
            r = min(sw, sh) * f
            cv.create_oval(scx - r, scy - r, scx + r, scy + r, outline="#1f8f3d", width=lw)
        r = min(sw, sh) * 0.45
        cv.create_line(scx - r, scy, scx + r, scy, fill="#1f8f3d")
        cv.create_line(scx, scy - r, scx, scy + r, fill="#1f8f3d")
        if min(sw, sh) > 50:
            fs = max(6, int(min(sw, sh) / 14))
            for t, dx, dy in (("29", 0.22, -0.18), ("S", -0.25, 0.1), ("U", 0.05, 0.28)):
                cv.create_text(scx + sw * dx, scy + sh * dy, text=t, fill=GREEN, font=("Consolas", fs, "bold"))
    elif kind == "radar":
        for i in range(1, 4):
            cv.create_line(sx0 + sw * i / 4, sy0, sx0 + sw * i / 4, sy1, fill="#164d26")
            cv.create_line(sx0, sy0 + sh * i / 4, sx1, sy0 + sh * i / 4, fill="#164d26")
        b = max(2, min(sw, sh) * 0.03)
        for fx, fy in ((0.3, 0.3), (0.62, 0.45), (0.5, 0.7)):
            cv.create_rectangle(sx0 + sw * fx - b, sy0 + sh * fy - b / 2, sx0 + sw * fx + b, sy0 + sh * fy + b / 2,
                                fill=GREEN, outline="")
    elif kind == "hsi":
        r = min(sw, sh) * 0.42
        cv.create_oval(scx - r, scy - r, scx + r, scy + r, outline=GREEN, width=lw)
        import math
        for i in range(36):
            a = math.radians(i * 10)
            r2 = r * (0.88 if i % 3 else 0.8)
            cv.create_line(scx + r * math.sin(a), scy - r * math.cos(a), scx + r2 * math.sin(a), scy - r2 * math.cos(a),
                           fill=GREEN)
        cv.create_line(scx, scy - r * 0.7, scx, scy + r * 0.7, fill="#e0d040", width=lw + 1)
    elif kind == "hud":
        for k in (-2, -1, 0, 1, 2):
            yy = scy - k * sh * 0.15
            cv.create_line(scx - sw * 0.25, yy, scx - sw * 0.06, yy, fill=GREEN, width=lw)
            cv.create_line(scx + sw * 0.06, yy, scx + sw * 0.25, yy, fill=GREEN, width=lw)
    elif kind in ("menu", "panel"):
        col = GREEN if kind == "menu" else AMBER
        n = max(2, min(8, int(sh / 14)))
        for i in range(n):
            yy = sy0 + sh * (i + 0.7) / (n + 0.4)
            ln = sw * (0.75 if i % 2 else 0.55)
            cv.create_line(sx0 + sw * 0.1, yy, sx0 + sw * 0.1 + ln, yy, fill=col, width=max(1, int(sh / n / 5)))


def _osb_labels(cv, sx0, sy0, sx1, sy1, labels):
    sw, sh = sx1 - sx0, sy1 - sy0
    if min(sw, sh) < 110:
        return
    fs = max(6, int(min(sw, sh) / 26))
    for i, t in enumerate(labels):
        cv.create_text(sx0 + sw * (i + 1) / 6, sy1 - fs, text=t, fill=GREEN, font=("Consolas", fs))


def _map(cv, sx0, sy0, sx1, sy1, dark):
    sw, sh = sx1 - sx0, sy1 - sy0
    land, water, road = ("#1e3b22", "#12304a", "#6d6d6d") if dark else ("#b8c79a", "#8fb3d6", "#a0522d")
    cv.create_rectangle(sx0 + 1, sy0 + 1, sx1 - 1, sy1 - 1, fill=land, outline="")
    cv.create_polygon(sx0 + 1, sy0 + sh * 0.6, sx0 + sw * 0.35, sy0 + sh * 0.7, sx0 + sw * 0.5, sy1 - 1,
                      sx0 + 1, sy1 - 1, fill=water, outline="")
    cv.create_line(sx0 + sw * 0.1, sy0 + sh * 0.2, sx0 + sw * 0.45, sy0 + sh * 0.45, sx0 + sw * 0.85,
                   sy0 + sh * 0.3, fill=road, width=2)
    cv.create_line(sx0 + sw * 0.25, sy0 + sh * 0.8, sx0 + sw * 0.55, sy0 + sh * 0.5, sx0 + sw * 0.8,
                   sy0 + sh * 0.75, fill="#d04040", width=2, dash=(4, 2))
    s = min(sw, sh) * 0.04
    cx, cy = sx0 + sw * 0.55, sy0 + sh * 0.5
    cv.create_polygon(cx, cy - s * 1.5, cx - s, cy + s, cx + s, cy + s, fill="#ffffff" if dark else "#202020")


class MonitorOverlay(tk.Toplevel):
    """A borderless window drawn exactly where an export will appear in DCS, on the real monitor.
    Drag it to move, drag the bottom-right corner to resize. Changes go straight into the editor."""
    GRIP = 22

    def __init__(self, ed, gkey):
        super().__init__(ed)
        self.ed, self.gkey = ed, gkey
        self.names, self.key, self.rect = [gkey], gkey, None
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        try:
            self.attributes("-alpha", 0.93)
        except tk.TclError:
            pass
        self.cv = tk.Canvas(self, highlightthickness=0, bd=0, bg="#000")
        self.cv.pack(fill="both", expand=True)
        self.cv.bind("<ButtonPress-1>", self.on_press)
        self.cv.bind("<B1-Motion>", self.on_drag)
        self.cv.bind("<ButtonRelease-1>", self.on_release)
        self.cv.bind("<Motion>", self.on_motion)
        self.bind("<Escape>", lambda e: ed.stop_live())
        for k, d in (("Left", (-1, 0)), ("Right", (1, 0)), ("Up", (0, -1)), ("Down", (0, 1))):
            self.bind(f"<{k}>", lambda e, d=d: ed.canvas.nudge(*d, 1))
            self.bind(f"<Shift-{k}>", lambda e, d=d: ed.canvas.nudge(*d, 10))
        self._geom = None

    def show(self, names, key, rect, ox, oy):
        self.names, self.key, self.rect = names, key, dict(rect)
        geom = f"{max(1, rect['width'])}x{max(1, rect['height'])}+{rect['x'] + ox}+{rect['y'] + oy}"
        if geom != self._geom:
            self.geometry(geom)
            self._geom = geom
        self.draw()

    def draw(self):
        c, r = self.cv, self.rect
        w, h = r["width"], r["height"]
        c.delete("all")
        draw_display_art(c, display_kind(self.key), display_side(self.key), 0, 0, w, h)
        sel = self.key == self.ed.selected
        color = self.ed.color(self.names[0])
        c.create_rectangle(1, 1, w - 2, h - 2, outline="white" if sel else color, width=4 if sel else 3)
        fs = max(8, min(14, int(min(w, h) / 22)))
        title = self.key if len(self.names) == 1 else f"{self.key}  +{len(self.names) - 1}"
        for txt, yy, anchor in ((title, 6, "n"), (f"{w}×{h}  @ {r['x']}, {r['y']}", h - 6, "s")):
            t = c.create_text(w / 2, yy, text=txt, anchor=anchor, fill="white", font=("Segoe UI", fs, "bold"),
                              width=max(30, w - 10), justify="center")
            x0, y0, x1, y1 = c.bbox(t)
            c.tag_lower(c.create_rectangle(x0 - 4, y0 - 2, x1 + 4, y1 + 2, fill="#111214", outline=color), t)
        g = self.GRIP
        c.create_polygon(w - 3, h - g, w - 3, h - 3, w - g, h - 3, fill="white", outline="black")

    def _corner(self, x, y):
        return x >= self.rect["width"] - self.GRIP - 4 and y >= self.rect["height"] - self.GRIP - 4

    def on_motion(self, e):
        self.cv.configure(cursor="size_nw_se" if self._corner(e.x, e.y) else "fleur")

    def on_press(self, e):
        self.focus_force()
        ed = self.ed
        if ed.selected not in self.names:
            ed.select(self.key)
        key = ed.selected
        others = [] if (e.state & 0x0004) else [n for n in self.names if n != key]   # Ctrl = only this one
        ed.overlay_drag = {"key": key, "others": others, "orig": dict(ed.get_rect(key)),
                           "sx": e.x_root, "sy": e.y_root, "resize": self._corner(e.x, e.y)}

    def on_drag(self, e):
        d = self.ed.overlay_drag
        if not d:
            return
        dx, dy = e.x_root - d["sx"], e.y_root - d["sy"]      # 1 screen pixel = 1 DCS pixel
        o = d["orig"]
        r = dict(o)
        if d["resize"]:
            wv, hv = max(20, o["width"] + dx), max(20, o["height"] + dy)
            if e.state & 0x0001:      # Shift: keep square
                wv = hv = max(wv, hv)
            r["width"], r["height"] = wv, hv
        else:
            r["x"], r["y"] = o["x"] + dx, o["y"] + dy
        for n in [d["key"]] + d["others"]:
            self.ed.set_rect(n, r, live=True)
        self.ed.canvas.redraw()

    def on_release(self, e):
        d = self.ed.overlay_drag
        self.ed.overlay_drag = None
        if d and self.ed.get_rect(d["key"]) != d["orig"]:
            for n in [d["key"]] + d["others"]:
                self.ed.commit_move(n, d["orig"])
            self.ed.dirty = True
            self.ed.refresh_all()
        else:
            self.ed.refresh_overlays()


class LayoutCanvas(tk.Canvas):
    HANDLE = 9

    def __init__(self, master, ed):
        super().__init__(master, bg="#1b1c21", highlightthickness=0, cursor="arrow")
        self.ed = ed
        self.scale = 1.0
        self.ox = self.oy = 0
        self.hits = []
        self.drag = None
        self.bind("<Configure>", lambda e: self.redraw())
        self.bind("<ButtonPress-1>", self.on_press)
        self.bind("<B1-Motion>", self.on_drag)
        self.bind("<ButtonRelease-1>", self.on_release)
        self.bind("<Motion>", self.on_motion)
        for k, d in (("Left", (-1, 0)), ("Right", (1, 0)), ("Up", (0, -1)), ("Down", (0, 1))):
            self.bind(f"<{k}>", lambda e, d=d: self.nudge(*d, 1))
            self.bind(f"<Shift-{k}>", lambda e, d=d: self.nudge(*d, 10))
        self.bind("<Delete>", lambda e: self.ed.disable_selected())

    # --- coordinate transforms
    def w2s(self, x, y):
        return self.ox + x * self.scale, self.oy + y * self.scale

    def s2w(self, sx, sy):
        return (sx - self.ox) / self.scale, (sy - self.oy) / self.scale

    def compute_view(self):
        ed = self.ed
        rects = list(ed.monitors) + [ed.cfg["center"]] + list(ed.profile()["exports"].values())
        if ed.cfg.get("ui"):
            rects.append(ed.cfg["ui"])
        minx = min(r["x"] for r in rects)
        miny = min(r["y"] for r in rects)
        maxx = max(r["x"] + r["width"] for r in rects)
        maxy = max(r["y"] + r["height"] for r in rects)
        W, H = self.winfo_width(), self.winfo_height()
        pad, top = 24, 30
        self.scale = max(0.01, min((W - 2 * pad) / max(1, maxx - minx), (H - pad - top) / max(1, maxy - miny)))
        self.ox = (W - (maxx - minx) * self.scale) / 2 - minx * self.scale
        self.oy = top + (H - top - pad - (maxy - miny) * self.scale) / 2 - miny * self.scale

    # --- drawing
    def redraw(self):
        self.delete("all")
        ed = self.ed
        if self.winfo_width() < 50 or ed.cfg is None:
            return
        self.compute_view()
        self.hits = []
        res = ed.dcs_resolution()
        # monitors
        for i, m in enumerate(ed.monitors):
            x0, y0 = self.w2s(m["x"], m["y"])
            x1, y1 = self.w2s(m["x"] + m["width"], m["y"] + m["height"])
            used = ed.monitor_included(m)
            self.create_rectangle(x0, y0, x1, y1, fill="#2a2d36" if used else "#202126",
                                  outline="#6c7486" if used else "#3a3d45", width=2)
            t = f"{i + 1}  {m.get('monitor', '')}  {m['width']}×{m['height']}  @ {m['x']},{m['y']}"
            if m.get("primary"):
                t = "★ " + t
            if not used:
                t += "  (not used by DCS)"
            self.create_text(x0 + 6, y1 - 4, text=t, anchor="sw", fill="#8f97a8", font=("Segoe UI", 8))
        # DCS window area
        if res:
            x0, y0 = self.w2s(0, 0)
            x1, y1 = self.w2s(res[0], res[1])
            self.create_rectangle(x0, y0, x1, y1, outline="#c9a227", dash=(5, 3))
            self.create_text(x0, y0 - 4, text=f"DCS window {res[0]}×{res[1]}", anchor="sw",
                             fill="#c9a227", font=("Segoe UI", 9))
        # main viewport + UI
        if CENTER_KEY not in ed.hidden:
            self._draw_rect(CENTER_KEY, ed.cfg["center"], "#4aa3ff", "Main view (Center)", filled=False)
        if ed.cfg.get("ui") and UI_KEY not in ed.hidden:
            self._draw_rect(UI_KEY, ed.cfg["ui"], "#62d26f", "UI", filled=False)
        # exports - boxes at exactly the same spot are drawn (and dragged) as one stack
        groups = {}
        for name, r in ed.profile()["exports"].items():
            if name in ed.hidden:
                continue
            groups.setdefault((r["x"], r["y"], r["width"], r["height"]), []).append(name)
        for names in groups.values():
            key = ed.selected if ed.selected in names else names[0]
            r = ed.profile()["exports"][key]
            self._draw_rect(key, r, ed.color(names[0]), None, filled=True, group=names)
        # keep the boxes on the real monitors in sync
        ed.refresh_overlays()

    def _draw_rect(self, key, r, color, text, filled, group=None):
        x0, y0 = self.w2s(r["x"], r["y"])
        x1, y1 = self.w2s(r["x"] + r["width"], r["y"] + r["height"])
        sel = (key == self.ed.selected)
        # picture of the DCS display this box exports
        draw_display_art(self, display_kind(key), display_side(key) if key not in (CENTER_KEY, UI_KEY) else None,
                         x0, y0, x1, y1)
        dashed = not filled and not sel
        self.create_rectangle(x0, y0, x1, y1, outline="white" if sel else color, width=3 if sel else 2,
                              dash=(6, 3) if dashed else ())
        fs = max(7, min(10, int((y1 - y0) / 9)))
        if group:
            text = key if len(group) == 1 else f"{key}  +{len(group) - 1} stacked"
        size = f"{r['width']}×{r['height']}  @ {r['x']}, {r['y']}"
        if x1 - x0 > 24 and y1 - y0 > fs * 2.2:
            cx = (x0 + x1) / 2
            # name banner at the top, size at the bottom, both with a dark backing for readability
            for txt, yy, anchor in ((text, y0 + 2, "n"), (size, y1 - 2, "s")):
                if txt is size and y1 - y0 < fs * 5:
                    continue
                t = self.create_text(cx, yy, text=txt, anchor=anchor, fill=color if not sel else "white",
                                     font=("Segoe UI", fs, "bold"), width=max(30, x1 - x0 - 6), justify="center")
                bx0, by0, bx1, by1 = self.bbox(t)
                bg = self.create_rectangle(bx0 - 3, by0 - 1, bx1 + 3, by1 + 1, fill="#111214", outline="")
                self.tag_lower(bg, t)
        if group and len(group) > 1 and y1 - y0 > fs * 1.6 * (min(len(group), 9) + 5) and x1 - x0 > fs * 12:
            self.create_text((x0 + x1) / 2, (y0 + y1) / 2, text="\n".join(group[:8]) + ("\n…" if len(group) > 8 else ""),
                             fill="white", font=("Segoe UI", max(7, fs - 1)), justify="center",
                             width=max(30, x1 - x0 - 6))
        if sel:
            h = self.HANDLE
            self.create_rectangle(x1 - h, y1 - h, x1, y1, fill="white", outline="black")
        self.hits.append((key, x0, y0, x1, y1, group or [key]))

    # --- interaction
    def hit(self, sx, sy):
        sel = self.ed.selected
        # selected item first so it can be grabbed even when overlapped
        order = sorted(reversed(self.hits), key=lambda h: h[0] != sel)
        for key, x0, y0, x1, y1, group in order:
            if x0 - 2 <= sx <= x1 + 2 and y0 - 2 <= sy <= y1 + 2:
                corner = (sx >= x1 - self.HANDLE - 3 and sy >= y1 - self.HANDLE - 3 and key == sel)
                return key, corner, group
        return None, False, []

    def on_motion(self, e):
        key, corner, _ = self.hit(e.x, e.y)
        self.configure(cursor="size_nw_se" if corner else ("fleur" if key else "arrow"))

    def on_press(self, e):
        self.focus_set()
        key, corner, group = self.hit(e.x, e.y)
        if key != self.ed.selected:
            self.ed.select(key)
            key, corner, group = self.hit(e.x, e.y)
        if key:
            # Ctrl-drag pulls a single box out of a stack
            others = [] if (e.state & 0x0004) else [n for n in group if n != key]
            self.drag = {"key": key, "others": others, "mode": "resize" if corner else "move", "sx": e.x, "sy": e.y,
                         "orig": dict(self.ed.get_rect(key)), "scale": self.scale, "ox": self.ox, "oy": self.oy}

    def on_drag(self, e):
        d = self.drag
        if not d:
            return
        dx = (e.x - d["sx"]) / d["scale"]
        dy = (e.y - d["sy"]) / d["scale"]
        o = d["orig"]
        r = dict(o)
        if d["mode"] == "move":
            r["x"], r["y"] = o["x"] + dx, o["y"] + dy
        else:
            w, h = max(10, o["width"] + dx), max(10, o["height"] + dy)
            if e.state & 0x0001:  # Shift: keep square
                w = h = max(w, h)
            r["width"], r["height"] = max(10, w), max(10, h)
        r = luacfg.rect(r["x"], r["y"], r["width"], r["height"])
        self.ed.set_rect(d["key"], r, live=True)
        for n in d["others"]:
            self.ed.set_rect(n, r, live=True)
        # keep the view stable while dragging
        self.scale, self.ox, self.oy = d["scale"], d["ox"], d["oy"]
        self._redraw_fixed()

    def _redraw_fixed(self):
        s, ox, oy = self.scale, self.ox, self.oy
        cv = self.compute_view
        self.compute_view = lambda: None
        try:
            self.redraw()
        finally:
            self.compute_view = cv
        self.scale, self.ox, self.oy = s, ox, oy

    def on_release(self, e):
        if self.drag:
            key, orig, others = self.drag["key"], self.drag["orig"], self.drag["others"]
            self.drag = None
            if self.ed.get_rect(key) != orig:
                for n in [key] + others:
                    self.ed.commit_move(n, orig)
            self.redraw()

    def nudge(self, dx, dy, step):
        key = self.ed.selected
        if not key:
            return
        o = dict(self.ed.get_rect(key))
        r = dict(o, x=o["x"] + dx * step, y=o["y"] + dy * step)
        self.ed.set_rect(key, r)
        self.ed.commit_move(key, o)
        return "break"


class EditorTab(ttk.Frame):
    def __init__(self, master, app):
        super().__init__(master, padding=(8, 8, 8, 4))
        self.app = app
        self.cfg = luacfg.new_config()
        self.path = None
        self.dirty = False
        self.cur = 0
        self.selected = None
        self.monitors = []
        self.excluded = set()
        self.hidden = set()      # exports not drawn on the canvas (still in the config)
        self.expanded = {}       # exports panel: category -> open?
        self.overlays = {}       # live boxes on the real monitors: group key -> MonitorOverlay
        self.overlay_drag = None
        self.layout_source = tk.StringVar(value="Current Windows layout")
        self.use_table = tk.BooleanVar(value=False)
        self.raw_monitors = []
        self.link = tk.BooleanVar(value=app.settings["link_moves"])
        self._build()
        self.load_monitors()
        self.new_config(ask=False)

    # ------------------------------------------------------------- UI build
    def _build(self):
        tb = ttk.Frame(self)
        tb.pack(fill="x", pady=(0, 6))
        for txt, cmd in (("New", self.new_config), ("Open…", self.open_file), ("Save", self.save),
                         ("Save as…", self.save_as), ("Preview Lua", self.preview)):
            ttk.Button(tb, text=txt, command=cmd).pack(side="left", padx=(0, 4))
        ttk.Button(tb, text="Activate in DCS", command=self.activate).pack(side="left", padx=(8, 0))
        self.tools_mb = ttk.Menubutton(tb, text="Layout tools")
        self.tools_mb.pack(side="left", padx=(8, 0))
        ttk.Separator(tb, orient="vertical").pack(side="left", fill="y", padx=10)
        ttk.Label(tb, text="Monitor layout:").pack(side="left")
        self.src_cb = ttk.Combobox(tb, textvariable=self.layout_source, state="readonly", width=30)
        self.src_cb.pack(side="left", padx=4)
        self.src_cb.bind("<<ComboboxSelected>>", lambda e: self.load_monitors())
        ttk.Button(tb, text="↻", width=3, command=self.load_monitors).pack(side="left")
        self.live = tk.BooleanVar(value=False)
        ttk.Checkbutton(tb, text="Show on real monitors", variable=self.live, style="Live.TCheckbutton",
                        command=self.toggle_live).pack(side="left", padx=(10, 0))
        self.mon_frame = ttk.Frame(tb)
        self.mon_frame.pack(side="left", padx=8)

        body = ttk.PanedWindow(self, orient="horizontal")
        body.pack(fill="both", expand=True)

        # left: config + profiles
        left = ttk.Frame(body, padding=(0, 0, 6, 0))
        ff = ttk.LabelFrame(left, text="DCS monitor configs", padding=8)
        ff.pack(fill="x")
        lbf = ttk.Frame(ff)
        lbf.pack(fill="x")
        self.files_lb = tk.Listbox(lbf, height=7, exportselection=False, activestyle="none", font=("Segoe UI", 9))
        fsb = ttk.Scrollbar(lbf, orient="vertical", command=self.files_lb.yview)
        self.files_lb.configure(yscrollcommand=fsb.set)
        self.files_lb.pack(side="left", fill="x", expand=True)
        fsb.pack(side="right", fill="y")
        self.files_lb.bind("<<ListboxSelect>>", lambda e: self._file_selected())
        self.files_lb.bind("<Double-1>", lambda e: self.open_selected_file())
        self.files_info = ttk.Label(ff, text="", foreground="#666", wraplength=250, justify="left")
        self.files_info.pack(fill="x", pady=(2, 2))
        self.files_info.bind("<Configure>", lambda e: self.files_info.configure(wraplength=max(120, e.width - 4)))
        fb = ttk.Frame(ff)
        fb.pack(fill="x")
        for i, (txt, cmd) in enumerate((("Open", self.open_selected_file), ("Rename…", self.rename_selected_file),
                                        ("Delete", self.delete_selected_file),
                                        ("Set active", self.activate_selected_file))):
            ttk.Button(fb, text=txt, command=cmd).grid(row=0, column=i, sticky="ew", padx=(0, 2))
            fb.columnconfigure(i, weight=1)
        ttk.Label(ff, text="★ = active in DCS (options.lua)", foreground="#7a5a00").pack(anchor="w", pady=(3, 0))
        self.config_files = []

        cf = ttk.LabelFrame(left, text="Config", padding=8)
        cf = ttk.LabelFrame(left, text="Open config", padding=8)
        cf.pack(fill="x", pady=(8, 0))
        self.name_var = tk.StringVar()
        self.desc_var = tk.StringVar()
        ttk.Label(cf, text="Name").grid(row=0, column=0, sticky="w")
        ttk.Entry(cf, textvariable=self.name_var, width=24).grid(row=0, column=1, sticky="ew", pady=2)
        ttk.Label(cf, text="Description").grid(row=1, column=0, sticky="w")
        ttk.Entry(cf, textvariable=self.desc_var, width=24).grid(row=1, column=1, sticky="ew", pady=2)
        cf.columnconfigure(1, weight=1)
        self.name_var.trace_add("write", lambda *a: self._meta_changed())
        self.desc_var.trace_add("write", lambda *a: self._meta_changed())
        self.file_lbl = ttk.Label(cf, text="", foreground="#666", wraplength=250)
        self.file_lbl.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(4, 0))
        self.file_lbl.bind("<Configure>", lambda e: self.file_lbl.configure(wraplength=max(120, e.width - 4)))

        pf = ttk.LabelFrame(left, text="Modules", padding=8)
        pf.pack(fill="both", expand=True, pady=(8, 0))
        ttk.Label(pf, text="'Default' applies to every module\nthat has no entry of its own.",
                  foreground="#666").pack(anchor="w")
        self.prof_lb = tk.Listbox(pf, exportselection=False, height=5, activestyle="none")
        self.prof_lb.pack(fill="both", expand=True, pady=4)
        self.prof_lb.bind("<<ListboxSelect>>", lambda e: self._profile_selected())
        pb = ttk.Frame(pf)
        pb.pack(fill="x")
        ttk.Button(pb, text="Add module…", command=self.add_profile).pack(side="left")
        ttk.Button(pb, text="Edit…", command=self.edit_profile).pack(side="left", padx=4)
        ttk.Button(pb, text="Remove", command=self.remove_profile).pack(side="left")
        ttk.Button(pf, text="Remove all F-15E settings…",
                   command=lambda: self.remove_retired("F-15E")).pack(fill="x", pady=(4, 0))

        # layout tools live in a toolbar dropdown, so the left column has room for the lists
        tools = tk.Menu(self, tearoff=0)
        tools.add_command(label="Migrate to new monitor layout…", command=self.migrate)
        tools.add_command(label="Arrange exports on a monitor…", command=self.arrange)
        tools.add_command(label="Shift everything…", command=self.shift_all)
        tools.add_command(label="Main view = primary monitor", command=self.center_to_primary)
        tools.add_separator()
        tools.add_checkbutton(label="Moving a box also moves the same export in other modules "
                                    "(if they were at the same spot)", variable=self.link, command=self._save_prefs)
        tools.add_checkbutton(label="Separate UI viewport", variable=self._ui_var(), command=self.toggle_ui)
        self.tools_mb.configure(menu=tools)
        body.add(left, weight=0)

        # center: canvas
        mid = ttk.Frame(body)
        self.canvas = LayoutCanvas(mid, self)
        self.canvas.pack(fill="both", expand=True)
        hint = ttk.Label(mid, text="Drag to move · drag the white corner to resize (Shift = square) · "
                                   "boxes on the same spot move together (Ctrl-drag = only one) · "
                                   "arrows nudge 1px (Shift = 10px) · Del removes the export from this module",
                         foreground="#666", width=1)          # width=1: wraps instead of widening the window
        hint.pack(fill="x", pady=(4, 0))
        hint.bind("<Configure>", lambda e: hint.configure(wraplength=max(200, e.width - 4)))
        body.add(mid, weight=1)

        # right: exports + properties
        right = ttk.Frame(body, padding=(6, 0, 0, 0))
        ef = ttk.LabelFrame(right, text="Exports for this module", padding=6)
        ef.pack(fill="both", expand=True)
        self.exp_title = ttk.Label(ef, text="", font=("Segoe UI", 9, "bold"))
        self.exp_title.pack(anchor="w")
        self.exp_list = ScrollFrame(ef, height=300)
        self.exp_list.pack(fill="both", expand=True, pady=4)
        eb = ttk.Frame(ef)
        eb.pack(fill="x")
        ttk.Button(eb, text="+ Custom…", command=self.add_custom_export).pack(side="left")
        ttk.Button(eb, text="Copy all from module…", command=self.copy_from_profile).pack(side="left", padx=4)
        ttk.Button(ef, text="Find all exports in my DCS install…", command=self.scan_dcs).pack(fill="x", pady=(4, 0))
        self.scan_info = ttk.Label(ef, text="", foreground="#777", wraplength=330)
        self.scan_info.pack(anchor="w")
        self._update_scan_info()
        eb2 = ttk.Frame(ef)
        eb2.pack(fill="x", pady=(4, 0))
        ttk.Label(eb2, text="Show:").pack(side="left")
        ttk.Button(eb2, text="All", width=5, command=lambda: self.set_all_visible(True)).pack(side="left", padx=2)
        ttk.Button(eb2, text="None", width=6, command=lambda: self.set_all_visible(False)).pack(side="left")
        ttk.Button(eb2, text="Only selected", command=self.show_only_selected).pack(side="left", padx=2)

        sf = ttk.LabelFrame(right, text="Selected box", padding=8)
        sf.pack(fill="x", pady=(8, 0))
        self.sel_lbl = ttk.Label(sf, text="(nothing selected)", font=("Segoe UI", 9, "bold"))
        self.sel_lbl.grid(row=0, column=0, columnspan=4, sticky="w", pady=(0, 4))
        self.pvars = {k: tk.StringVar() for k in ("x", "y", "width", "height")}
        for i, (k, lbl) in enumerate((("x", "X"), ("y", "Y"), ("width", "W"), ("height", "H"))):
            ttk.Label(sf, text=lbl).grid(row=1 + i // 2, column=(i % 2) * 2, sticky="e", padx=(4, 2))
            sp = int_entry(sf, self.pvars[k])
            sp.grid(row=1 + i // 2, column=(i % 2) * 2 + 1, sticky="w", pady=2)
            for ev in ("<Return>", "<FocusOut>", "<<Increment>>", "<<Decrement>>"):
                sp.bind(ev, lambda e: self.after_idle(self._props_changed))
        btns = ttk.Frame(sf)
        btns.grid(row=4, column=0, columnspan=4, sticky="ew", pady=(6, 0))
        for i, (txt, cmd) in enumerate((("Fill monitor", self.fill_monitor), ("Make square", self.make_square),
                                        ("Center on monitor", self.center_on_monitor),
                                        ("Same in all modules", self.apply_all_profiles))):
            ttk.Button(btns, text=txt, command=cmd).grid(row=i // 2, column=i % 2, sticky="ew", padx=1, pady=1)
        btns.columnconfigure(0, weight=1)
        btns.columnconfigure(1, weight=1)
        body.add(right, weight=0)

        self.status = ttk.Label(self, text="", anchor="w", width=1)
        self.status.pack(fill="x", pady=(4, 0))
        self.status.bind("<Configure>", lambda e: self.status.configure(wraplength=max(200, e.width - 4)))

    def _ui_var(self):
        self.ui_var = tk.BooleanVar(value=False)
        return self.ui_var

    def _save_prefs(self):
        self.app.settings["link_moves"] = self.link.get()
        self.app.settings.save()

    # ------------------------------------------------------------- monitors
    def snapshots(self):
        return self.app.displays_tab.list_snapshots()

    def load_monitors(self):
        snaps = self.snapshots()
        values = ["Current Windows layout"] + [f"Saved: {s.get('note', '')}  ({s.get('created', '')})" for _, s in snaps]
        self.src_cb.configure(values=values)
        if self.layout_source.get() not in values:
            self.layout_source.set(values[0])
        idx = values.index(self.layout_source.get())
        raw = windisplay.get_displays() if idx == 0 else snaps[idx - 1][1]["displays"]
        self.raw_monitors = [dict(m, _key=self._mon_key(m)) for m in raw]
        self._rebuild_monitors()
        for w in self.mon_frame.winfo_children():
            w.destroy()
        ttk.Label(self.mon_frame, text="Used by DCS:").pack(side="left")
        for i, m in enumerate(self.raw_monitors):
            v = tk.BooleanVar(value=m["_key"] not in self.excluded)

            def toggle(m=m, v=v):
                self._change_origin(lambda: (self.excluded.discard if v.get() else self.excluded.add)(m["_key"]))
            ttk.Checkbutton(self.mon_frame, text=str(i + 1), variable=v, command=toggle).pack(side="left")
        ttk.Checkbutton(self.mon_frame, text="Displays table", variable=self.use_table,
                        command=self.toggle_table).pack(side="left", padx=(10, 0))
        self.refresh_all()

    @staticmethod
    def _mon_key(m):
        return m.get("_key") or (m.get("monitor_id") or m["device"], m["x"], m["y"])

    def origin_for(self, raw, use_table=None):
        """DCS (0,0) in Windows desktop coordinates. Without a displays table DCS uses the
        main display's top-left; with one it uses the top-left of all listed monitors."""
        use_table = self.use_table.get() if use_table is None else use_table
        used = [m for m in raw if self._mon_key(m) not in self.excluded] or raw
        if not use_table or not used:
            return 0, 0
        return min(m["x"] for m in used), min(m["y"] for m in used)

    def _rebuild_monitors(self):
        ox, oy = self.origin_for(self.raw_monitors)
        self.monitors = [dict(m, x=m["x"] - ox, y=m["y"] - oy) for m in self.raw_monitors]

    def _shift_all(self, dx, dy):
        if not dx and not dy:
            return
        for k in ("center", "ui"):
            if self.cfg.get(k):
                self.cfg[k] = dict(self.cfg[k], x=self.cfg[k]["x"] + dx, y=self.cfg[k]["y"] + dy)
        for p in self.cfg["profiles"]:
            for n, r in p["exports"].items():
                p["exports"][n] = dict(r, x=r["x"] + dx, y=r["y"] + dy)

    def _change_origin(self, change):
        """Apply a change that may move DCS's (0,0); keep every box on the same physical spot."""
        o1 = self.origin_for(self.raw_monitors)
        change()
        o2 = self.origin_for(self.raw_monitors)
        self._shift_all(o1[0] - o2[0], o1[1] - o2[1])
        if o1 != o2:
            self.dirty = True
        self._rebuild_monitors()
        self.refresh_all()

    def toggle_table(self):
        new = self.use_table.get()
        self.use_table.set(not new)
        self._change_origin(lambda: self.use_table.set(new))
        self.dirty = True
        self.update_status()

    def monitor_included(self, m):
        return self._mon_key(m) not in self.excluded

    def used_monitors(self):
        return [m for m in self.monitors if self.monitor_included(m)]

    def dcs_resolution(self):
        ms = self.used_monitors()
        if not ms:
            return None
        return (max(m["x"] + m["width"] for m in ms), max(m["y"] + m["height"] for m in ms))

    def primary(self):
        return next((m for m in self.monitors if m.get("primary")), self.monitors[0] if self.monitors else None)

    # ------------------------------------------------------------- model helpers
    def profile(self):
        return self.cfg["profiles"][self.cur]

    def all_names(self):
        names = []
        for p in self.cfg["profiles"]:
            for n in p["exports"]:
                if n not in names:
                    names.append(n)
        return names

    def color(self, name):
        names = sorted(set(self.all_names()) | set(luacfg.ALL_KNOWN_EXPORTS))
        return PALETTE[names.index(name) % len(PALETTE)] if name in names else PALETTE[0]

    def get_rect(self, key):
        if key == CENTER_KEY:
            return self.cfg["center"]
        if key == UI_KEY:
            return self.cfg["ui"]
        return self.profile()["exports"].get(key)

    def set_rect(self, key, r, live=False):
        r = luacfg.rect(r["x"], r["y"], r["width"], r["height"])
        if key == CENTER_KEY:
            self.cfg["center"] = r
        elif key == UI_KEY:
            self.cfg["ui"] = r
        else:
            self.profile()["exports"][key] = r
        self.dirty = True
        if self.selected == key:
            self._fill_props()
        if not live:
            self.canvas.redraw()
            self.update_status()

    def commit_move(self, key, orig):
        """After a move/resize: optionally carry the change to other modules."""
        if key in (CENTER_KEY, UI_KEY) or not self.link.get():
            self.update_status()
            return
        new = self.profile()["exports"][key]
        n = 0
        for i, p in enumerate(self.cfg["profiles"]):
            if i != self.cur and p["exports"].get(key) == orig:
                p["exports"][key] = dict(new)
                n += 1
        self.update_status(f"Also moved {key} in {n} other module(s)." if n else None)

    def default_rect(self, name):
        for p in self.cfg["profiles"]:
            if name in p["exports"]:
                return dict(p["exports"][name])
        others = [m for m in self.used_monitors() if not m.get("primary")] or self.used_monitors()
        m = others[0] if others else {"x": 0, "y": 0, "width": 1920, "height": 1080}
        if name == "F4E_Dscg_Tv":       # only needs to exist (1x1 px) for the F-4E DSCG screens to render
            return luacfg.rect(m["x"] + m["width"] - 1, m["y"] + m["height"] - 1, 1, 1)
        size = int(min(m["width"], m["height"]) / 2)
        k = len(self.profile()["exports"])
        cols = max(1, m["width"] // size)
        return luacfg.rect(m["x"] + (k % cols) * size, m["y"] + ((k // cols) % 2) * size, size, size)

    # ------------------------------------------------------------- refresh
    def refresh_all(self):
        if not hasattr(self, "prof_lb"):
            return
        self._refresh_profiles()
        self._refresh_exports()
        self._fill_props()
        self.canvas.redraw()
        self.update_status()

    def _refresh_profiles(self):
        self.prof_lb.delete(0, "end")
        for p in self.cfg["profiles"]:
            if not p["units"]:
                self.prof_lb.insert("end", f"Default (all other modules)  · {len(p['exports'])}")
            else:
                self.prof_lb.insert("end", f"{luacfg.units_label(p['units'])}  · {len(p['exports'])}")
        self.prof_lb.selection_clear(0, "end")
        self.prof_lb.selection_set(self.cur)

    def _refresh_exports(self):
        """Exports panel: categories per module; per export 'in config' + 'show' checkboxes and copy-from."""
        try:
            ypos = self.exp_list.canvas.yview()[0]
        except Exception:
            ypos = 0
        self.exp_list.clear()
        p = self.profile()
        self.exp_title.configure(text="Default (all other modules)" if not p["units"] else
                                 luacfg.units_label(p["units"]))
        inner = self.exp_list.inner

        # header
        hdr = tk.Frame(inner)
        hdr.pack(fill="x")
        hdr.columnconfigure(1, weight=1)
        ttk.Label(hdr, text="In config", foreground="#666").grid(row=0, column=1, sticky="w", padx=(22, 0))
        ttk.Label(hdr, text="Show", foreground="#666").grid(row=0, column=3, padx=4)
        ttk.Label(hdr, text="Copy", foreground="#666").grid(row=0, column=4)

        # main view row (always in the config, can only be hidden)
        self._export_row(inner, CENTER_KEY, p, in_cfg_fixed=True, label="Main view (Viewports.Center)")
        if self.cfg.get("ui"):
            self._export_row(inner, UI_KEY, p, in_cfg_fixed=True, label="UI viewport")

        # categories
        cats = []
        if p["exports"]:
            cats.append(("Set in this config", list(p["exports"]), "set"))
        groups = visible_groups(self.app.settings)
        own = [g for g in luacfg.MODULE_GROUPS if set(g[1]) & set(p["units"])]
        for g in own + [g for g in groups if g not in own]:
            cats.append((g[0], list(g[2]), "own" if g in own else "module"))
        known = set(luacfg.ALL_KNOWN_EXPORTS)
        custom = sorted(n for n in self.all_names() if n not in known)
        if custom:
            cats.append(("Other / custom names", custom, "custom"))

        group_units = {g[0]: g[1] for g in luacfg.MODULE_GROUPS}
        for title, names, kind in cats:
            key = (kind if kind == "set" else title)
            if key not in self.expanded:
                self.expanded[key] = kind in ("set", "own")
            open_ = self.expanded[key]
            n_set = sum(1 for n in names if n in p["exports"])
            head = tk.Frame(inner, cursor="hand2")
            head.pack(fill="x", pady=(6, 0))
            txt = f"{'▾' if open_ else '▸'}  {title}" + (f"   ({n_set}/{len(names)} set)" if kind != "set" else "")
            lbl = tk.Label(head, text=txt, anchor="w", font=("Segoe UI", 9, "bold"),
                           fg="#1f4e8c" if kind == "own" else "#333")
            lbl.pack(fill="x")
            for w in (head, lbl):
                w.bind("<Button-1>", lambda e, k=key: self._toggle_cat(k))
            if open_:
                ttk.Separator(inner).pack(fill="x")
                for n in names:
                    alias = luacfg.export_alias(group_units.get(title, []), n) if kind != "set" else None
                    self._export_row(inner, n, p, alias=alias)
        self.after_idle(lambda: self.exp_list.canvas.yview_moveto(ypos))

    def _export_row(self, inner, name, p, in_cfg_fixed=False, label=None, alias=None):
        fr = tk.Frame(inner)
        fr.pack(fill="x")
        fr.columnconfigure(1, weight=1)
        present = in_cfg_fixed or name in p["exports"]
        color = "#4aa3ff" if name == CENTER_KEY else "#62d26f" if name == UI_KEY else self.color(name)
        sw = tk.Label(fr, width=2, bg=color if present else "#d0d0d0", cursor="hand2")
        sw.grid(row=0, column=0, padx=(0, 4), pady=1)
        text = (label or name) + (f"  (or {alias})" if alias else "")
        if in_cfg_fixed:
            ttk.Label(fr, text="   " + text).grid(row=0, column=1, sticky="w")
        else:
            v = tk.BooleanVar(value=present)
            cell = ttk.Frame(fr)
            cell.grid(row=0, column=1, sticky="w")
            ttk.Checkbutton(cell, text=text, variable=v,
                            command=lambda: self.toggle_export(name, v.get())).pack(side="left")
            if present and name in self.foreign_exports(p):
                ttk.Label(cell, text="⚠ not an export of this aircraft", foreground="#c62828").pack(side="left", padx=4)
        if present:
            r = self.get_rect(name)
            sz = ttk.Label(fr, text=f"{r['width']}×{r['height']}", foreground="#777", cursor="hand2")
            sz.grid(row=0, column=2, padx=4)
            for w in (sw, sz):
                w.bind("<Button-1>", lambda e: self.show_and_select(name))
        sv = tk.BooleanVar(value=name not in self.hidden)
        ttk.Checkbutton(fr, variable=sv, command=lambda: self.set_visible(name, sv.get()),
                        state="normal" if present else "disabled").grid(row=0, column=3, padx=4)
        if name != CENTER_KEY:
            b = ttk.Button(fr, text="⧉", width=3)
            b.configure(command=lambda b=b: self.copy_menu(name, b))
            b.grid(row=0, column=4)
        else:
            ttk.Label(fr, text="", width=4).grid(row=0, column=4)

    @staticmethod
    def foreign_exports(p):
        """Exports in a module entry that are not known exports of that aircraft (e.g. Harrier MFDs in the
        F-15E entry). Empty for the Default entry and for aircraft the tool doesn't know."""
        known = luacfg.module_exports(p["units"]) if p["units"] else None
        if known is None:
            return []
        return [n for n in p["exports"] if n not in known]

    def _toggle_cat(self, key):
        self.expanded[key] = not self.expanded.get(key)
        self._refresh_exports()

    def set_visible(self, name, on):
        (self.hidden.discard if on else self.hidden.add)(name)
        if not on and self.selected == name:
            self.selected = None
            self._fill_props()
        self.canvas.redraw()

    def set_all_visible(self, on):
        if on:
            self.hidden.clear()
        else:
            self.hidden |= set(self.profile()["exports"]) | {CENTER_KEY, UI_KEY}
            self.selected = None
            self._fill_props()
        self._refresh_exports()
        self.canvas.redraw()

    def show_and_select(self, name):
        self.hidden.discard(name)
        self.select(name)
        self._refresh_exports()

    def copy_menu(self, name, widget):
        """Popup: copy position + size from another export (this module or another one)."""
        m = tk.Menu(self, tearoff=0)
        p = self.profile()

        def add(menu, src_name, r):
            menu.add_command(label=f"{src_name}    {r['width']}×{r['height']}  @ {r['x']}, {r['y']}",
                             command=lambda: self.copy_rect(name, r))
        m.add_command(label=f"Copy position and size to {name} from:", state="disabled")
        m.add_separator()
        add(m, "Main view", self.cfg["center"])
        for n, r in p["exports"].items():
            if n != name:
                add(m, n, r)
        for i, op in enumerate(self.cfg["profiles"]):
            if i == self.cur or not op["exports"]:
                continue
            sub = tk.Menu(m, tearoff=0)
            for n, r in op["exports"].items():
                add(sub, n, r)
            m.add_cascade(label=("Default" if not op["units"] else luacfg.units_label(op["units"])), menu=sub)
        try:
            m.tk_popup(widget.winfo_rootx(), widget.winfo_rooty() + widget.winfo_height())
        finally:
            m.grab_release()

    def copy_rect(self, name, r):
        if name == UI_KEY:
            orig = dict(self.cfg["ui"])
        elif name in self.profile()["exports"]:
            orig = dict(self.profile()["exports"][name])
        else:
            orig = None
            self.profile()["exports"][name] = dict(r)
        self.set_rect(name, r)
        if orig:
            self.commit_move(name, orig)
        self.hidden.discard(name)
        self.selected = name
        self.dirty = True
        self.refresh_all()

    def _fill_props(self):
        key = self.selected
        r = self.get_rect(key) if key else None
        if not r:
            self.sel_lbl.configure(text="(nothing selected)")
            for v in self.pvars.values():
                v.set("")
            return
        txt = {CENTER_KEY: "Main view (Viewports.Center)", UI_KEY: "UI viewport"}.get(key, key)
        if key not in (CENTER_KEY, UI_KEY):
            stack = [n for n, o in self.profile()["exports"].items() if o == r and n != key]
            if stack:
                txt += f"\n+ stacked with: {', '.join(stack)}\n(Ctrl-drag moves only this one)"
        self.sel_lbl.configure(text=txt, wraplength=260)
        for k, v in self.pvars.items():
            v.set(str(r[k]))

    def update_status(self, extra=None):
        res = self.dcs_resolution()
        msg = []
        if res:
            msg.append(f"DCS resolution for this layout: {res[0]} × {res[1]}  (non-fullscreen)")
        if any(m["x"] < 0 or m["y"] < 0 for m in self.used_monitors()):
            msg.append("⚠ a used monitor is left of / above the main display - tick 'Displays table' "
                       "(or make the main display the left-most/top-most in Windows)")
        elif self.use_table.get():
            msg.append("Displays table on: (0,0) = top-left of the used monitors")
        c = self.cfg["center"]
        hidden = [n for n, r in self.profile()["exports"].items() if overlap(r, c) > 0]
        if hidden:
            msg.append(f"⚠ overlaps main view: {', '.join(hidden)}")
        wrong = [(p, self.foreign_exports(p)) for p in self.cfg["profiles"]]
        wrong = [f"{luacfg.units_label(p['units']).split('  [')[0]}: {', '.join(n)}" for p, n in wrong if n]
        if wrong:
            msg.append("⚠ not an export of that aircraft - " + "; ".join(wrong))
        if extra:
            msg.append(extra)
        self.status.configure(text="   ·   ".join(msg))
        if self.path:
            where = folder_label(os.path.dirname(self.path))
            txt = f"{os.path.basename(self.path)}  ·  {where}"
        else:
            txt = "(not saved yet)"
        self.file_lbl.configure(text=txt + ("   ● unsaved changes" if self.dirty else ""))

    # ------------------------------------------------------------- selection / props
    def select(self, key):
        self.selected = key
        self._fill_props()
        self.canvas.redraw()

    def _props_changed(self):
        key = self.selected
        if not key or not self.get_rect(key):
            return
        try:
            vals = {k: int(float(v.get())) for k, v in self.pvars.items()}
        except ValueError:
            self._fill_props()
            return
        vals["width"] = max(1, vals["width"])
        vals["height"] = max(1, vals["height"])
        orig = dict(self.get_rect(key))
        if vals != orig:
            self.set_rect(key, vals)
            self.commit_move(key, orig)
            self._refresh_exports()

    def _meta_changed(self):
        if getattr(self, "_loading", False):
            return
        self.cfg["name"] = self.name_var.get()
        self.cfg["description"] = self.desc_var.get()
        self.dirty = True
        self.update_status()

    def _profile_selected(self):
        sel = self.prof_lb.curselection()
        if sel:
            self.cur = sel[0]
            if self.selected not in (CENTER_KEY, UI_KEY):
                self.selected = None
            self._refresh_exports()
            self._fill_props()
            self.canvas.redraw()
            self.update_status()

    # ------------------------------------------------------------- export toggles
    def toggle_export(self, name, on):
        p = self.profile()
        if on:
            p["exports"][name] = self.default_rect(name)
            self.selected = name
            self.hidden.discard(name)
        else:
            p["exports"].pop(name, None)
            if self.selected == name:
                self.selected = None
        self.dirty = True
        self.refresh_all()

    # ------------------------------------------------------------- live boxes on the real monitors
    def toggle_live(self):
        if self.live.get():
            if self.layout_source.get() != "Current Windows layout":
                messagebox.showinfo(APP_NAME, "'Show on real monitors' needs the monitor layout set to "
                                              "'Current Windows layout'.", parent=self)
                self.live.set(False)
                return
            self.update_status("Live: drag / resize the boxes directly on your monitors "
                               "(corner = resize, Shift = square, arrows = 1px, Esc = stop).")
        self.refresh_overlays()
        self.winfo_toplevel().lift()

    def stop_live(self):
        self.live.set(False)
        self.refresh_overlays()

    def desktop_origin(self):
        return self.origin_for(self.raw_monitors)

    def refresh_overlays(self):
        """Create / move / remove the live boxes so they match the visible exports of this module."""
        if not hasattr(self, "live"):
            return
        if self.live.get() and self.layout_source.get() != "Current Windows layout":
            self.live.set(False)      # positions only match reality for the current layout
        if not self.live.get():
            for ov in self.overlays.values():
                ov.destroy()
            self.overlays.clear()
            return
        groups = {}
        for name, r in self.profile()["exports"].items():
            if name not in self.hidden:
                groups.setdefault((r["x"], r["y"], r["width"], r["height"]), []).append(name)
        wanted = {}
        for names in groups.values():
            wanted[min(names)] = names
        dragging = self.overlay_drag
        if not dragging:      # don't create/destroy windows in the middle of a drag
            for k in list(self.overlays):
                if k not in wanted:
                    self.overlays.pop(k).destroy()
        ox, oy = self.desktop_origin()
        created = False
        for k, names in wanted.items():
            ov = self.overlays.get(k)
            if ov is None:
                if dragging:
                    continue
                ov = self.overlays[k] = MonitorOverlay(self, k)
                created = True
            key = self.selected if self.selected in names else k
            ov.show(names, key, self.profile()["exports"][key], ox, oy)
        if created:
            self.winfo_toplevel().lift()

    def show_only_selected(self):
        if not self.selected:
            messagebox.showinfo(APP_NAME, "Select a box first.", parent=self)
            return
        self.hidden = (set(self.profile()["exports"]) | {CENTER_KEY, UI_KEY}) - {self.selected}
        self._refresh_exports()
        self.canvas.redraw()

    def disable_selected(self):
        if self.selected and self.selected not in (CENTER_KEY, UI_KEY):
            self.toggle_export(self.selected, False)

    def add_custom_export(self):
        n = simpledialog.askstring(APP_NAME, "Export (viewport) name, e.g. RIGHT_MFCD or TEDAC:", parent=self)
        if n:
            n = re.sub(r"\W", "_", n.strip())
            self.toggle_export(n, True)

    def copy_from_profile(self):
        choices = [self.prof_lb.get(i) for i in range(self.prof_lb.size())]
        d = ChoiceDialog(self, "Copy exports", "Copy all export boxes from:", choices)
        if d.result is None or d.result == self.cur:
            return
        src = self.cfg["profiles"][d.result]["exports"]
        for n, r in src.items():
            self.profile()["exports"][n] = dict(r)
        self.dirty = True
        self.refresh_all()

    # ------------------------------------------------------------- profiles
    def add_profile(self):
        d = ModuleDialog(self, "Add module", [])
        if d.result:
            units, copy = d.result
            p = {"units": units, "exports": {}}
            if copy:
                p["exports"] = {n: dict(r) for n, r in self.profile()["exports"].items()}
            self.cfg["profiles"].append(p)
            self.cur = len(self.cfg["profiles"]) - 1
            if not copy:
                for n in luacfg.suggested_exports(units):
                    p["exports"][n] = self.default_rect(n)
            self.dirty = True
            self.refresh_all()

    def edit_profile(self):
        p = self.profile()
        if not p["units"]:
            messagebox.showinfo(APP_NAME, "The Default entry applies to all modules without their own entry.", parent=self)
            return
        d = ModuleDialog(self, "Edit module", p["units"], allow_copy=False)
        if d.result:
            p["units"] = d.result[0]
            self.dirty = True
            self.refresh_all()

    def remove_profile(self):
        p = self.profile()
        if not p["units"]:
            messagebox.showinfo(APP_NAME, "The Default entry can't be removed.", parent=self)
            return
        if messagebox.askyesno(APP_NAME, f"Remove {', '.join(p['units'])}?", parent=self):
            del self.cfg["profiles"][self.cur]
            self.cur = 0
            self.dirty = True
            self.refresh_all()

    # ------------------------------------------------------------- tools
    def _sel_rect_and_monitor(self):
        key = self.selected
        r = self.get_rect(key) if key else None
        if not r:
            messagebox.showinfo(APP_NAME, "Select a box first.", parent=self)
            return None, None, None
        m = monitor_of(r, self.used_monitors()) or self.primary()
        return key, r, m

    def fill_monitor(self):
        key, r, m = self._sel_rect_and_monitor()
        if key:
            self.set_rect(key, m)
            self.commit_move(key, r)

    def make_square(self):
        key, r, m = self._sel_rect_and_monitor()
        if key:
            s = min(r["width"], r["height"])
            self.set_rect(key, dict(r, width=s, height=s))
            self.commit_move(key, r)

    def center_on_monitor(self):
        key, r, m = self._sel_rect_and_monitor()
        if key:
            nx = m["x"] + (m["width"] - r["width"]) / 2
            ny = m["y"] + (m["height"] - r["height"]) / 2
            self.set_rect(key, dict(r, x=nx, y=ny))
            self.commit_move(key, r)

    def apply_all_profiles(self):
        key = self.selected
        if not key or key in (CENTER_KEY, UI_KEY):
            return
        r = self.get_rect(key)
        n = 0
        for p in self.cfg["profiles"]:
            if key in p["exports"]:
                p["exports"][key] = dict(r)
                n += 1
        self.dirty = True
        self.update_status(f"{key} set to this position in {n} module(s).")

    def center_to_primary(self):
        m = self.primary()
        if m:
            self.set_rect(CENTER_KEY, m)

    def toggle_ui(self):
        if self.ui_var.get():
            self.cfg["ui"] = dict(self.cfg["center"])
            self.selected = UI_KEY
        else:
            self.cfg["ui"] = None
            if self.selected == UI_KEY:
                self.selected = None
        self.dirty = True
        self.refresh_all()

    def shift_all(self):
        d = ShiftDialog(self)
        if not d.result:
            return
        dx, dy, inc_center = d.result
        for p in self.cfg["profiles"]:
            for n, r in p["exports"].items():
                p["exports"][n] = dict(r, x=r["x"] + dx, y=r["y"] + dy)
        if inc_center:
            for k in ("center", "ui"):
                if self.cfg.get(k):
                    self.cfg[k] = dict(self.cfg[k], x=self.cfg[k]["x"] + dx, y=self.cfg[k]["y"] + dy)
        self.dirty = True
        self.refresh_all()

    def arrange(self):
        d = ArrangeDialog(self)
        if not d.result:
            return
        m, names, cols, margin, square = d.result
        n = len(names)
        rows = -(-n // cols)
        cw = (m["width"] - margin * (cols + 1)) / cols
        ch = (m["height"] - margin * (rows + 1)) / rows
        for i, name in enumerate(names):
            c, rw = i % cols, i // cols
            x = m["x"] + margin + c * (cw + margin)
            y = m["y"] + margin + rw * (ch + margin)
            w, h = cw, ch
            if square:
                s = min(cw, ch)
                x += (cw - s) / 2
                y += (ch - s) / 2
                w = h = s
            orig = dict(self.profile()["exports"][name])
            self.profile()["exports"][name] = luacfg.rect(x, y, w, h)
            self.commit_move(name, orig)
        self.dirty = True
        self.refresh_all()

    def migrate(self):
        snaps = self.snapshots()
        if not snaps:
            messagebox.showinfo(APP_NAME, "There is no saved Windows layout yet.\n\n"
                                          "Save your layout on the 'Windows displays' tab BEFORE you swap the monitor; "
                                          "that saved layout is used as the 'old' layout here.\n\n"
                                          "Without it you can still use 'Shift everything…'.", parent=self)
            return
        d = MigrateDialog(self, snaps)
        if not d.result:
            return
        raw_pairs, scale = d.result  # list of (old_monitor, new_monitor) in Windows coordinates
        # convert both layouts to DCS coordinates (they differ when a displays table is used)
        olds = [o for o, _ in raw_pairs]
        news = [n for _, n in raw_pairs if n]
        if self.use_table.get():
            oo = (min(m["x"] for m in olds), min(m["y"] for m in olds))
            no = self.origin_for(windisplay.get_displays())
        else:
            oo = no = (0, 0)
        pairs = [(dict(o, x=o["x"] - oo[0], y=o["y"] - oo[1]),
                  dict(n, x=n["x"] - no[0], y=n["y"] - no[1]) if n else None) for o, n in raw_pairs]
        del news

        def tr(r):
            best = None
            for om, nm in pairs:
                a = overlap(r, om)
                if nm and a > 0 and (best is None or a > best[0]):
                    best = (a, om, nm)
            if not best:
                return r
            _, om, nm = best
            if all(r[k] == om[k] for k in ("x", "y", "width", "height")):
                return luacfg.rect(nm["x"], nm["y"], nm["width"], nm["height"])
            sx = nm["width"] / om["width"] if scale else 1
            sy = nm["height"] / om["height"] if scale else 1
            if scale:
                sx = sy = min(sx, sy)  # keep MFDs square
            return luacfg.rect(nm["x"] + (r["x"] - om["x"]) * sx, nm["y"] + (r["y"] - om["y"]) * sy,
                               r["width"] * sx, r["height"] * sy)

        self.cfg["center"] = tr(self.cfg["center"])
        if self.cfg.get("ui"):
            self.cfg["ui"] = tr(self.cfg["ui"])
        for p in self.cfg["profiles"]:
            for n in list(p["exports"]):
                p["exports"][n] = tr(p["exports"][n])
        self.layout_source.set("Current Windows layout")
        self.dirty = True
        self.load_monitors()
        self.update_status("Migrated. Check the boxes, then Save and Activate in DCS.")

    # ------------------------------------------------------------- list of DCS monitor configs
    def refresh_config_files(self):
        if not hasattr(self, "files_lb"):
            return
        prev = self._selected_file()
        try:
            self.config_files = list_monitor_configs(self.app.settings)
        except OSError:
            self.config_files = []
        multi = len({c["folder"] for c in self.config_files}) > 1
        lb = self.files_lb
        lb.delete(0, "end")
        for i, c in enumerate(self.config_files):
            is_open = self.path and os.path.normcase(c["path"]) == os.path.normcase(self.path)
            txt = ("★ " if c["active"] else "    ") + c["stem"]
            if multi:
                txt += "   · " + ("Saved Games" if c["folder_label"].startswith("Saved") else "install")
            if is_open:
                txt += "   (open)"
            dup = name_conflicts(c["path"], c["name"], self.config_files)
            c["conflicts"] = dup
            if dup:
                txt += "   ⚠ same name"
            lb.insert("end", txt)
            if c["active"]:
                lb.itemconfig(i, background="#fff1b8", foreground="#c62828" if dup else "#5c4300",
                              selectbackground="#c99a00")
            elif dup:
                lb.itemconfig(i, foreground="#c62828")
            elif is_open:
                lb.itemconfig(i, foreground="#1f4e8c")
            if prev and c["path"] == prev["path"]:
                lb.selection_set(i)
                lb.see(i)
        if not self.config_files:
            lb.insert("end", "    (no MonitorSetup files found)")
            lb.itemconfig(0, foreground="#999")
        self._file_selected()

    def _selected_file(self):
        sel = self.files_lb.curselection() if hasattr(self, "files_lb") else ()
        if sel and sel[0] < len(self.config_files):
            return self.config_files[sel[0]]
        return None

    def _file_selected(self):
        c = self._selected_file()
        if not c:
            active = active_monitor_setup(self.app.settings)
            self.files_info.configure(text=f"options.lua uses: '{active}'" if active else "")
            return
        lines = [(f"Name in DCS: '{c['name']}'" if c["name"] else "Name in DCS: (none)")
                 + f"  ·  {c['folder_label']}"]
        if c["active"]:
            lines.insert(0, "★ Active in DCS (options.lua)")
        if c.get("conflicts"):
            lines.append("⚠ " + ", ".join(x["file"] for x in c["conflicts"]) + " has the same name in DCS. "
                         "DCS keeps only one of them and may fall back to 1 screen. Use Rename… to fix.")
        self.files_info.configure(text="\n".join(lines),
                                  foreground="#c62828" if c.get("conflicts") else "#666")

    def open_selected_file(self):
        c = self._selected_file()
        if c:
            self.open_file(c["path"])

    def rename_selected_file(self):
        c = self._selected_file()
        if not c:
            messagebox.showinfo(APP_NAME, "Select a config in the list first.", parent=self)
            return
        d = RenameConfigDialog(self, c)
        if not d.result:
            return
        new_stem, new_name, update_opt = d.result
        clash = name_conflicts(c["path"], new_name, self.config_files)
        if clash:
            messagebox.showerror(APP_NAME, f"'{new_name}' is already the DCS name of {clash[0]['file']}.\n\n"
                                           "Every monitor config needs its own name, otherwise DCS shows only one "
                                           "of them and may fall back to 1 screen. Choose another name.", parent=self)
            return
        old, new = c["path"], os.path.join(c["folder"], new_stem + ".lua")
        try:
            if os.path.normcase(old) != os.path.normcase(new):
                if os.path.exists(new):
                    raise ValueError(f"{os.path.basename(new)} already exists in this folder.")
                os.rename(old, new)
            elif old != new:                      # only the letter case changed
                os.rename(old, new + ".tmp")
                os.rename(new + ".tmp", new)
            if new_name and new_name != c["name"]:
                rename_config_name(new, new_name)
            if c["active"] and update_opt:
                self._set_active_in_options({"multiMonitorSetup": new_stem})
        except PermissionError:
            messagebox.showerror(APP_NAME, "Windows does not allow changing files in this folder without "
                                           "administrator rights.\nUse Settings > 'Run as administrator'.", parent=self)
            return
        except (OSError, ValueError) as e:
            messagebox.showerror(APP_NAME, f"Could not rename:\n{e}", parent=self)
            return
        if self.path and os.path.normcase(self.path) == os.path.normcase(old):
            self.path = new
            if new_name:
                self._loading = True
                self.name_var.set(new_name)
                self.cfg["name"] = new_name
                self._loading = False
        self.refresh_config_files()
        for i, x in enumerate(self.config_files):
            if os.path.normcase(x["path"]) == os.path.normcase(new):
                self.files_lb.selection_clear(0, "end")
                self.files_lb.selection_set(i)
        self._file_selected()
        self.update_status(f"Renamed to {os.path.basename(new)}.")

    def delete_selected_file(self):
        c = self._selected_file()
        if not c:
            messagebox.showinfo(APP_NAME, "Select a config in the list first.", parent=self)
            return
        msg = f"Delete this monitor config?\n\n{c['path']}\n\nA copy is kept in the backup folder (deleted_configs)."
        if c["active"]:
            msg += ("\n\n⚠ This is the config DCS uses right now (options.lua). Choose another one afterwards, "
                    "otherwise DCS falls back to its default single-screen setup.")
        if not messagebox.askyesno(APP_NAME, msg, icon="warning", parent=self):
            return
        try:
            keep = self.app.settings.backup_dir("deleted_configs")
            shutil.copy2(c["path"], os.path.join(keep, f"{c['stem']}_{now_stamp()}.lua"))
            os.remove(c["path"])
        except PermissionError:
            messagebox.showerror(APP_NAME, "Windows does not allow deleting files in this folder without "
                                           "administrator rights.\nUse Settings > 'Run as administrator'.", parent=self)
            return
        except OSError as e:
            messagebox.showerror(APP_NAME, f"Could not delete:\n{e}", parent=self)
            return
        if self.path and os.path.normcase(self.path) == os.path.normcase(c["path"]):
            self.path = None
            self.dirty = True
        self.refresh_config_files()
        self.update_status(f"Deleted {c['file']} (copy kept in the backup folder).")

    def activate_selected_file(self):
        c = self._selected_file()
        if not c:
            messagebox.showinfo(APP_NAME, "Select a config in the list first.", parent=self)
            return
        clash = name_conflicts(c["path"], c["name"], self.config_files)
        if clash:
            new_name = unique_name(c["stem"] if not name_conflicts(c["path"], c["stem"], self.config_files)
                                   else c["name"], c["path"], self.config_files)
            others = "\n".join(f"   {x['file']}" for x in clash)
            if not messagebox.askyesno(
                    APP_NAME, f"'{c['file']}' is called '{c['name']}' in DCS, but so is:\n{others}\n\n"
                              "DCS keeps only one of them: activating it works once, then DCS asks to restart "
                              f"and falls back to 1 screen.\n\nChange its name to '{new_name}' first?",
                    icon="warning", parent=self):
                return
            try:
                rename_config_name(c["path"], new_name)
            except PermissionError:
                messagebox.showerror(APP_NAME, "Windows does not allow changing files in this folder without "
                                               "administrator rights.\nUse Settings > 'Run as administrator'.",
                                     parent=self)
                return
            if self.path and os.path.normcase(self.path) == os.path.normcase(c["path"]):
                self._loading = True
                self.name_var.set(new_name)
                self.cfg["name"] = new_name
                self._loading = False
        if not messagebox.askyesno(APP_NAME, f"Make '{c['stem']}' the active monitor config in options.lua?\n\n"
                                             "Only the monitor setup is changed, not the resolution. To set the "
                                             "matching resolution too, open the config and click 'Activate in DCS'."
                                             "\n\nClose DCS first. A backup of options.lua is made.", parent=self):
            return
        try:
            self._set_active_in_options({"multiMonitorSetup": c["stem"]})
        except Exception as e:
            messagebox.showerror(APP_NAME, str(e), parent=self)
            return
        self.refresh_config_files()
        self.update_status(f"options.lua now uses '{c['stem']}'.")

    def _set_active_in_options(self, changes):
        opt = self.app.settings["options_lua"]
        if not opt or not os.path.isfile(opt):
            raise ValueError("options.lua location is not set (Settings tab).")
        bdir = self.app.settings.backup_dir("editor_autosave")
        shutil.copy2(opt, os.path.join(bdir, f"options_{now_stamp()}.lua"))
        write_graphics(opt, changes)

    # ------------------------------------------------------------- file ops
    def _confirm_discard(self):
        if not self.dirty:
            return True
        r = messagebox.askyesnocancel(APP_NAME, "Save changes to the current config first?", parent=self)
        if r is None:
            return False
        if r:
            return self.save()
        return True

    def set_config(self, cfg, path):
        self.cfg = cfg
        self.path = path
        self.cur = 0
        self.selected = None
        self.dirty = False
        self._loading = True
        self.name_var.set(cfg["name"])
        self.desc_var.set(cfg.get("description", ""))
        self._loading = False
        self.ui_var.set(bool(cfg.get("ui")))
        # a displays table in the file: use it, and only the monitors it lists
        self.use_table.set(bool(cfg.get("displays")))
        if cfg.get("displays"):
            listed = {(d["x"], d["y"], d["width"], d["height"]) for d in cfg["displays"]}
            hits = [m for m in self.raw_monitors if (m["x"], m["y"], m["width"], m["height"]) in listed]
            if hits:
                self.excluded = {m["_key"] for m in self.raw_monitors if m not in hits}
        self.load_monitors()
        self.refresh_config_files()

    def new_config(self, ask=True):
        if ask and not self._confirm_discard():
            return
        name = "MyMonitors"
        if ask:
            name = simpledialog.askstring(APP_NAME, "Name for the new config:", initialvalue="MyMonitors", parent=self)
            if not name:
                return
        m = self.primary()
        center = luacfg.rect(m["x"], m["y"], m["width"], m["height"]) if m else None
        cfg = luacfg.new_config(name, center)
        self.set_config(cfg, None)
        if ask:
            self.dirty = True
            self.update_status("New config. Tick exports on the right, add modules on the left.")

    def open_file(self, path=None):
        if not self._confirm_discard():
            return
        if not path:
            path = filedialog.askopenfilename(initialdir=self.app.settings["monitorsetup_dir"] or None,
                                              filetypes=[("DCS MonitorSetup", "*.lua"), ("All files", "*.*")],
                                              parent=self)
        if not path:
            return
        try:
            res = self.dcs_resolution()
            cfg, warnings = luacfg.parse_file(path, screen=res)
        except Exception as e:
            messagebox.showerror(APP_NAME, f"Could not read {path}:\n{e}", parent=self)
            return
        self.set_config(cfg, path)
        if warnings:
            messagebox.showwarning(APP_NAME, "Opened with warnings:\n\n" + "\n".join(warnings[:20]), parent=self)
        # offer to strip modules that are no longer supported
        for key in luacfg.RETIRED:
            profs, names = luacfg.retired_content(self.cfg, key)
            if (profs or names) and key not in (self.app.settings["dont_offer_retired"] or []):
                self.remove_retired(key, offer=True)

    # ------------------------------------------------------------- read exports from the DCS install
    def _update_scan_info(self):
        c = load_scan_cache()
        if c:
            n = sum(1 for m in c.get("modules", []) if m.get("exports"))
            self.scan_info.configure(text=f"Export names include your DCS install ({n} aircraft, scanned "
                                          f"{c.get('scanned', '?').replace('T', ' ')[:16]}).")
        else:
            self.scan_info.configure(text="The lists use a built-in catalog. Scan your DCS install to get "
                                          "every export your aircraft really have.")

    def scan_dcs(self):
        roots = install_roots(self.app.settings)
        sg = os.path.normcase(os.path.normpath(saved_games_dir()))
        if not any(not os.path.normcase(r).startswith(sg) for r in roots):      # no install folder found
            d = filedialog.askdirectory(title="Select your DCS World install folder (the one with Mods\\aircraft)",
                                        parent=self)
            if not d:
                return
            d = os.path.normpath(d)
            if not os.path.isdir(os.path.join(d, "Mods", "aircraft")):
                messagebox.showerror(APP_NAME, f"{d}\nhas no Mods\\aircraft folder. Pick the main DCS World "
                                               "folder (for example ...\\Eagle Dynamics\\DCS World).", parent=self)
                return
            self.app.settings["dcs_install_dir"] = d
            if self.app.settings.exists:
                self.app.settings.save()
            roots = install_roots(self.app.settings)
        ScanProgress(self, roots)

    def scan_finished(self, roots, modules):
        before = {g[0]: list(g[2]) for g in luacfg.MODULE_GROUPS}
        save_scan_cache(roots, modules)
        new = luacfg.apply_scan(modules)
        self._update_scan_info()
        self.refresh_all()
        ScanResultsDialog(self, roots, modules, new, before)

    def remove_retired(self, key, offer=False):
        """Remove everything of a retired module (e.g. the F-15E) from the open config."""
        profs, names = luacfg.retired_content(self.cfg, key)
        if not profs and not names:
            messagebox.showinfo(APP_NAME, f"This config has no {key} settings.", parent=self)
            return
        d = RetiredDialog(self, key, profs, names, offer)
        s = self.app.settings
        if d.dont_ask:
            s["dont_offer_retired"] = sorted(set(s["dont_offer_retired"] or []) | {key})
        if d.result:
            summary = luacfg.remove_retired(self.cfg, key)
            if d.result.get("hide"):
                s["hidden_modules"] = sorted(set(s["hidden_modules"] or []) | {key})
            self.cur = 0
            self.selected = None
            self.dirty = True
            self.refresh_all()
            parts = []
            if summary["profiles"]:
                parts.append(f"{summary['profiles']} module entry")
            if summary["exports"]:
                parts.append("exports " + ", ".join(summary["exports"]))
            self.update_status(f"Removed {key}: " + (" and ".join(parts) or "nothing") + ". Click Save to keep it.")
        if s.exists and (d.dont_ask or (d.result and d.result.get("hide"))):
            s.save()

    def lua_text(self):
        res = self.dcs_resolution()
        self.cfg["_resolution"] = f"{res[0]} x {res[1]}" if res else "?"
        used_raw = [m for m in self.raw_monitors if m["_key"] not in self.excluded]
        self.cfg["displays"] = [luacfg.rect(m["x"], m["y"], m["width"], m["height"]) for m in used_raw] \
            if self.use_table.get() and used_raw else None
        try:
            return luacfg.generate(self.cfg)
        finally:
            self.cfg.pop("_resolution", None)

    def save(self):
        if not self.path:
            return self.save_as()
        return self._write(self.path)

    def save_as(self):
        init = self.app.settings["monitorsetup_dir"] or None
        p = filedialog.asksaveasfilename(initialdir=init, initialfile=safe_name(self.cfg["name"]) + ".lua",
                                         defaultextension=".lua", filetypes=[("DCS MonitorSetup", "*.lua")], parent=self)
        if not p:
            return False
        return self._write(os.path.normpath(p))

    def _check_unique_name(self, path, for_activate=False):
        """Make sure no other monitor config uses the same DCS name. Returns False to cancel."""
        try:
            configs = list_monitor_configs(self.app.settings)
        except OSError:
            return True
        clash = name_conflicts(path, self.cfg["name"], configs)
        if not clash:
            return True
        stem = os.path.splitext(os.path.basename(path))[0]
        suggestion = unique_name(stem if not name_conflicts(path, stem, configs) else self.cfg["name"], path, configs)
        others = "\n".join(f"   {x['file']}  ({x['folder_label']})" for x in clash)
        msg = (f"This config is called '{self.cfg['name']}' in DCS, but so is:\n{others}\n\n"
               "DCS lists monitor configs by that name and keeps only one of them. Activating this one then "
               "works once, after which DCS says it must restart and falls back to 1 screen.\n\n"
               f"Change the name of this config to '{suggestion}'?")
        if for_activate:
            ok = messagebox.askyesno(APP_NAME, msg, icon="warning", parent=self)
            if not ok:
                return False
        else:
            ok = messagebox.askyesnocancel(APP_NAME, msg + "\n\nYes = change the name   No = save anyway",
                                           icon="warning", parent=self)
            if ok is None:
                return False
            if not ok:
                return True
        self._loading = True
        self.name_var.set(suggestion)
        self._loading = False
        self.cfg["name"] = suggestion
        if (self.cfg.get("description") or "") in ("", clash[0]["name"]):
            self.cfg["description"] = suggestion
            self.desc_var.set(suggestion)
        return True

    def _write(self, path):
        if not self._check_unique_name(path):
            return False
        text = self.lua_text()
        luacfg.parse(text)  # sanity check: we must be able to read our own output
        if os.path.exists(path):
            bdir = self.app.settings.backup_dir("editor_autosave")
            shutil.copy2(path, os.path.join(bdir, f"{os.path.splitext(os.path.basename(path))[0]}_{now_stamp()}.lua"))
        try:
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
        except PermissionError:
            if messagebox.askyesno(
                    APP_NAME, f"Windows does not allow writing to\n{os.path.dirname(path)}\nwithout administrator "
                              "rights (Program Files is protected).\n\nYes = choose another location (e.g. "
                              "Saved Games\\DCS\\Config\\MonitorSetup)\nNo = cancel\n\nTip: Settings > "
                              "'Run as administrator' lets you save into Program Files.", parent=self):
                return self.save_as()
            return False
        self.path = path
        self.dirty = False
        self.update_status(f"Saved {path} (previous version kept in the backup folder).")
        self.refresh_config_files()
        return True

    def preview(self):
        w = tk.Toplevel(self)
        w.transient(self.winfo_toplevel())   # stays above the always-on-top main window
        w.title("Generated Lua")
        w.geometry("760x700")
        t = tk.Text(w, font=("Consolas", 10), wrap="none")
        t.pack(fill="both", expand=True)
        t.insert("1.0", self.lua_text())
        bar = ttk.Frame(w, padding=6)
        bar.pack(fill="x")
        ttk.Button(bar, text="Copy to clipboard",
                   command=lambda: (w.clipboard_clear(), w.clipboard_append(t.get("1.0", "end-1c")))).pack(side="right")

    def activate(self):
        opt = self.app.settings["options_lua"]
        if not opt or not os.path.isfile(opt):
            messagebox.showerror(APP_NAME, "options.lua location is not set (Settings tab).", parent=self)
            return
        if self.dirty or not self.path:
            if not messagebox.askyesno(APP_NAME, "The config has to be saved first. Save now?", parent=self):
                return
            if not self.save():
                return
        # a duplicate DCS name makes DCS reset to 1 screen after its restart: fix it before activating
        if name_conflicts(self.path, self.cfg["name"], list_monitor_configs(self.app.settings)):
            if not self._check_unique_name(self.path, for_activate=True):
                return
            if not self._write(self.path):
                return
        dirs = [os.path.normcase(d) for d in monitor_setup_dirs(self.app.settings)]
        if os.path.normcase(os.path.dirname(self.path)) not in dirs:
            if not messagebox.askyesno(APP_NAME, f"This file is not in a DCS MonitorSetup folder:\n"
                                                 f"{os.path.dirname(self.path)}\n\n"
                                                 "DCS will not find it there. Continue anyway?", parent=self):
                return
        res = self.dcs_resolution()
        stem = os.path.splitext(os.path.basename(self.path))[0]
        old = read_graphics(opt)
        new = {"multiMonitorSetup": stem}
        if res:
            new["width"], new["height"] = res
        lines = [f"  {k}: {old.get(k, '?')}  →  {v}" for k, v in new.items()]
        lines.append(f"\nIn DCS (Options > System > Monitors) this config is listed as '{self.cfg['name']}'.")
        warn = "\n\nNote: fullscreen is ON - multi-monitor setups need it OFF (DCS Options > System)." \
            if old.get("fullScreen") is True else ""
        if not messagebox.askyesno(APP_NAME, "Update options.lua?\n\n" + "\n".join(lines) + warn +
                                   "\n\nA backup of options.lua is made first. Close DCS before doing this.",
                                   parent=self):
            return
        bdir = self.app.settings.backup_dir("editor_autosave")
        shutil.copy2(opt, os.path.join(bdir, f"options_{now_stamp()}.lua"))
        write_graphics(opt, new)
        self.update_status(f"options.lua updated: monitor setup '{stem}', resolution {res[0]}×{res[1]}." if res
                           else "options.lua updated.")
        self.refresh_config_files()


# ==========================================================================
# Editor dialogs
# ==========================================================================
class RenameConfigDialog(Dialog):
    def __init__(self, master, c):
        self.c = c
        super().__init__(master, f"Rename {c['file']}", ok_text="Rename")

    def body(self, f):
        c = self.c
        ttk.Label(f, text=f"Folder: {c['folder']}", foreground="#555").grid(row=0, column=0, columnspan=3, sticky="w")
        ttk.Label(f, text="File name").grid(row=1, column=0, sticky="w", pady=(10, 2))
        self.stem = tk.StringVar(value=c["stem"])
        e = ttk.Entry(f, textvariable=self.stem, width=40)
        e.grid(row=1, column=1, sticky="ew", pady=(10, 2))
        ttk.Label(f, text=".lua").grid(row=1, column=2, sticky="w", pady=(10, 2))
        e.focus_set()
        e.select_range(0, "end")
        ttk.Label(f, text="Name shown in DCS").grid(row=2, column=0, sticky="w", pady=2, padx=(0, 10))
        self.name = tk.StringVar(value=c["name"] or c["stem"])
        ttk.Entry(f, textvariable=self.name, width=40).grid(row=2, column=1, sticky="ew", pady=2)
        ttk.Label(f, text="DCS lists monitor configs by this name (Options > System > Monitors).",
                  foreground="#777").grid(row=3, column=1, columnspan=2, sticky="w")
        self.upd = tk.BooleanVar(value=True)
        if c["active"]:
            ttk.Checkbutton(f, text="This config is active: also update options.lua to the new name",
                            variable=self.upd).grid(row=4, column=0, columnspan=3, sticky="w", pady=(10, 0))
        f.columnconfigure(1, weight=1)

    def apply(self):
        stem = self.stem.get().strip()
        if stem.lower().endswith(".lua"):
            stem = stem[:-4]
        if not stem or re.search(r'[<>:"/\\|?*]', stem):
            raise ValueError('Enter a valid file name (not allowed: < > : " / \\ | ? *)')
        self.result = (stem, self.name.get().strip(), self.upd.get())
        return True


class ChoiceDialog(Dialog):
    def __init__(self, master, title, prompt, choices):
        self.prompt, self.choices = prompt, choices
        super().__init__(master, title)

    def body(self, f):
        ttk.Label(f, text=self.prompt).pack(anchor="w")
        self.v = tk.StringVar(value=self.choices[0] if self.choices else "")
        ttk.Combobox(f, textvariable=self.v, values=self.choices, state="readonly", width=50).pack(fill="x", pady=6)

    def apply(self):
        self.result = self.choices.index(self.v.get())
        return True


class ScanProgress(tk.Toplevel):
    """Scans the DCS aircraft folders in a background thread and shows progress."""

    def __init__(self, ed, roots):
        super().__init__(ed)
        self.ed, self.roots = ed, roots
        self.title("Reading exports from DCS")
        self.transient(ed.winfo_toplevel())
        self.resizable(False, False)
        f = ttk.Frame(self, padding=16)
        f.pack(fill="both", expand=True)
        ttk.Label(f, text="Reading the aircraft scripts in:", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        for r in roots:
            ttk.Label(f, text="   " + os.path.join(r, "Mods", "aircraft"), foreground="#555").pack(anchor="w")
        self.lbl = ttk.Label(f, text="Starting…", width=60)
        self.lbl.pack(anchor="w", pady=(10, 4))
        self.bar = ttk.Progressbar(f, length=440, mode="determinate")
        self.bar.pack(fill="x")
        ttk.Button(f, text="Cancel", command=self.cancel).pack(anchor="e", pady=(10, 0))
        self.protocol("WM_DELETE_WINDOW", self.cancel)
        self.state_ = {"i": 0, "n": 1, "name": "", "done": False, "result": None, "error": None}
        self._cancel = False
        threading.Thread(target=self._work, daemon=True).start()
        self.after(100, self._poll)
        self.grab_set()

    def _work(self):
        def prog(i, n, name):
            self.state_.update(i=i, n=max(1, n), name=name)
        try:
            self.state_["result"] = dcsscan.scan(self.roots, prog, lambda: self._cancel)
        except Exception as e:          # pragma: no cover - reported in the UI
            self.state_["error"] = e
        self.state_["done"] = True

    def _poll(self):
        s = self.state_
        self.bar.configure(maximum=s["n"], value=s["i"])
        self.lbl.configure(text=f"{s['i']} / {s['n']}   {s['name']}")
        if not s["done"]:
            self.after(100, self._poll)
            return
        self.grab_release()
        self.destroy()
        if s["error"]:
            messagebox.showerror(APP_NAME, f"Scanning failed:\n{s['error']}", parent=self.ed)
        elif not self._cancel:
            self.ed.scan_finished(self.roots, s["result"] or [])

    def cancel(self):
        self._cancel = True


class ScanResultsDialog(tk.Toplevel):
    def __init__(self, ed, roots, modules, new, before):
        super().__init__(ed)
        self.title("Exports found in your DCS install")
        self.transient(ed.winfo_toplevel())
        self.geometry("860x640")
        t = tk.Text(self, wrap="word", font=("Consolas", 10), relief="flat", padx=12, pady=10)
        sb = ttk.Scrollbar(self, orient="vertical", command=t.yview)
        t.configure(yscrollcommand=sb.set)
        bar = ttk.Frame(self, padding=8)
        bar.pack(side="bottom", fill="x")
        ttk.Button(bar, text="Close", command=self.destroy).pack(side="right")
        sb.pack(side="right", fill="y")
        t.pack(fill="both", expand=True)
        t.tag_configure("h", font=("Segoe UI", 11, "bold"), spacing1=10, spacing3=4)
        t.tag_configure("new", foreground="#1a7f37", font=("Consolas", 10, "bold"))
        t.tag_configure("dim", foreground="#777")
        with_exports = [m for m in modules if m["exports"]]
        t.insert("end", f"Read {len(modules)} aircraft folders; {len(with_exports)} have exportable screens.\n", "h")
        t.insert("end", "\n".join("   " + os.path.join(r, "Mods", "aircraft") for r in roots) + "\n", "dim")
        t.insert("end", "Everything below is now in the exports lists of the Config editor (and is remembered).\n")
        n_new = sum(len(v) for v in new.values())
        t.insert("end", f"\nNew export names that were not in the built-in list: {n_new}\n", "h")
        if not new:
            t.insert("end", "   none - the built-in list already had everything\n", "dim")
        for label, names in sorted(new.items()):
            t.insert("end", f"   {label}\n")
            for n in names:
                t.insert("end", f"      + {n}\n", "new")
        t.insert("end", "\nAll aircraft with exportable screens\n", "h")
        for m in sorted(with_exports, key=lambda m: m["label"].lower()):
            units = ", ".join(m["units"]) or "unit type not found"
            t.insert("end", f"   {m['label']}  [{units}]\n")
            t.insert("end", "      " + ", ".join(m["exports"]) + "\n", "dim")
        compiled = [m for m in modules if m["compiled"] and not m["exports"]]
        if compiled:
            t.insert("end", "\nCould not be read (the module ships compiled scripts)\n", "h")
            t.insert("end", "   " + ", ".join(m["label"] for m in compiled) + "\n", "dim")
        none = [m for m in modules if not m["exports"] and not m["compiled"]]
        if none:
            t.insert("end", "\nNo exportable screens found\n", "h")
            t.insert("end", "   " + ", ".join(m["label"] for m in none) + "\n", "dim")
        t.configure(state="disabled")


class RetiredDialog(Dialog):
    """Ask to remove a module that is no longer supported, showing exactly what goes."""

    def __init__(self, master, key, profiles, names, offer):
        self.key, self.profiles, self.names, self.offer = key, profiles, names, offer
        self.dont_ask = False
        super().__init__(master, f"Remove {key} settings", ok_text="Remove")

    def body(self, f):
        intro = (f"This config contains settings for the {self.key}, which is no longer supported."
                 if self.offer else f"Remove everything of the {self.key} from this config?")
        ttk.Label(f, text=intro, font=("Segoe UI", 10, "bold"), wraplength=520).pack(anchor="w")
        lines = []
        for p in self.profiles:
            lines.append(f"•  The module entry {', '.join(p['units'])} with "
                         f"{len(p['exports'])} export(s): {', '.join(p['exports']) or '-'}")
        if self.names:
            lines.append(f"•  {self.key}-only exports in other entries: {', '.join(self.names)}")
        lines.append("Shared exports such as LEFT_MFCD stay; other aircraft use them too.")
        ttk.Label(f, text="\n".join(lines), wraplength=520, justify="left").pack(anchor="w", pady=(8, 8))
        self.hide = tk.BooleanVar(value=True)
        ttk.Checkbutton(f, text=f"Also hide the {self.key} from the module lists in this tool",
                        variable=self.hide).pack(anchor="w")
        self.dont = tk.BooleanVar(value=False)
        if self.offer:
            ttk.Checkbutton(f, text="Keep it and don't ask me again (it can still be removed with the "
                                    f"'Remove all {self.key} settings' button)", variable=self.dont).pack(anchor="w")
        ttk.Label(f, text="Nothing is written until you click Save.", foreground="#777").pack(anchor="w", pady=(8, 0))
        self.protocol("WM_DELETE_WINDOW", self._cancel)

    def _cancel(self):
        self.dont_ask = self.dont.get()
        self.destroy()

    def destroy(self):
        if self.result is None and hasattr(self, "dont"):
            self.dont_ask = self.dont.get()
        super().destroy()

    def apply(self):
        if self.dont.get():          # "don't ask again" means keep it
            self.dont_ask = True
            return True
        self.result = {"hide": self.hide.get()}
        return True


class ModuleDialog(Dialog):
    def __init__(self, master, title, units, allow_copy=True):
        self.units, self.allow_copy = units, allow_copy
        super().__init__(master, title)

    def body(self, f):
        ttk.Label(f, text="Module (DCS unit type). Pick one or type the unit type name.\n"
                          "Several unit types sharing the same layout: separate with commas.").pack(anchor="w")
        # whole groups first (e.g. all F-14 variants), then individual unit types of multi-type groups
        groups = visible_groups(self.master.app.settings)
        self.labels = [luacfg.group_label(g) for g in groups]
        self.labels += sorted(luacfg.module_label(u) for g in groups if len(g[1]) > 1 for u in g[1])
        self.v = tk.StringVar(value=", ".join(self.units))
        cb = ttk.Combobox(f, textvariable=self.v, values=self.labels, width=75, height=30)
        cb.pack(fill="x", pady=6)
        cb.focus_set()
        self.copy = tk.BooleanVar(value=False)
        if self.allow_copy:
            ttk.Checkbutton(f, text="Start with a copy of the exports of the selected module "
                                    "(otherwise: suggested exports)", variable=self.copy).pack(anchor="w")
        ttk.Label(f, text="Tip: the unit type name is shown in the DCS mission editor / Lua logs, e.g. "
                          "AH-64D_BLK_II, F-15ESE, FA-18C_hornet.", foreground="#666", wraplength=480).pack(anchor="w", pady=(6, 0))

    def apply(self):
        txt = self.v.get().strip()
        units = []
        lbl2u = {luacfg.module_label(u): [u] for u in luacfg.MODULES}
        lbl2u.update({luacfg.group_label(g): list(g[1]) for g in luacfg.MODULE_GROUPS})
        if txt in lbl2u:
            units = lbl2u[txt]
        else:
            for part in txt.split(","):
                part = part.strip()
                m = re.search(r"\[(.+?)\]\s*$", part)
                if m:
                    part = m.group(1)
                if part:
                    units.append(part)
        if not units:
            raise ValueError("Enter a unit type")
        self.result = (units, self.copy.get())
        return True


class ShiftDialog(Dialog):
    def __init__(self, master):
        super().__init__(master, "Shift everything")

    def body(self, f):
        ttk.Label(f, text="Move every export box in every module by:\n"
                          "(example: main monitor went from 2560 to 3440 wide → X = 880)").grid(
            row=0, column=0, columnspan=4, sticky="w", pady=(0, 8))
        self.dx, self.dy = tk.StringVar(value="0"), tk.StringVar(value="0")
        ttk.Label(f, text="X").grid(row=1, column=0)
        int_entry(f, self.dx).grid(row=1, column=1, padx=4)
        ttk.Label(f, text="Y").grid(row=1, column=2)
        int_entry(f, self.dy).grid(row=1, column=3, padx=4)
        self.inc = tk.BooleanVar(value=False)
        ttk.Checkbutton(f, text="Also move the main view", variable=self.inc).grid(row=2, column=0, columnspan=4,
                                                                                  sticky="w", pady=(8, 0))

    def apply(self):
        self.result = (int(self.dx.get()), int(self.dy.get()), self.inc.get())
        return True


class ArrangeDialog(Dialog):
    def __init__(self, ed):
        self.ed = ed
        super().__init__(ed, "Arrange exports on a monitor")

    def body(self, f):
        ed = self.ed
        self.mons = ed.used_monitors()
        ml = [f"{i + 1}: {m.get('monitor', '')} {m['width']}×{m['height']}" + ("  (primary)" if m.get("primary") else "")
              for i, m in enumerate(self.mons)]
        self.mon = tk.StringVar(value=next((l for l, m in zip(ml, self.mons) if not m.get("primary")), ml[0] if ml else ""))
        self.ml = ml
        ttk.Label(f, text="Monitor").grid(row=0, column=0, sticky="w")
        cb = ttk.Combobox(f, textvariable=self.mon, values=ml, state="readonly", width=40)
        cb.grid(row=0, column=1, sticky="ew", pady=2)
        cb.bind("<<ComboboxSelected>>", lambda e: self._auto_cols())
        ttk.Label(f, text="Exports (in order)").grid(row=1, column=0, sticky="nw", pady=4)
        self.lb = tk.Listbox(f, selectmode="multiple", height=8, exportselection=False)
        self.names = list(ed.profile()["exports"])
        for n in self.names:
            self.lb.insert("end", n)
        self.lb.select_set(0, "end")
        self.lb.grid(row=1, column=1, sticky="ew", pady=4)
        self.lb.bind("<<ListboxSelect>>", lambda e: self._auto_cols())
        self.cols = tk.StringVar(value="1")
        self.margin = tk.StringVar(value="0")
        ttk.Label(f, text="Columns").grid(row=2, column=0, sticky="w")
        int_entry(f, self.cols).grid(row=2, column=1, sticky="w")
        ttk.Label(f, text="Gap (px)").grid(row=3, column=0, sticky="w")
        int_entry(f, self.margin).grid(row=3, column=1, sticky="w", pady=2)
        self.square = tk.BooleanVar(value=True)
        ttk.Checkbutton(f, text="Square boxes (MFDs are square)", variable=self.square).grid(row=4, column=1, sticky="w")
        ttk.Label(f, text="Tip: pilot and CPG MFDs that should sit on the same spot can be arranged in two passes.",
                  foreground="#666", wraplength=380).grid(row=5, column=0, columnspan=2, sticky="w", pady=(6, 0))
        self._auto_cols()

    def _monitor(self):
        return self.mons[self.ml.index(self.mon.get())] if self.mon.get() in self.ml else None

    def _auto_cols(self):
        m = self._monitor()
        n = max(1, len(self.lb.curselection()))
        if not m:
            return
        if m["height"] > m["width"]:
            cols = 1 if n <= 3 else 2
        else:
            cols = n if n <= 3 else -(-n // 2)
        self.cols.set(str(cols))

    def apply(self):
        m = self._monitor()
        names = [self.names[i] for i in self.lb.curselection()]
        if not m or not names:
            raise ValueError("Choose a monitor and at least one export")
        self.result = (m, names, max(1, int(self.cols.get())), max(0, int(self.margin.get())), self.square.get())
        return True


class MigrateDialog(Dialog):
    def __init__(self, ed, snaps):
        self.ed, self.snaps = ed, snaps
        super().__init__(ed, "Migrate to new monitor layout", ok_text="Migrate")

    def body(self, f):
        ttk.Label(f, text="Every box is moved to the same position on the monitor it was on. "
                          "A box that filled a whole monitor (like the main view) fills the new monitor.",
                  wraplength=640, justify="left").grid(row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(f, text="Old layout (saved before the swap)").grid(row=1, column=0, sticky="w", pady=(10, 2))
        self.names = [f"{s.get('note', '')}  ({s.get('created', '')})" for _, s in self.snaps]
        self.old = tk.StringVar(value=self.names[0])
        cb = ttk.Combobox(f, textvariable=self.old, values=self.names, state="readonly", width=60)
        cb.grid(row=1, column=1, sticky="ew", pady=(10, 2))
        cb.bind("<<ComboboxSelected>>", lambda e: self._build_map())
        ttk.Label(f, text="New layout: current Windows layout").grid(row=2, column=0, columnspan=2, sticky="w")
        self.map_frame = ttk.LabelFrame(f, text="Old monitor → new monitor", padding=8)
        self.map_frame.grid(row=3, column=0, columnspan=2, sticky="ew", pady=8)
        self.scale = tk.BooleanVar(value=False)
        ttk.Checkbutton(f, text="Scale boxes when a monitor's resolution changed "
                                "(off = keep pixel size, recommended for MFD screens)",
                        variable=self.scale).grid(row=4, column=0, columnspan=2, sticky="w")
        self.cur = windisplay.get_displays()
        self._build_map()

    def _build_map(self):
        for w in self.map_frame.winfo_children():
            w.destroy()
        snap = self.snaps[self.names.index(self.old.get())][1]
        self.olds = snap["displays"]
        mp = windisplay.auto_map(self.olds, self.cur)
        choices = ["(leave boxes where they are)"] + [windisplay.label(c) for c in self.cur]
        self.vars = []
        for i, o in enumerate(self.olds):
            ttk.Label(self.map_frame, text=windisplay.label(o)).grid(row=i, column=0, sticky="w", padx=(0, 8), pady=2)
            v = tk.StringVar(value=next((windisplay.label(c) for c in self.cur if c["device"] == mp.get(i)), choices[0]))
            ttk.Combobox(self.map_frame, textvariable=v, values=choices, state="readonly", width=60).grid(row=i, column=1)
            self.vars.append(v)

    def apply(self):
        l2c = {windisplay.label(c): c for c in self.cur}
        self.result = ([(o, l2c.get(v.get())) for o, v in zip(self.olds, self.vars)], self.scale.get())
        return True


# ==========================================================================
# App
# ==========================================================================
class App:
    def __init__(self):
        self.root = tk.Tk()
        self.root.title(APP_NAME)
        self._place_on_main_monitor()
        try:
            base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
            self.root.iconbitmap(default=os.path.join(base, "icon.ico"))
        except Exception:
            pass
        try:
            ttk.Style().theme_use("vista")
        except Exception:
            pass
        ttk.Style().configure("TNotebook.Tab", padding=(14, 6))
        ttk.Style().configure("Live.TCheckbutton", font=("Segoe UI", 9, "bold"))
        ttk.Style().configure("Bold.TCheckbutton", font=("Segoe UI", 9, "bold"))
        self.settings = Settings()
        cache = load_scan_cache()          # exports read earlier from the user's DCS install
        if cache:
            luacfg.apply_scan(cache.get("modules", []))
        self.set_always_on_top(True)          # always starts on top; the checkbox only changes this session
        if not self.settings.exists:
            # first start: use the standard locations until the user confirms them
            ms, opts = detect_candidates()
            self.settings["monitorsetup_dir"] = pick_default(default_monitorsetup_dir(), ms, os.path.isdir)
            self.settings["options_lua"] = pick_default(default_options_lua(), opts, os.path.isfile)
            self.settings["backup_dir"] = default_backup_dir()

        self._build_header()
        self.nb = ttk.Notebook(self.root)
        self.nb.pack(fill="both", expand=True, padx=6, pady=(0, 6))
        # creation order matters: backups/displays are used by the other tabs
        self.backups_tab = BackupsTab(self.nb, self)
        self.displays_tab = DisplaysTab(self.nb, self)
        self.editor_tab = EditorTab(self.nb, self)
        self.swap_tab = SwapTab(self.nb, self)
        self.settings_tab = SettingsTab(self.nb, self)
        self.nb.add(self.backups_tab, text="DCS backups")
        self.nb.add(self.editor_tab, text="Config editor")
        self.nb.add(self.displays_tab, text="Windows displays")
        self.nb.add(self.swap_tab, text="Monitor Swap")
        self.nb.add(self.settings_tab, text="Settings")
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self._updating = False
        if getattr(sys, "frozen", False):
            self._remove_old_version()
        if not self.settings.exists:
            self.root.after(200, lambda: FirstRunDialog(self))
        elif getattr(sys, "frozen", False) and self.settings["check_updates"] is not False:
            self.root.after(1500, self.check_for_updates)

    # ---- self-update ------------------------------------------------------
    def _remove_old_version(self, tries=10):
        if not updater.cleanup(sys.executable) and tries:     # the old program may still be closing
            self.root.after(1000, lambda: self._remove_old_version(tries - 1))

    def _in_background(self, work, done):
        """Run work() in a thread, then done(result, error) back on the Tk thread."""
        out = []

        def run():
            try:
                out.append((work(), None))
            except Exception as e:
                out.append((None, e))

        def poll():
            if out:
                done(*out[0])
            else:
                self.root.after(150, poll)
        threading.Thread(target=run, daemon=True).start()
        poll()

    def check_for_updates(self, manual=False, parent=None):
        """Offer a newer GitHub release. Silent at startup unless there is one."""
        if self._updating:
            return
        self._updating = True
        parent = parent or self.root

        def done(info, error):
            self._updating = False
            if error:
                if manual:
                    messagebox.showwarning(APP_NAME, f"Could not check for updates:\n{error}", parent=parent)
            elif info:
                self._offer_update(info, parent)
            elif manual:
                messagebox.showinfo(APP_NAME, f"You have the latest version ({updater.VERSION}).", parent=parent)
        self._in_background(updater.check, done)

    def _offer_update(self, info, parent):
        head = f"Version {info['version']} is available (you have {updater.VERSION}).\n\n"
        if not getattr(sys, "frozen", False):
            if messagebox.askyesno(APP_NAME, head + "You are running from source. Open the download page?",
                                   parent=parent):
                os.startfile(updater.PAGE_URL)
            return
        if not messagebox.askyesno(APP_NAME, head + "Download it and restart now?", parent=parent):
            return
        if not self.editor_tab._confirm_discard():
            return
        self._updating = True
        self.root.title(f"{APP_NAME} - downloading version {info['version']}...")

        def done(_, error):
            self._updating = False
            self.root.title(APP_NAME)
            if error:
                if messagebox.askyesno(APP_NAME, f"The update could not be installed:\n{error}\n\n"
                                                 "Open the download page instead?", parent=self.root):
                    os.startfile(updater.PAGE_URL)
                return
            updater.restart(sys.executable)
            self.root.destroy()
        self._in_background(lambda: updater.install(info, sys.executable), done)

    def _build_header(self):
        """Logo in the top-left corner and 'Always on top' top-right: the same on every tab."""
        header = ttk.Frame(self.root, padding=(12, 8, 12, 4))
        header.pack(fill="x")
        dpi = self.root.winfo_fpixels("1i") / 96.0
        h = 130 if dpi < 1.25 else 195 if dpi < 1.75 else 260
        here = os.path.dirname(os.path.abspath(__file__))
        name = f"header_logo_{h}.png"
        for path in (os.path.join(getattr(sys, "_MEIPASS", here), name), os.path.join(here, "logo", name)):
            if os.path.isfile(path):
                try:
                    self._logo_img = tk.PhotoImage(file=path)
                    ttk.Label(header, image=self._logo_img).pack(side="left")
                except tk.TclError:
                    pass
                break
        text = ttk.Frame(header)
        text.pack(side="left", padx=(16, 0), anchor="center")
        ttk.Label(text, text="DCS Monitor Tool", font=("Segoe UI", 22, "bold"), foreground="#1d2836").pack(anchor="w")
        ttk.Label(text, text="Back up, restore and build your DCS World multi-monitor setup",
                  font=("Segoe UI", 11), foreground="#555").pack(anchor="w")
        ttk.Label(text, text="MFD · TEDAC · ABRIS exports  ·  Windows display layouts  ·  Monitor swaps",
                  font=("Segoe UI", 9), foreground="#888").pack(anchor="w", pady=(2, 0))

        self.top_var = tk.BooleanVar(value=True)

        def _top():
            self.set_always_on_top(self.top_var.get())
        ttk.Checkbutton(header, text="Always on top", variable=self.top_var, command=_top).pack(
            side="right", anchor="n")

    def _place_on_main_monitor(self):
        """Open centred on the Windows main display (inside its work area, i.e. above the taskbar)."""
        from ctypes import wintypes
        area = wintypes.RECT()
        if not ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(area), 0):  # SPI_GETWORKAREA
            area.left, area.top = 0, 0
            area.right, area.bottom = ctypes.windll.user32.GetSystemMetrics(0), ctypes.windll.user32.GetSystemMetrics(1)
        aw, ah = area.right - area.left, area.bottom - area.top
        dpi = max(1.0, self.root.winfo_fpixels("1i") / 96.0)      # Windows display scaling (125 % = 1.25)
        w, h = min(int(1560 * dpi), int(aw * 0.96)), min(int(1060 * dpi), int(ah * 0.95))
        x, y = area.left + (aw - w) // 2, area.top + (ah - h) // 2
        self.root.geometry(f"{w}x{h}+{x}+{y}")
        self.root.minsize(min(int(1100 * dpi), w), min(int(680 * dpi), h))

    def set_always_on_top(self, on):
        self.root.attributes("-topmost", bool(on))

    def show_tab(self, tab):
        self.nb.select(tab)

    def on_settings_changed(self):
        self.backups_tab.refresh()
        self.displays_tab.refresh()
        self.swap_tab.refresh()
        self.editor_tab.load_monitors()
        self.editor_tab.refresh_config_files()

    def on_close(self):
        if self.editor_tab._confirm_discard():
            self.root.destroy()

    def run(self):
        self.root.mainloop()


def selftest(out):
    """Used to check a freshly built .exe: build the window, ask GitHub, write the result, exit."""
    result = {"version": updater.VERSION}
    try:
        app = App()
        app.root.update()
        result["window"] = True
        result["sha256"] = updater.hashlib.sha256(b"ok").hexdigest()[:8]
        result["update"] = updater.check()
        app.root.destroy()
    except Exception as e:
        result["error"] = repr(e)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(result, f)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "--selftest":
        selftest(sys.argv[2])
    else:
        App().run()
