"""Windows-only bits: the file picker, icons, names inside exe files, starting a game.
On other OSes they fall back to something harmless, so the screen can be tested there."""

import os
from pathlib import Path
from uuid import UUID

import maeshilgame_core as core

IS_WIN = os.name == "nt"
if IS_WIN:
    import ctypes
    from ctypes import wintypes

    from PIL import Image

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    gdi32 = ctypes.WinDLL("gdi32")
    shell32 = ctypes.WinDLL("shell32")
    comdlg32 = ctypes.WinDLL("comdlg32")
    version = ctypes.WinDLL("version")

    class OPENFILENAMEW(ctypes.Structure):
        _fields_ = [
            ("lStructSize", wintypes.DWORD), ("hwndOwner", wintypes.HWND), ("hInstance", wintypes.HINSTANCE),
            ("lpstrFilter", ctypes.c_void_p), ("lpstrCustomFilter", ctypes.c_void_p),
            ("nMaxCustFilter", wintypes.DWORD), ("nFilterIndex", wintypes.DWORD),
            ("lpstrFile", ctypes.c_void_p), ("nMaxFile", wintypes.DWORD),
            ("lpstrFileTitle", ctypes.c_void_p), ("nMaxFileTitle", wintypes.DWORD),
            ("lpstrInitialDir", wintypes.LPCWSTR), ("lpstrTitle", wintypes.LPCWSTR), ("Flags", wintypes.DWORD),
            ("nFileOffset", wintypes.WORD), ("nFileExtension", wintypes.WORD), ("lpstrDefExt", wintypes.LPCWSTR),
            ("lCustData", wintypes.LPARAM), ("lpfnHook", ctypes.c_void_p), ("lpTemplateName", wintypes.LPCWSTR),
            ("pvReserved", ctypes.c_void_p), ("dwReserved", wintypes.DWORD), ("FlagsEx", wintypes.DWORD),
        ]

    class SHFILEINFOW(ctypes.Structure):
        _fields_ = [("hIcon", wintypes.HICON), ("iIcon", ctypes.c_int), ("dwAttributes", wintypes.DWORD),
                    ("szDisplayName", wintypes.WCHAR * 260), ("szTypeName", wintypes.WCHAR * 80)]

    class ICONINFO(ctypes.Structure):
        _fields_ = [("fIcon", wintypes.BOOL), ("xHotspot", wintypes.DWORD), ("yHotspot", wintypes.DWORD),
                    ("hbmMask", wintypes.HBITMAP), ("hbmColor", wintypes.HBITMAP)]

    class BITMAP(ctypes.Structure):
        _fields_ = [("bmType", wintypes.LONG), ("bmWidth", wintypes.LONG), ("bmHeight", wintypes.LONG),
                    ("bmWidthBytes", wintypes.LONG), ("bmPlanes", wintypes.WORD), ("bmBitsPixel", wintypes.WORD),
                    ("bmBits", ctypes.c_void_p)]

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                    ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                    ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", wintypes.LONG),
                    ("biYPelsPerMeter", wintypes.LONG), ("biClrUsed", wintypes.DWORD),
                    ("biClrImportant", wintypes.DWORD)]

    # handles are 64-bit: without argtypes ctypes would cut them to 32
    comdlg32.GetOpenFileNameW.argtypes = [ctypes.POINTER(OPENFILENAMEW)]
    user32.GetIconInfo.argtypes = [wintypes.HICON, ctypes.POINTER(ICONINFO)]
    user32.DestroyIcon.argtypes = [wintypes.HICON]
    user32.GetDC.argtypes, user32.GetDC.restype = [wintypes.HWND], wintypes.HDC
    user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
    user32.PrivateExtractIconsW.argtypes = [wintypes.LPCWSTR, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                            ctypes.POINTER(wintypes.HICON), ctypes.c_void_p, wintypes.UINT,
                                            wintypes.UINT]
    gdi32.GetObjectW.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p]
    gdi32.DeleteObject.argtypes = [wintypes.HANDLE]
    gdi32.GetDIBits.argtypes = [wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT, ctypes.c_void_p,
                                ctypes.c_void_p, wintypes.UINT]
    shell32.SHGetFileInfoW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(SHFILEINFOW),
                                       wintypes.UINT, wintypes.UINT]
    shell32.SHGetFileInfoW.restype = ctypes.c_size_t
    version.GetFileVersionInfoSizeW.argtypes = [wintypes.LPCWSTR, ctypes.c_void_p]
    version.GetFileVersionInfoW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p]
    version.VerQueryValueW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_void_p),
                                       ctypes.POINTER(wintypes.UINT)]


def dpi_aware() -> None:
    """Sharp text and pictures on 125% / 150% screens."""
    if IS_WIN:
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass


# ---------------------------------------------------------------- picking files

def desktop_games() -> list:
    """What can be started from the desktop. The desktop on the screen is two folders put together:
    the user's own and the public one, where Riot, Steam and others put their shortcuts. The Windows
    file window shows only one of them, so we list both ourselves."""
    if not IS_WIN:
        return []
    out = {}
    for folder in (0x10, 0x19):                  # DESKTOPDIRECTORY, COMMON_DESKTOPDIRECTORY
        buf = ctypes.create_unicode_buffer(260)
        if shell32.SHGetFolderPathW(None, folder, None, 0, buf) != 0:
            continue
        try:
            for p in Path(buf.value).iterdir():
                if p.suffix.lower() in core.PLAYABLE and p.stem != core.APP_NAME:
                    out.setdefault(p.name.lower(), str(p))
        except OSError as e:
            core.log(f"바탕화면 읽기 실패: {e}")
    return [out[k] for k in sorted(out)]


def pick_games(hwnd: int = 0) -> list:
    """The Windows file window, several files allowed. We call it directly because Tk's own one
    opens shortcuts: picking 롤.lnk would give RiotClientServices.exe without its arguments."""
    if not IS_WIN:
        from tkinter import filedialog
        return list(filedialog.askopenfilenames(title="게임 추가"))
    buf = ctypes.create_unicode_buffer(65536)
    filt = ctypes.create_unicode_buffer("게임 (바로가기, 실행 파일)\0*.lnk;*.url;*.exe;*.bat;*.cmd\0모든 파일\0*.*\0")
    ofn = OPENFILENAMEW()
    ofn.lStructSize = ctypes.sizeof(ofn)
    ofn.hwndOwner = hwnd
    ofn.lpstrFilter = ctypes.addressof(filt)
    ofn.nFilterIndex = 1
    ofn.lpstrFile = ctypes.addressof(buf)
    ofn.nMaxFile = len(buf)
    # The desktop was already offered, so start where the shortcuts of installed programs are.
    # After the first time Windows remembers the last folder by itself.
    menu = ctypes.create_unicode_buffer(260)
    if shell32.SHGetFolderPathW(None, 0x17, None, 0, menu) == 0:      # COMMON_PROGRAMS
        ofn.lpstrInitialDir = menu.value
    ofn.lpstrTitle = "추가할 게임을 골라 주세요 (여러 개도 돼요)"
    # EXPLORER | FILEMUSTEXIST | PATHMUSTEXIST | ALLOWMULTISELECT | NOCHANGEDIR | HIDEREADONLY | NODEREFERENCELINKS
    ofn.Flags = 0x80000 | 0x1000 | 0x800 | 0x200 | 0x8 | 0x4 | 0x100000
    if not comdlg32.GetOpenFileNameW(ctypes.byref(ofn)):
        return []
    return split_picked(buf[:])


def split_picked(raw: str) -> list:
    """One file: 'C:\\a.exe\\0\\0'. Several: 'C:\\folder\\0a.exe\\0b.exe\\0\\0'."""
    parts = raw.split("\0\0")[0].split("\0")
    if len(parts) == 1:
        return [parts[0]] if parts[0] else []
    return [p if p[1:3] == ":\\" else parts[0].rstrip("\\") + "\\" + p for p in parts[1:]]


# ---------------------------------------------------------------- names and icons

def product_name(path: str) -> str:
    """ProductName from the exe's version info, or ''."""
    if not IS_WIN or not path.lower().endswith(".exe"):
        return ""
    try:
        size = version.GetFileVersionInfoSizeW(path, None)
        if not size:
            return ""
        data = ctypes.create_string_buffer(size)
        if not version.GetFileVersionInfoW(path, 0, size, data):
            return ""
        ptr, n = ctypes.c_void_p(), wintypes.UINT()
        if not version.VerQueryValueW(data, "\\VarFileInfo\\Translation", ctypes.byref(ptr), ctypes.byref(n)) \
                or n.value < 4:
            return ""
        lang, page = ctypes.cast(ptr, ctypes.POINTER(wintypes.WORD * 2)).contents
        key = f"\\StringFileInfo\\{lang:04x}{page:04x}\\ProductName"
        if not version.VerQueryValueW(data, key, ctypes.byref(ptr), ctypes.byref(n)) or not n.value:
            return ""
        return ctypes.wstring_at(ptr.value).strip()
    except Exception as e:
        core.log(f"이름 읽기 실패: {e}")
        return ""


def _icon_to_image(hicon):
    info = ICONINFO()
    if not user32.GetIconInfo(hicon, ctypes.byref(info)):
        return None
    dc = user32.GetDC(None)
    try:
        if not info.hbmColor:
            return None
        bm = BITMAP()
        gdi32.GetObjectW(info.hbmColor, ctypes.sizeof(bm), ctypes.byref(bm))
        w, h = bm.bmWidth, bm.bmHeight

        def bits(hbm):
            head = BITMAPINFOHEADER(ctypes.sizeof(BITMAPINFOHEADER), w, -h, 1, 32, 0)
            raw = ctypes.create_string_buffer(ctypes.sizeof(head) + 12)   # room for color masks
            ctypes.memmove(raw, ctypes.byref(head), ctypes.sizeof(head))
            buf = ctypes.create_string_buffer(w * h * 4)
            return buf.raw if gdi32.GetDIBits(dc, hbm, 0, h, buf, raw, 0) else None

        color = bits(info.hbmColor)
        if not color:
            return None
        im = Image.frombuffer("RGBA", (w, h), color, "raw", "BGRA", 0, 1).copy()
        if im.getchannel("A").getextrema()[1] == 0:       # old icons keep transparency in the mask
            mask = bits(info.hbmMask)
            if mask:
                m = Image.frombuffer("RGBA", (w, h), mask, "raw", "BGRA", 0, 1).getchannel("R")
                im.putalpha(m.point(lambda v: 0 if v else 255))
            else:
                im.putalpha(255)
        return im
    finally:
        user32.ReleaseDC(None, dc)
        for hbm in (info.hbmMask, info.hbmColor):
            if hbm:
                gdi32.DeleteObject(hbm)


def _file_icon(path: str, index: int = 0):
    """The biggest icon inside an .exe or .ico."""
    h = wintypes.HICON()
    n = user32.PrivateExtractIconsW(path, index, 256, 256, ctypes.byref(h), None, 1, 0)
    if n in (0, 0xFFFFFFFF, -1) or not h.value:
        return None
    try:
        return _icon_to_image(h)
    finally:
        user32.DestroyIcon(h)


def _shell_icon(path: str):
    """The icon Explorer shows (256 px list, without the shortcut arrow). Works for .lnk and .url."""
    info = SHFILEINFOW()
    if not shell32.SHGetFileInfoW(path, 0, ctypes.byref(info), ctypes.sizeof(info), 0x4000):  # SYSICONINDEX
        return None
    iid = ctypes.create_string_buffer(UUID("46EB5926-582E-4017-9FDF-E8998DAA0950").bytes_le, 16)
    lst = ctypes.c_void_p()
    if shell32.SHGetImageList(4, iid, ctypes.byref(lst)) != 0 or not lst.value:               # SHIL_JUMBO
        return None
    vtbl = ctypes.cast(lst, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    get_icon = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, ctypes.c_int, wintypes.UINT,
                                  ctypes.POINTER(wintypes.HICON))(vtbl[10])
    release = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(vtbl[2])
    h = wintypes.HICON()
    try:
        if get_icon(lst, info.iIcon, 1, ctypes.byref(h)) != 0 or not h.value:                 # ILD_TRANSPARENT
            return None
        try:
            return _icon_to_image(h)
        finally:
            user32.DestroyIcon(h)
    finally:
        release(lst)


def game_icon(path: str):
    """A PIL image for the picked file, cropped to what is drawn, or None."""
    if not IS_WIN:
        return None
    im = None
    try:
        ext = Path(path).suffix.lower()
        if ext == ".exe":
            im = _file_icon(path)
        elif ext == ".url":
            text = Path(path).read_bytes().decode("mbcs", "replace")
            icon = next((ln[9:].strip() for ln in text.splitlines() if ln.lower().startswith("iconfile=")), "")
            if icon and os.path.isfile(icon):
                im = _file_icon(icon)
        im = im or _shell_icon(path)
    except Exception as e:
        core.log(f"아이콘 읽기 실패: {e}")
    if im is None:
        return None
    # a small icon sits in the corner of the 256 px frame: cut the empty part off, keep it square
    box = im.getchannel("A").getbbox()
    if not box:
        return None
    side = max(box[2] - box[0], box[3] - box[1])
    cx, cy = (box[0] + box[2]) // 2, (box[1] + box[3]) // 2
    left, top = cx - side // 2, cy - side // 2
    return im.crop((left, top, left + side, top + side))


# ---------------------------------------------------------------- starting a game

def launch(path: str) -> str:
    """Start it the way a double click would. Returns '' or a message for the user."""
    if not os.path.exists(path):
        return "게임 파일을 찾을 수 없어요.\n옮기거나 지웠다면 목록에서 빼고 다시 추가해 주세요."
    if not IS_WIN:
        core.log(f"실행(테스트): {path}")
        return ""
    try:
        if Path(path).suffix.lower() in core.SHORTCUTS:   # a shortcut knows its own folder
            os.startfile(path)
        else:
            os.startfile(path, "open", "", os.path.dirname(path))
        return ""
    except OSError as e:
        if getattr(e, "winerror", 0) == 1223:      # the user said no in the admin prompt
            return ""
        core.log(f"실행 실패: {e}")
        return "게임을 켜지 못했어요.\n바로가기를 직접 더블클릭했을 때도 켜지는지 확인해 주세요."
