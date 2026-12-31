"""Runs on a real Windows in CI: the file window, icons, starting shortcuts, and the screen itself.
python tests/win_check.py <folder for screenshots>"""

import base64
import ctypes
import io
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import winreg
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="매실 검사 "))
PLAIN = Path(tempfile.mkdtemp(prefix="mshlbar_"))
os.environ["USERPROFILE"] = str(TMP)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import tkinter as tk  # noqa: E402

from PIL import Image, ImageGrab  # noqa: E402

import mshlbar_core as core  # noqa: E402
import mshlbar_gui as gui  # noqa: E402
import mshlbar_win as win  # noqa: E402

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "shots").resolve()   # the file window moves the current folder
OUT.mkdir(exist_ok=True)
SYS = Path(os.environ["SystemRoot"])
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append(bool(ok))
    print(("  PASS  " if ok else "  FAIL  ") + name + (f"  ({detail})" if detail != "" else ""), flush=True)


def wait_for(fn, seconds=15):
    end = time.time() + seconds
    while time.time() < end:
        v = fn()
        if v:
            return v
        time.sleep(0.2)
    return fn()


def shortcut(path, target, args="", cwd=""):
    # WScript.Shell cannot save to a Korean path on an English Windows: make it elsewhere, then move
    plain = PLAIN / "new.lnk"
    ps = (f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{plain}');$s.TargetPath='{target}';"
          f"$s.Arguments='{args}';$s.WorkingDirectory='{cwd}';$s.Save()")
    subprocess.run(["powershell", "-NoProfile", "-EncodedCommand",
                    base64.b64encode(ps.encode("utf-16-le")).decode()], check=True)
    shutil.move(plain, path)
    return str(path)


desk = TMP / "Desktop"
desk.mkdir()
done = PLAIN / "started.txt"
game = shortcut(desk / "game one.lnk", SYS / "System32" / "cmd.exe", "/c echo ok> started.txt", PLAIN)
ko = desk / "메이플스토리 - 바로 가기.lnk"
shortcut(ko, SYS / "explorer.exe")
url = desk / "Steam Game.url"
url.write_bytes(f"[InternetShortcut]\r\nURL=steam://rungameid/1\r\nIconFile={gui.resource('icon.ico')}\r\nIconIndex=0\r\n".encode("mbcs"))

print("[icons and names]")
for label, p, least in [("exe", SYS / "explorer.exe", 64), ("shortcut", ko, 32), ("url", url, 128)]:
    im = win.game_icon(str(p))
    colors = len(set(im.resize((32, 32)).getdata())) if im else 0
    check(f"icon of {label}", im is not None and im.width >= least and colors > 8, f"{im and im.size}, {colors} colors")
    if im:
        im.save(OUT / f"icon_{label}.png")
name = win.product_name(str(SYS / "explorer.exe"))
check("product name from an exe", "Windows" in name, name)

print("[file window]")
u = ctypes.WinDLL("user32")
u.FindWindowW.restype = u.GetDlgItem.restype = ctypes.c_void_p
u.GetDlgItem.argtypes = [ctypes.c_void_p, ctypes.c_int]
u.SendMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_wchar_p]
u.PostMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]


def answer(text, shot="", folder=""):
    hwnd = wait_for(lambda: u.FindWindowW("#32770", "추가할 게임을 골라 주세요 (여러 개도 돼요)"))
    box = wait_for(lambda: u.GetDlgItem(hwnd, 1148))
    time.sleep(2)
    if shot:
        ImageGrab.grab().save(OUT / shot)
    if folder:                                                # go there first, like typing a path
        u.SendMessageW(box, 0x000C, 0, folder)
        time.sleep(0.5)
        u.PostMessageW(hwnd, 0x0111, 1, 0)
        time.sleep(1.5)
    if text:
        u.SendMessageW(box, 0x000C, 0, text)                  # WM_SETTEXT into the file name box
        time.sleep(0.5)
    u.PostMessageW(hwnd, 0x0111, 1 if text else 2, 0)         # OK / Cancel


def print_shots():
    """Into the log, so a failed check can be looked at."""
    if "--print-shots" in sys.argv:
        for f in sorted(OUT.glob("*.png")):
            im = Image.open(f).convert("RGB")
            if im.width > 300:
                buf = io.BytesIO()
                im.save(buf, "JPEG", quality=72)
                print(f"SHOT {f.name} {base64.b64encode(buf.getvalue()).decode()}")
    sys.stdout.flush()


def stuck():
    """Something is waiting for a click: show what is on the screen and give up."""
    ImageGrab.grab().save(OUT / "stuck.png")
    print("  FAIL  stuck, see stuck.png", flush=True)
    print_shots()
    os._exit(1)


watchdog = threading.Timer(280, stuck)
watchdog.daemon = True
watchdog.start()


def pick(*args):
    threading.Thread(target=answer, args=args, daemon=True).start()
    return win.pick_games()


got = pick(game, "file_window.png")
check("a shortcut stays a shortcut", got == [game], got)
got = pick(f'"{Path(game).name}" "{ko.name}"', "", str(desk))           # names only, as when clicking in the list
check("several files at once", sorted(got) == sorted([game, str(ko)]), got)
check("cancel gives nothing", pick("") == [])

print("[desktop]")
PUBLIC = Path(os.environ["PUBLIC"]) / "Desktop"
shared = [p.name for p in PUBLIC.iterdir() if p.suffix == ".lnk"]
listed = win.desktop_games()
names = [Path(p).name for p in listed]
check("both halves of the desktop", {"game one.lnk", ko.name, url.name} <= set(names) and shared and set(shared) <= set(names), names)

print("[screen]")
win.dpi_aware()
root = tk.Tk()
errors = []
app = gui.App(root, None, True)
root.report_callback_exception = lambda *e: errors.append(e)


def screenshot(name):
    end = time.time() + 1.5
    while time.time() < end:
        root.update()
        time.sleep(0.02)
    ImageGrab.grab().save(OUT / name)


picker = gui.DesktopPicker(app, listed * 4)
picker.chosen = listed[:2]
picker._draw()
picker.deiconify()
picker.attributes("-topmost", True)
picker.geometry("+180+120")
screenshot("app_picker.png")
picker.destroy()
cat = app.lib.add_category("FPS")
app.lib.add_category("친구랑 하는 게임")
app.import_files([game, str(ko), str(url), str(SYS / "explorer.exe"), str(SYS / "System32" / "cmd.exe")], cat["id"])
games = app.lib.pick(cat["id"])
check("5 games on the shelf", len(games) == 5, [g["name"] for g in games])
check("all have a picture", all(app._image(g) is not None for g in games))
os.unlink(game)
app.play(games[0]["id"])
check("starts with its arguments after the desktop is cleaned", wait_for(done.exists))
root.update()
root.destroy()


def no_notes():
    """The build machine shows a note about its paging file at some point; keep it out of the way."""
    while True:
        note = u.FindWindowW("#32770", "System Properties")
        if note:
            pid = win.wintypes.DWORD()
            u.GetWindowThreadProcessId(ctypes.c_void_p(note), ctypes.byref(pid))
            subprocess.run(["taskkill", "/F", "/PID", str(pid.value)], stdin=subprocess.DEVNULL, capture_output=True)
        time.sleep(0.3)


threading.Thread(target=no_notes, daemon=True).start()
print("[bar]")
root = tk.Tk()
root.report_callback_exception = lambda *e: errors.append(e)
app = gui.App(root, None, bar_only=True)
dock = app.dock
hwnd = win.top_window(dock.win)


def pump(seconds):
    end = time.time() + seconds
    while time.time() < end:
        root.update()
        time.sleep(0.02)


def desktop(seconds=3):
    """Win + D, with the real keys."""
    for key, up in ((0x5B, 0), (0x44, 0), (0x44, 2), (0x5B, 2)):
        u.keybd_event(key, 0, up, 0)
    start, trace = time.time(), []
    while time.time() < start + seconds:
        pump(0.05)
        now = state()
        if not trace or trace[-1].split(" ", 1)[1] != now:
            trace.append(f"{time.time() - start:.2f} {now}")
    return trace


def seen(y=-6):
    """The bar is what is on the screen at its place (not something over it)."""
    r = win.wintypes.RECT()
    u.GetWindowRect(hwnd, ctypes.byref(r))
    y += r.top if y > 0 else r.bottom
    return all(win.user32.GetAncestor(win.user32.WindowFromPoint(win.wintypes.POINT(x, y)), 2) == hwnd
               for x in (r.left + 60, (r.left + r.right) // 2, r.right - 60))


def shown():
    """The pixels of the bar are really on the screen, at its left and right edge."""
    img = ImageGrab.grab().convert("RGB")
    want = gui.rgb(gui.BG)
    return all(max(abs(p - q) for p, q in zip(img.getpixel(at), want)) < 12 for at in
               ((place.left + 4, place.bottom - 4), (place.right - 5, place.bottom - 4), (place.right - 5, place.top + 20)))


def state():
    over = win.user32.GetAncestor(win.user32.WindowFromPoint(
        win.wintypes.POINT((place.left + place.right) // 2, place.bottom - 4)), 2)
    cloaked = ctypes.c_int(-1)
    ctypes.windll.dwmapi.DwmGetWindowAttribute(ctypes.c_void_p(hwnd), 14, ctypes.byref(cloaked), 4)
    return (f"{front()} over={'bar' if over == hwnd else win._class(over)} shown={shown()} "
            f"visible={u.IsWindowVisible(ctypes.c_void_p(hwnd))} iconic={u.IsIconic(ctypes.c_void_p(hwnd))} "
            f"cloaked={cloaked.value} ex={win.user32.GetWindowLongPtrW(hwnd, -20):x}")


def cleared():
    """Win + D is on: the desktop is where the console window otherwise is."""
    at = win.wintypes.POINT((place.left + place.right) // 2, place.top - 150)
    return win._class(win.user32.GetAncestor(win.user32.WindowFromPoint(at), 2)) in win._DESKTOP


def front():
    h = win.user32.GetForegroundWindow()
    title, pid = ctypes.create_unicode_buffer(80), win.wintypes.DWORD()
    u.GetWindowTextW(ctypes.c_void_p(h), title, 80)
    u.GetWindowThreadProcessId(ctypes.c_void_p(h), ctypes.byref(pid))
    whose = "ours" if pid.value == os.getpid() else pid.value
    return f"front={win._class(h) if h else None} '{title.value}' of {whose} raised={dock.raised} cleared={cleared()}"


u.GetWindowRect.argtypes = [ctypes.c_void_p, ctypes.POINTER(win.wintypes.RECT)]
pump(1.5)
x, y, w, h = win.work_area()
place = win.wintypes.RECT()
u.GetWindowRect(hwnd, ctypes.byref(place))
check("only the bar, right above the taskbar", not root.winfo_viewable() and dock.win.winfo_viewable()
      and (place.left, place.right, place.bottom) == (x, x + w, y + h), (place.left, place.top, place.right, place.bottom))
ImageGrab.grab().save(OUT / "bar_behind.png")
check("behind the other windows", not seen(40) and seen(), front())       # the console covers its upper part
desktop()
ImageGrab.grab().save(OUT / "bar_desktop.png")
check("on the desktop after Win+D", cleared() and shown() and seen(40) and seen(), state())
desktop()
ImageGrab.grab().save(OUT / "bar_back.png")
check("behind again after the second Win+D", not cleared() and not seen(40), state())
desktop()
check("and over the desktop once more", cleared() and shown() and seen(40) and seen(), state())


seen_at = []


def flips(seconds=3):
    """How often the desktop covers and uncovers the left end of the bar: more than once is
    flicker. A window or menu that lies over both does not count."""
    at = win.wintypes.POINT(place.left + 60, place.bottom - 6)
    states, start = [], time.time()
    seen_at.clear()
    while time.time() < start + seconds:
        pump(0.03)
        h = win.user32.GetAncestor(win.user32.WindowFromPoint(at), 2)
        now = "bar" if h == hwnd else win._class(h)
        if not seen_at or seen_at[-1][1] != now:
            seen_at.append((round(time.time() - start, 2), now, dock.raised))
        if (now == "bar" or now in win._DESKTOP) and (not states or states[-1] != now):
            states.append(now)
    return len(states) - 1


for i in range(4):                                 # the start menu over the cleared desktop
    if i:                                          # Win+D twice: the desktop is lifted anew
        desktop(1.5)
        if not cleared():
            desktop(1.5)
    u.keybd_event(0x5B, 0, 0, 0)
    u.keybd_event(0x5B, 0, 2, 0)
    n = flips(2.5)
    ImageGrab.grab().save(OUT / "bar_start.png")
    check(f"no flicker under the start menu {i + 1}", n <= 1, f"{n} flips, {seen_at}, {front()}")
    u.keybd_event(0x1B, 0, 0, 0)
    u.keybd_event(0x1B, 0, 2, 0)
    n = flips(2)
    check("no flicker after it", n <= 1 and seen(40) and shown(), f"{n} flips, {seen_at}, {front()}")
root.after(2500, lambda: [w.done(None) for w in root.winfo_children() if isinstance(w, gui.Dialog)])
root.after(200, lambda: app.message("검사", "바에서 연 창"))
n = flips()
check("no flicker with a dialog of the bar", n <= 2, f"{n} flips, {front()}")
if not cleared():
    desktop()
u.keybd_event(0x5B, 0, 0, 0)                       # the taskbar in use over the cleared desktop (Win + T)
u.keybd_event(0x54, 0, 0, 0)
u.keybd_event(0x54, 0, 2, 0)
u.keybd_event(0x5B, 0, 2, 0)
n = flips()
check("no flicker with the taskbar in use", n <= 1 and shown(), f"{n} flips, {state()}")
b = next(b for b in dock.boxes if b[4] == "game")
for i in range(8):                                 # a game's window comes and goes, then Win + D
    done.unlink(missing_ok=True)
    app.started.clear()
    u.SetCursorPos(place.left + b[0] + 30, place.top + b[1] + 30)
    pump(0.5)
    if not i:
        ImageGrab.grab().save(OUT / "bar_hover.png")
    u.mouse_event(2, 0, 0, 0, 0)
    u.mouse_event(4, 0, 0, 0, 0)
    pump(0.5)
    check("a real click does not take the focus", win.user32.GetForegroundWindow() != hwnd)
    pump(2)
    check("and starts the game", done.exists())
    print("   ", state())
    trace = desktop(3)
    ImageGrab.grab().save(OUT / f"bar_after{i + 1}.png")
    blinks = [t.split("shown=")[1][:4] for t in trace]
    blinks = sum(p != q for p, q in zip(blinks, blinks[1:]))
    check(f"Win+D after a game, {i + 1}", (shown() if cleared() else not seen(40)) and blinks <= 2, f"{blinks} {state()}")
    print("\n".join("      " + t for t in trace))
    if not cleared():
        desktop()


def click(x, y):
    u.SetCursorPos(int(x), int(y))
    pump(0.3)
    u.mouse_event(2, 0, 0, 0, 0)
    u.mouse_event(4, 0, 0, 0, 0)


def middle(kind, name):
    x1, y1, x2, y2 = next(b for b in dock.boxes if b[4:] == (kind, name))[:4]
    return dock.place[0] + (x1 + x2) / 2, dock.place[1] + (y1 + y2) / 2


def under(x, y):
    return win.user32.GetAncestor(win.user32.WindowFromPoint(win.wintypes.POINT(int(x), int(y))), 2)


def ours():
    pid = win.wintypes.DWORD()
    u.GetWindowThreadProcessId(ctypes.c_void_p(win.user32.GetForegroundWindow()), ctypes.byref(pid))
    return pid.value == os.getpid()


def key(*codes):
    for k in codes:
        u.keybd_event(k, 0, 0, 0)
        u.keybd_event(k, 0, 2, 0)
        time.sleep(0.05)


def meanwhile(*steps):
    """The steps run beside the menu or dialog that the next click opens."""
    def run():
        for wait, step in steps:
            time.sleep(wait)
            step()
    t = threading.Thread(target=run, daemon=True)
    t.start()
    return t


print("[hide]")
click(*middle("ctl", "hide"))
pump(1)
corner = win.wintypes.RECT()
u.GetWindowRect(hwnd, ctypes.byref(corner))
ImageGrab.grab().save(OUT / "bar_hidden.png")
free = [win._class(under(x, y)) in win._DESKTOP for x in (60, 300, 600) for y in (place.top + 40, place.bottom - 20)]
check("the desktop under the hidden bar can be used", all(free), free)
check("a small handle stays in the corner", corner.right - corner.left < 200 and corner.bottom == place.bottom
      and under(corner.left + 20, corner.top + 10) == hwnd, (corner.left, corner.top, corner.right, corner.bottom))
desktop()
desktop()
check("the handle is there after Win+D too", not cleared() or under(corner.left + 20, corner.top + 10) == hwnd, front())
if not cleared():
    desktop()
click(*middle("ctl", "unhide"))
pump(1)
check("the handle brings the bar back", shown() and seen(40), state())

print("[dialogs from the bar]")
log = {}
t = meanwhile((1.5, lambda: log.update(front=ours())), (0, lambda: ImageGrab.grab().save(OUT / "bar_find.png")),
              (0, lambda: key(0x4F, 0x4E, 0x45)), (0.7, lambda: ImageGrab.grab().save(OUT / "bar_found.png")), (0, lambda: key(0x0D)))
done.unlink(missing_ok=True)
app.started.clear()
click(*middle("ctl", "find"))
pump(4)
t.join()
check("typing goes into the search at once", log.get("front") and wait_for(done.exists, 5), log)
pump(1)
if not cleared():
    desktop()
t = meanwhile((2, lambda: log.update(picker=ours())), (0, lambda: ImageGrab.grab().save(OUT / "bar_picker.png")), (0, lambda: key(0x1B)))
click(*middle("ctl", "add"))
pump(3.5)
t.join()
check("the game picker is in front, Esc closes it", log.get("picker") and not root.grab_current(), log)
MENU = "#32768"
menu = lambda: bool(u.FindWindowW(MENU, None)) and bool(u.IsWindowVisible(ctypes.c_void_p(u.FindWindowW(MENU, None))))


def outside():
    u.SetCursorPos(500, 200)
    u.mouse_event(2, 0, 0, 0, 0)
    u.mouse_event(4, 0, 0, 0, 0)


t = meanwhile((1.5, lambda: log.update(menu=menu())), (0, lambda: ImageGrab.grab().save(OUT / "bar_menu.png")), (0, outside),
              (1, lambda: log.update(left=menu())), (0, lambda: key(0x1B)))
click(*middle("ctl", "set"))
pump(3.5)
t.join()
check("the settings menu opens and closes when clicking elsewhere", log.get("menu") and log.get("left") is False, log)


def cancel_image():
    box = u.FindWindowW("#32770", "그림 고르기")
    log.update(image=bool(box) and ours())
    ImageGrab.grab().save(OUT / "bar_image.png")
    if box:
        u.PostMessageW(box, 0x0111, 2, 0)


t = meanwhile((3, cancel_image))
root.after(10, lambda: app.change_image(games[0]["id"]))
pump(4.5)
t.join()
check("the picture window opens in front", log.get("image"), log)

paint = subprocess.Popen(["mspaint"])
for _ in range(40):                              # its first start on a fresh machine can take long
    pump(1)
    if u.FindWindowW("MSPaintApp", None):
        break
print("  paint", "is open" if u.FindWindowW("MSPaintApp", None) else f"did not open (exit code {paint.poll()})")
pump(3)
ImageGrab.grab().save(OUT / "bar_paint.png")
at = win.wintypes.POINT((place.left + place.right) // 2, place.top + 40)
check("a window opened from the desktop is over the bar",
      win._class(win.user32.GetAncestor(win.user32.WindowFromPoint(at), 2)) == "MSPaintApp", state())
print("[starting it again by hand]")
check("the bar is covered", win.covered(hwnd) and not cleared(), state())
app.show()
pump(2.5)
check("then the desktop comes up with the bar", cleared() and shown() and not win.covered(hwnd), state())
app.show()
pump(2)
check("and stays when it is there already", cleared() and shown(), state())
paint.kill()
check("not busy on a normal desktop", not win.busy())
check("autostart on", win.set_autostart(True, "test --bar") and win.autostart())
check("autostart off", win.set_autostart(False) and not win.autostart())
real, win.RUN_KEY = win.RUN_KEY, "Software\\MSHLbarTest\\Run"      # an account without a Run key
check("autostart on a new account", not win.autostart() and win.set_autostart(True, "x") and win.autostart())
winreg.DeleteKey(winreg.HKEY_CURRENT_USER, win.RUN_KEY)
winreg.DeleteKey(winreg.HKEY_CURRENT_USER, "Software\\MSHLbarTest")
win.RUN_KEY = real
root.destroy()

print("[bar as after login]")
# a program of its own, started by Windows and never touched
alone, stop = OUT / "alone.py", OUT / "stop.txt"
alone.write_text(f"""import os, sys
os.environ["USERPROFILE"] = {str(Path.home())!r}
sys.path.insert(0, {str(Path(gui.__file__).resolve().parent)!r})
import tkinter as tk
from pathlib import Path
import mshlbar_gui as gui, mshlbar_win as win
win.dpi_aware()
root = tk.Tk()
app = gui.App(root, None, True)
def end():
    root.destroy() if Path({str(stop)!r}).exists() else root.after(300, end)
root.after(300, end)
root.mainloop()
""", encoding="utf-8")
subprocess.run(["powershell", "-NoProfile", "-Command", "Invoke-CimMethod Win32_Process -MethodName Create "
                f"-Arguments @{{CommandLine='\"{sys.executable}\" \"{alone}\"'}} | Out-Null"], stdin=subprocess.DEVNULL)
time.sleep(6)
for i in range(6):
    for letter in ([0x54] if i % 2 else []) + [0x44]:         # every other time from the taskbar (Win + T)
        for k, up in ((0x5B, 0), (letter, 0), (letter, 2), (0x5B, 2)):
            u.keybd_event(k, 0, up, 0)
        time.sleep(0.5)
    time.sleep(1.5)
    ImageGrab.grab().save(OUT / f"alone{i + 1}.png")
    check(f"Win+D {i + 1}", shown() or not cleared(), f"cleared={cleared()} shown={shown()}")
stop.write_text("")
time.sleep(1.5)
check("closed again", not shown())
log = core.LOG_FILE.read_text(encoding="utf-8")
print(log)
check("no errors", not errors and "실패" not in log and "오류" not in log, errors)

watchdog.cancel()
if not all(RESULTS) or "--always" in sys.argv:
    print_shots()

print(f"\n{sum(RESULTS)}/{len(RESULTS)} passed")
sys.exit(0 if all(RESULTS) else 1)
