"""
Self-update from the GitHub releases of this project.

Downloads go through Windows' own urlmon (ctypes), so Windows handles HTTPS and the .exe
does not have to carry OpenSSL.
"""

import ctypes
import hashlib
import json
import os
import re
import subprocess
import tempfile

VERSION = "1.1.0"
REPO = "FellerBuncher/DCSMonitorTool"
ASSET = "DCS-Monitor-Tool.exe"           # the bare .exe attached to every release
API_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
PAGE_URL = f"https://github.com/{REPO}/releases/latest"
DOWNLOAD_PREFIX = f"https://github.com/{REPO}/releases/download/"


def parse_version(text):
    """'v1.2.3' -> (1, 2, 3). Anything that isn't a version gives ()."""
    m = re.fullmatch(r"v?(\d+(?:\.\d+)*)", (text or "").strip())
    return tuple(int(x) for x in m.group(1).split(".")) if m else ()


def download(url, path):
    ctypes.windll.wininet.DeleteUrlCacheEntryW(url)        # never answer from the Windows cache
    hr = ctypes.windll.urlmon.URLDownloadToFileW(None, url, path, 0, None)
    if hr:
        raise OSError(f"Download failed (error 0x{hr & 0xFFFFFFFF:08X}): {url}")


def newer_release(release, current=VERSION):
    """What to install from a GitHub release description, or None if it isn't newer."""
    version = parse_version(release.get("tag_name"))
    if not version or version <= parse_version(current) or release.get("draft") or release.get("prerelease"):
        return None
    for a in release.get("assets", []):
        url, digest = a.get("browser_download_url", ""), a.get("digest") or ""
        if a.get("name") == ASSET and url.startswith(DOWNLOAD_PREFIX) and digest.startswith("sha256:"):
            return {"version": ".".join(map(str, version)), "url": url, "size": a.get("size"),
                    "sha256": digest[7:].lower()}
    return None


def check():
    """Ask GitHub for the latest release. Returns newer_release()'s result; raises OSError/ValueError."""
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "release.json")
        download(API_URL, path)
        with open(path, "r", encoding="utf-8") as f:
            return newer_release(json.load(f))


def install(info, exe):
    """Download the new .exe, verify it and put it where exe is. The old one stays as exe + '.old'
    until the next start (Windows lets a running .exe be renamed, not overwritten)."""
    new, old = exe + ".new", exe + ".old"
    with open(new, "wb"):                                  # fails early if the folder is read-only
        pass
    try:
        download(info["url"], new)
        with open(new, "rb") as f:
            data = f.read()
        if len(data) != info["size"] or hashlib.sha256(data).hexdigest() != info["sha256"]:
            raise OSError("The downloaded file does not match the release (checksum mismatch).")
        if os.path.exists(old):
            os.remove(old)
        os.rename(exe, old)
        try:
            os.rename(new, exe)
        except OSError:
            os.rename(old, exe)
            raise
    finally:
        if os.path.exists(new):
            os.remove(new)


def restart(exe):
    # without this a one-file PyInstaller exe would reuse the old program's unpack folder
    subprocess.Popen([exe], env=dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1"))


def cleanup(exe):
    """Remove the previous version after an update. False while it is still in use."""
    try:
        os.remove(exe + ".old")
    except FileNotFoundError:
        pass
    except OSError:
        return False
    return True
