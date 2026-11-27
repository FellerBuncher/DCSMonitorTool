"""
Reads the exportable displays straight from the installed DCS aircraft.

Every exportable screen in a module is declared in its Lua scripts as
    try_find_assigned_viewport("F4E_Rwr")
and every aircraft folder declares its DCS unit type(s) with
    make_flyable("F-4E-45MC", ...)
This module walks <DCS>/Mods/aircraft/* (install folder and Saved Games) and collects both.
Modules that ship compiled (binary) Lua can't be read this way; they are reported as such.
"""

import os
import re

CALL = b"try_find_assigned_viewport"
STR_RE = re.compile(rb"""["']([A-Za-z_][A-Za-z0-9_]*)["']""")
FLY_RE = re.compile(rb"""make_flyable\s*\(\s*["']([^"']+)["']""")
SKIP_DIRS = {"shapes", "textures", "liveries", "sounds", "sound", "images", "theme", "doc", "docs", "manuals",
             "bin", "kneeboard", "missions", "tracks", "campaigns", "input", "l10n", "i18n"}


def aircraft_dirs(roots):
    """All <root>/Mods/aircraft/<module> folders."""
    out = []
    for root in roots:
        base = os.path.join(root, "Mods", "aircraft")
        if not os.path.isdir(base):
            continue
        for name in sorted(os.listdir(base), key=str.lower):
            p = os.path.join(base, name)
            if os.path.isdir(p):
                out.append(p)
    return out


def _calls_in(data):
    """Viewport names in one Lua file (ignores calls on commented-out lines)."""
    names = []
    for line in data.splitlines():
        i = line.find(CALL)
        if i < 0 or b"--" in line[:i]:
            continue
        j = line.find(b"(", i)
        k = line.find(b")", j)
        if j < 0:
            continue
        args = line[j + 1:k if k > 0 else None]
        names += [m.decode("ascii") for m in STR_RE.findall(args)]
    return names


def scan_module(folder):
    """Return {"folder", "label", "units", "exports", "compiled"} for one aircraft folder."""
    exports, units, compiled = [], [], 0
    for dirpath, dirnames, filenames in os.walk(folder):
        dirnames[:] = [d for d in dirnames if d.lower() not in SKIP_DIRS]
        for fn in filenames:
            if not fn.lower().endswith(".lua"):
                continue
            try:
                with open(os.path.join(dirpath, fn), "rb") as f:
                    data = f.read()
            except OSError:
                continue
            if data[:4] == b"\x1bLua" or data[:3] == b"\x1bLJ":    # compiled bytecode
                if CALL in data:
                    compiled += 1
                continue
            if CALL in data:
                for n in _calls_in(data):
                    if n not in exports:
                        exports.append(n)
            if b"make_flyable" in data:
                for u in FLY_RE.findall(data):
                    u = u.decode("utf-8", "replace")
                    if u not in units:
                        units.append(u)
    return {"folder": folder, "label": os.path.basename(folder), "units": units, "exports": exports,
            "compiled": compiled}


def scan(roots, progress=None, cancelled=None):
    """Scan all aircraft folders. progress(i, n, name) is called per folder."""
    dirs = aircraft_dirs(roots)
    out = []
    for i, d in enumerate(dirs):
        if cancelled and cancelled():
            break
        if progress:
            progress(i, len(dirs), os.path.basename(d))
        out.append(scan_module(d))
    if progress:
        progress(len(dirs), len(dirs), "")
    return out
