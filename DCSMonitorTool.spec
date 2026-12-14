# PyInstaller recipe for "DCS-Monitor-Tool.exe" (used by build_exe.bat).
# Everything the tool never uses is left out to keep the download small.
import glob

# HTTPS for the self-update goes through Windows (urlmon), so no OpenSSL; hashlib keeps its built-in SHA-256.
EXCLUDES = ["ssl", "_ssl", "_hashlib", "socket", "_socket", "select", "bz2", "_bz2", "lzma", "_lzma",
            "decimal", "_decimal", "unicodedata", "multiprocessing", "asyncio", "email", "http", "xml",
            "pyexpat", "unittest", "pydoc", "sqlite3", "PIL", "setuptools", "pip"]

a = Analysis(
    ["dcs_monitor_tool.py"],
    datas=[("icon.ico", ".")] + [(f, ".") for f in glob.glob("logo/header_logo_*.png")],
    excludes=EXCLUDES,
)


def unused(entry):
    """Tcl/Tk data for time zones and translated messages (file dialogs are Windows' own)."""
    name = entry[0].replace("\\", "/")
    return any(part in name for part in ("_tcl_data/tzdata/", "_tcl_data/msgs/", "_tk_data/msgs/",
                                          "_tk_data/images/"))


a.datas = [d for d in a.datas if not unused(d)]

exe = EXE(
    PYZ(a.pure), a.scripts, a.binaries, a.datas, [],
    name="DCS-Monitor-Tool",   # the self-update looks for this file name in a release
    icon="icon.ico",
    version="version_info.txt",
    console=False,
    upx=False,          # UPX-packed exes set off more virus scanners
)
