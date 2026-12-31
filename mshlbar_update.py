"""Auto-update from this repository's GitHub releases.

Asks GitHub for the latest release, downloads MSHLbar_Setup_x.y.z.exe when it is newer,
checks its size and SHA-256 (GitHub publishes a digest for every release file) and runs it
silently. Works only while the repository is public: the app carries no key of its own."""

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

import mshlbar_core as core

# The number stays the same when the repository gets another name, so installed copies keep finding it.
API_URL = "https://api.github.com/repositories/1519473215/releases/latest"
DOWNLOAD_PREFIXES = tuple(f"https://github.com/MSHL-Program/{name}/releases/download/"
                          for name in ("maeshil-game", "MSHLbar"))
ASSET_RE = re.compile(r"^MSHLbar_Setup_(\d+\.\d+\.\d+)\.exe$")
CHECK_EVERY = 6 * 3600
FIRST_CHECK = 60
TIMEOUT = 20


def parse_version(text: str):
    m = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)", text or "")
    return tuple(int(x) for x in m.groups()) if m else None


def pick_update(release: dict, current: str):
    """{version, url, size, sha256} when the release holds a newer, usable installer, else None."""
    if not isinstance(release, dict) or release.get("draft") or release.get("prerelease"):
        return None
    for a in release.get("assets") or []:
        m = ASSET_RE.match(a.get("name") or "")
        url, digest = a.get("browser_download_url") or "", a.get("digest") or ""
        if not m or not url.startswith(DOWNLOAD_PREFIXES) or not re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
            continue
        new, now = parse_version(m.group(1)), parse_version(current)
        if new and now and new > now:
            return {"version": m.group(1), "url": url, "size": int(a.get("size") or 0), "sha256": digest[7:]}
    return None


def _open(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": "MSHLbar-updater",
                                               "Accept": "application/vnd.github+json"})
    return urllib.request.urlopen(req, timeout=TIMEOUT)


def check(current: str):
    """pick_update of the latest release. Raises OSError / ValueError when it cannot be asked."""
    with _open(API_URL) as r:
        return pick_update(json.loads(r.read().decode("utf-8")), current)


def download(info: dict):
    """The checked installer on disk. Raises OSError / ValueError when anything is off."""
    folder = Path(tempfile.gettempdir()) / "MSHLbar_update"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"MSHLbar_Setup_{info['version']}.exe"
    tmp = path.with_suffix(".part")
    h, size = hashlib.sha256(), 0
    try:
        with _open(info["url"]) as r, open(tmp, "wb") as f:
            while chunk := r.read(1 << 16):
                f.write(chunk)
                h.update(chunk)
                size += len(chunk)
        if size != info["size"] or h.hexdigest() != info["sha256"]:
            raise ValueError("받은 파일이 원본과 달라요")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
    core.log(f"업데이트 {info['version']} 받음")
    return path


def install(path: Path, after: str = "") -> bool:
    """Start the installer. It closes this app, and starts the new one when after is
    '/BAR' (only the bar) or '/SHOW' (with the window)."""
    if os.name != "nt":
        return False
    try:
        subprocess.Popen([str(path), "/S", "/UPDATE"] + ([after] if after else []), close_fds=True,
                         creationflags=0x00000008 | 0x00000200,          # DETACHED | NEW_GROUP
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        core.log(f"업데이트 설치 시작: {path.name}")
        return True
    except OSError as e:
        core.log(f"업데이트 설치 실패: {e}")
        return False


def disabled() -> bool:
    """Only the installed app updates itself, and never while CI is testing it."""
    return not getattr(sys, "frozen", False) or bool(os.environ.get("MSHLBAR_NO_UPDATE"))
