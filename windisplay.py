"""
Read and change the Windows monitor arrangement (Settings > System > Display).

Uses only the Win32 API through ctypes:
  * EnumDisplayDevicesW / EnumDisplaySettingsExW  - read the current layout
  * QueryDisplayConfig / DisplayConfigGetDeviceInfo - friendly monitor names
  * ChangeDisplaySettingsExW                       - apply a layout
"""

import ctypes
import json
import datetime
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)

ENUM_CURRENT_SETTINGS = -1
EDD_GET_DEVICE_INTERFACE_NAME = 0x1
DISPLAY_DEVICE_ATTACHED_TO_DESKTOP = 0x1
DISPLAY_DEVICE_PRIMARY_DEVICE = 0x4

DM_POSITION = 0x00000020
DM_DISPLAYORIENTATION = 0x00000080
DM_BITSPERPEL = 0x00040000
DM_PELSWIDTH = 0x00080000
DM_PELSHEIGHT = 0x00100000
DM_DISPLAYFREQUENCY = 0x00400000

CDS_UPDATEREGISTRY = 0x00000001
CDS_TEST = 0x00000002
CDS_SET_PRIMARY = 0x00000010
CDS_NORESET = 0x10000000

DISP_RESULTS = {
    0: "OK", 1: "restart required", -1: "failed", -2: "bad mode", -3: "registry write failed",
    -4: "bad flags", -5: "bad parameter", -6: "bad dual view",
}


class DISPLAY_DEVICEW(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("DeviceName", wintypes.WCHAR * 32),
                ("DeviceString", wintypes.WCHAR * 128), ("StateFlags", wintypes.DWORD),
                ("DeviceID", wintypes.WCHAR * 128), ("DeviceKey", wintypes.WCHAR * 128)]


class DEVMODEW(ctypes.Structure):
    _fields_ = [
        ("dmDeviceName", wintypes.WCHAR * 32),
        ("dmSpecVersion", wintypes.WORD), ("dmDriverVersion", wintypes.WORD),
        ("dmSize", wintypes.WORD), ("dmDriverExtra", wintypes.WORD), ("dmFields", wintypes.DWORD),
        ("dmPositionX", wintypes.LONG), ("dmPositionY", wintypes.LONG),
        ("dmDisplayOrientation", wintypes.DWORD), ("dmDisplayFixedOutput", wintypes.DWORD),
        ("dmColor", ctypes.c_short), ("dmDuplex", ctypes.c_short), ("dmYResolution", ctypes.c_short),
        ("dmTTOption", ctypes.c_short), ("dmCollate", ctypes.c_short),
        ("dmFormName", wintypes.WCHAR * 32), ("dmLogPixels", wintypes.WORD),
        ("dmBitsPerPel", wintypes.DWORD), ("dmPelsWidth", wintypes.DWORD), ("dmPelsHeight", wintypes.DWORD),
        ("dmDisplayFlags", wintypes.DWORD), ("dmDisplayFrequency", wintypes.DWORD),
        ("dmICMMethod", wintypes.DWORD), ("dmICMIntent", wintypes.DWORD), ("dmMediaType", wintypes.DWORD),
        ("dmDitherType", wintypes.DWORD), ("dmReserved1", wintypes.DWORD), ("dmReserved2", wintypes.DWORD),
        ("dmPanningWidth", wintypes.DWORD), ("dmPanningHeight", wintypes.DWORD)]


assert ctypes.sizeof(DEVMODEW) == 220, ctypes.sizeof(DEVMODEW)

user32.EnumDisplayDevicesW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(DISPLAY_DEVICEW), wintypes.DWORD]
user32.EnumDisplaySettingsExW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(DEVMODEW), wintypes.DWORD]
user32.ChangeDisplaySettingsExW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(DEVMODEW), wintypes.HWND, wintypes.DWORD, wintypes.LPVOID]
user32.ChangeDisplaySettingsExW.restype = wintypes.LONG


# ---- QueryDisplayConfig, only used for friendly monitor names ---------------
class LUID(ctypes.Structure):
    _fields_ = [("LowPart", wintypes.DWORD), ("HighPart", wintypes.LONG)]


class PATH_SOURCE(ctypes.Structure):
    _fields_ = [("adapterId", LUID), ("id", ctypes.c_uint32), ("modeInfoIdx", ctypes.c_uint32),
                ("statusFlags", ctypes.c_uint32)]


class PATH_TARGET(ctypes.Structure):
    _fields_ = [("adapterId", LUID), ("id", ctypes.c_uint32), ("modeInfoIdx", ctypes.c_uint32),
                ("outputTechnology", ctypes.c_uint32), ("rotation", ctypes.c_uint32),
                ("scaling", ctypes.c_uint32), ("refreshNum", ctypes.c_uint32), ("refreshDen", ctypes.c_uint32),
                ("scanLineOrdering", ctypes.c_uint32), ("targetAvailable", wintypes.BOOL),
                ("statusFlags", ctypes.c_uint32)]


class PATH_INFO(ctypes.Structure):
    _fields_ = [("sourceInfo", PATH_SOURCE), ("targetInfo", PATH_TARGET), ("flags", ctypes.c_uint32)]


class HEADER(ctypes.Structure):
    _fields_ = [("type", ctypes.c_uint32), ("size", ctypes.c_uint32), ("adapterId", LUID), ("id", ctypes.c_uint32)]


class SOURCE_NAME(ctypes.Structure):
    _fields_ = [("header", HEADER), ("viewGdiDeviceName", wintypes.WCHAR * 32)]


class TARGET_NAME(ctypes.Structure):
    _fields_ = [("header", HEADER), ("flags", ctypes.c_uint32), ("outputTechnology", ctypes.c_uint32),
                ("edidManufactureId", ctypes.c_uint16), ("edidProductCodeId", ctypes.c_uint16),
                ("connectorInstance", ctypes.c_uint32), ("monitorFriendlyDeviceName", wintypes.WCHAR * 64),
                ("monitorDevicePath", wintypes.WCHAR * 128)]


def _friendly_names():
    """Return {r'\\.\\DISPLAY1': (friendly name, device path)}; empty on any failure."""
    result = {}
    try:
        QDC_ONLY_ACTIVE_PATHS = 2
        n_paths, n_modes = ctypes.c_uint32(), ctypes.c_uint32()
        if user32.GetDisplayConfigBufferSizes(QDC_ONLY_ACTIVE_PATHS, ctypes.byref(n_paths), ctypes.byref(n_modes)):
            return result
        paths = (PATH_INFO * n_paths.value)()
        modes = ((ctypes.c_byte * 64) * n_modes.value)()
        if user32.QueryDisplayConfig(QDC_ONLY_ACTIVE_PATHS, ctypes.byref(n_paths), paths,
                                     ctypes.byref(n_modes), modes, None):
            return result
        for i in range(n_paths.value):
            p = paths[i]
            src = SOURCE_NAME()
            src.header.type, src.header.size = 1, ctypes.sizeof(SOURCE_NAME)
            src.header.adapterId, src.header.id = p.sourceInfo.adapterId, p.sourceInfo.id
            tgt = TARGET_NAME()
            tgt.header.type, tgt.header.size = 2, ctypes.sizeof(TARGET_NAME)
            tgt.header.adapterId, tgt.header.id = p.targetInfo.adapterId, p.targetInfo.id
            if user32.DisplayConfigGetDeviceInfo(ctypes.byref(src)) == 0 and \
               user32.DisplayConfigGetDeviceInfo(ctypes.byref(tgt)) == 0:
                result[src.viewGdiDeviceName] = (tgt.monitorFriendlyDeviceName, tgt.monitorDevicePath)
    except Exception:
        pass
    return result


def get_displays():
    """List the active displays, primary first."""
    names = _friendly_names()
    displays = []
    i = 0
    while True:
        dd = DISPLAY_DEVICEW()
        dd.cb = ctypes.sizeof(dd)
        if not user32.EnumDisplayDevicesW(None, i, ctypes.byref(dd), 0):
            break
        i += 1
        if not dd.StateFlags & DISPLAY_DEVICE_ATTACHED_TO_DESKTOP:
            continue
        dm = DEVMODEW()
        dm.dmSize = ctypes.sizeof(dm)
        if not user32.EnumDisplaySettingsExW(dd.DeviceName, ENUM_CURRENT_SETTINGS, ctypes.byref(dm), 0):
            continue
        mon = DISPLAY_DEVICEW()
        mon.cb = ctypes.sizeof(mon)
        mon_name, mon_id = "", ""
        if user32.EnumDisplayDevicesW(dd.DeviceName, 0, ctypes.byref(mon), EDD_GET_DEVICE_INTERFACE_NAME):
            mon_name, mon_id = mon.DeviceString, mon.DeviceID
        friendly, path = names.get(dd.DeviceName, ("", ""))
        displays.append({
            "device": dd.DeviceName,
            "adapter": dd.DeviceString,
            "monitor": friendly or mon_name or "Monitor",
            "monitor_id": path or mon_id,
            "x": dm.dmPositionX, "y": dm.dmPositionY,
            "width": dm.dmPelsWidth, "height": dm.dmPelsHeight,
            "frequency": dm.dmDisplayFrequency, "bpp": dm.dmBitsPerPel,
            "orientation": dm.dmDisplayOrientation,
            "primary": bool(dd.StateFlags & DISPLAY_DEVICE_PRIMARY_DEVICE),
        })
    displays.sort(key=lambda d: (not d["primary"], d["x"], d["y"]))
    return displays


def short_id(monitor_id):
    """Turn \\\\?\\DISPLAY#GSM5B7F#5&abc&0&UID4352#{...} into 'GSM5B7F' (manufacturer+product)."""
    parts = (monitor_id or "").split("#")
    return parts[1] if len(parts) > 2 else ""


def label(d):
    p = "  [PRIMARY]" if d.get("primary") else ""
    return f"{d['device'].replace(chr(92) * 2 + '.' + chr(92), '')}  {d['monitor']}  {d['width']}x{d['height']} @ ({d['x']},{d['y']}){p}"


def snapshot(note=""):
    return {"type": "windows_display_layout", "created": datetime.datetime.now().isoformat(timespec="seconds"),
            "note": note, "displays": get_displays()}


def save_snapshot(path, note=""):
    snap = snapshot(note)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(snap, f, indent=2)
    return snap


def load_snapshot(path):
    with open(path, "r", encoding="utf-8") as f:
        snap = json.load(f)
    if "displays" not in snap:
        raise ValueError("Not a display layout file")
    return snap


def auto_map(saved, current):
    """Map each saved display to a current device name (or None)."""
    mapping = {}
    used = set()

    def take(i, dev):
        mapping[i] = dev
        used.add(dev)

    for i, s in enumerate(saved):                       # exact monitor (same physical screen)
        for c in current:
            if c["device"] not in used and s.get("monitor_id") and s.get("monitor_id") == c.get("monitor_id"):
                take(i, c["device"])
                break
    for i, s in enumerate(saved):                       # same model
        if i in mapping:
            continue
        for c in current:
            if c["device"] not in used and short_id(s.get("monitor_id")) and \
               short_id(s.get("monitor_id")) == short_id(c.get("monitor_id")):
                take(i, c["device"])
                break
    for i, s in enumerate(saved):                       # was primary -> is primary (replaced main screen)
        if i in mapping or not s.get("primary"):
            continue
        for c in current:
            if c["device"] not in used and c.get("primary"):
                take(i, c["device"])
                break
    for i, s in enumerate(saved):                       # same GDI device name
        if i in mapping:
            continue
        for c in current:
            if c["device"] not in used and c["device"] == s["device"]:
                take(i, c["device"])
                break
    for i in range(len(saved)):
        mapping.setdefault(i, None)
    return mapping


def apply_layout(assignments, include_mode=False, test_only=False):
    """
    assignments: list of (device_name, saved_display_dict).
    Positions are applied; resolution/refresh/orientation only when include_mode.
    Returns (ok, message).
    """
    if not assignments:
        return False, "Nothing to apply"
    prim = [a for a in assignments if a[1].get("primary")]
    if len(prim) > 1:
        return False, "More than one display marked primary"
    # Windows requires the primary display at (0,0): normalise
    ox, oy = (prim[0][1]["x"], prim[0][1]["y"]) if prim else (0, 0)
    ordered = prim + [a for a in assignments if not a[1].get("primary")]
    errors = []
    for dev, s in ordered:
        dm = DEVMODEW()
        dm.dmSize = ctypes.sizeof(dm)
        if not user32.EnumDisplaySettingsExW(dev, ENUM_CURRENT_SETTINGS, ctypes.byref(dm), 0):
            errors.append(f"{dev}: not found")
            continue
        dm.dmPositionX = int(s["x"] - ox)
        dm.dmPositionY = int(s["y"] - oy)
        dm.dmFields = DM_POSITION
        if include_mode:
            dm.dmPelsWidth, dm.dmPelsHeight = int(s["width"]), int(s["height"])
            dm.dmFields |= DM_PELSWIDTH | DM_PELSHEIGHT
            if s.get("frequency"):
                dm.dmDisplayFrequency = int(s["frequency"])
                dm.dmFields |= DM_DISPLAYFREQUENCY
            if "orientation" in s:
                dm.dmDisplayOrientation = int(s["orientation"])
                dm.dmFields |= DM_DISPLAYORIENTATION
        flags = CDS_TEST if test_only else (CDS_UPDATEREGISTRY | CDS_NORESET)
        if s.get("primary") and not test_only:
            flags |= CDS_SET_PRIMARY
        r = user32.ChangeDisplaySettingsExW(dev, ctypes.byref(dm), None, flags, None)
        if r != 0:
            errors.append(f"{dev}: {DISP_RESULTS.get(r, r)}")
    if test_only:
        return (not errors), ("\n".join(errors) or "Test OK")
    r = user32.ChangeDisplaySettingsExW(None, None, None, 0, None)
    if r != 0:
        errors.append(f"apply: {DISP_RESULTS.get(r, r)}")
    return (not errors), ("\n".join(errors) or "Layout applied")
