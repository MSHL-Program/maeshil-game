"""Maeshil Game GUI: an empty shelf the user fills with their own categories and games."""

import math
import os
import queue
import socket
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, font as tkfont

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageTk

import maeshilgame_core as core
import maeshilgame_update as updater
import maeshilgame_win as win

VERSION = "0.2.0"
INSTANCE_PORT = 47394          # 47392 and 47393 belong to 매실락

BG = "#0d0f12"
HEAD = "#06070a"
CARD = "#161a1f"
LINE = "#262c33"
BTN = "#1e232a"
BTN_HOVER = "#2a313a"
ACCENT = "#86c46b"
ACCENT_HOVER = "#9dd383"
ON_ACCENT = "#0f1a0c"
DANGER = "#ef5350"
TEXT = "#f3f5f7"
MUTED = "#8a939c"
ALL_COLOR = "#3a434e"


def resource(name: str) -> Path:
    return Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / name


def rgb(color: str) -> tuple:
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))


def mix(a: tuple, b: tuple, t: float) -> tuple:
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def claim_single_instance(show: bool = True):
    """The listening socket, or None after asking the app that is already on to show its window."""
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        srv.bind(("127.0.0.1", INSTANCE_PORT))
        srv.listen(2)
        return srv
    except OSError:
        srv.close()
        try:
            with socket.create_connection(("127.0.0.1", INSTANCE_PORT), timeout=2) as c:
                c.sendall(b"show" if show else b"bar")
        except OSError:
            pass
        return None


def dark_titlebar(w) -> None:
    if os.name != "nt":
        return
    try:
        import ctypes
        w.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(w.winfo_id())
        val = ctypes.c_int(1)
        for attr in (20, 19):
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(val), ctypes.sizeof(val)) == 0:
                break
    except Exception:
        pass


# ---------------------------------------------------------------- pictures

def rounded(im: Image.Image, radius: int, back: str) -> Image.Image:
    """Round the corners against the window color (Tk has no soft edges of its own)."""
    big = Image.new("L", (im.width * 3, im.height * 3), 0)
    ImageDraw.Draw(big).rounded_rectangle((0, 0, big.width - 1, big.height - 1), radius * 3, fill=255)
    out = Image.new("RGB", im.size, rgb(back))
    out.paste(im, (0, 0), big.resize(im.size, Image.LANCZOS))
    return out


def fit_cover(im: Image.Image, w: int, h: int) -> Image.Image:
    """Fill w x h, cutting off what sticks out."""
    k = max(w / im.width, h / im.height)
    im = im.resize((max(w, math.ceil(im.width * k)), max(h, math.ceil(im.height * k))), Image.LANCZOS)
    x, y = (im.width - w) // 2, (im.height - h) // 2
    return im.crop((x, y, x + w, y + h))


def main_color(im: Image.Image) -> tuple:
    """The most common strong color of an icon."""
    small = im.convert("RGBA").resize((24, 24), Image.BILINEAR)
    best, total = [0.0, 0.0, 0.0], 0.0
    for r, g, b, a in small.getdata():
        w = (a / 255) * (0.05 + (max(r, g, b) - min(r, g, b)) / 255)
        best = [best[0] + r * w, best[1] + g * w, best[2] + b * w]
        total += w
    return tuple(round(c / total) for c in best) if total else (58, 67, 78)


def game_picture(im, custom: bool, name: str, w: int, h: int, font_path) -> Image.Image:
    """Card art. A picture the user chose fills the card; an icon sits on its own blurred color."""
    if im is not None and custom:
        back = Image.new("RGB", im.size, rgb(CARD))
        rgba = im.convert("RGBA")
        back.paste(rgba, (0, 0), rgba.getchannel("A"))
        return fit_cover(back, w, h)
    if im is None:
        seed = sum(ord(c) * (i + 1) for i, c in enumerate(name))
        base = rgb(core.PALETTE[seed % len(core.PALETTE)])
    else:
        base = main_color(im)
    top, bottom = mix(base, (18, 21, 26), 0.45), mix(base, (18, 21, 26), 0.82)
    strip = Image.new("RGB", (1, h))
    for y in range(h):
        strip.putpixel((0, y), mix(top, bottom, y / max(1, h - 1)))
    out = strip.resize((w, h))
    if im is None:
        from PIL import ImageFont
        try:
            f = ImageFont.truetype(font_path, int(h * 0.42))
            ImageDraw.Draw(out).text((w / 2, h / 2), name[:1].upper(), font=f, fill=(255, 255, 255), anchor="mm")
        except OSError:
            pass
        return out
    icon = im.convert("RGBA")
    glow = fit_cover(icon, w, h).filter(ImageFilter.GaussianBlur(w / 9))
    glow.putalpha(glow.getchannel("A").point(lambda v: int(v * 0.35)))
    out.paste(glow, (0, 0), glow)
    side = int(h * 0.60)
    # tiny old icons (32 px) look better a bit smaller than blown up to full size
    side = min(side, max(int(h * 0.42), icon.width * 2))
    icon = icon.resize((side, side), Image.LANCZOS)
    out.paste(icon, ((w - side) // 2, (h - side) // 2), icon)
    return out


def tile_picture(color: str, art, custom: bool, w: int, h: int, lift: float) -> Image.Image:
    """Category tile: flat color, with the first game of the category peeking in at the right."""
    base = mix(rgb(color), (255, 255, 255), lift)
    out = Image.new("RGB", (w, h), base)
    if art is None:
        return out
    side = int(h * (1.0 if custom else 0.72))
    im = fit_cover(art.convert("RGBA"), side, side) if custom else art.convert("RGBA").resize((side, side), Image.LANCZOS)
    x, y = w - side + (0 if custom else int(side * 0.10)), h - side + (0 if custom else int(side * 0.12))
    if custom:                                   # fade the picture into the tile color
        fade = Image.linear_gradient("L").rotate(90).resize((side, side))
        im.putalpha(ImageChops.multiply(im.getchannel("A"), fade))
    out.paste(im, (x, y), im)
    return out


# ---------------------------------------------------------------- small widgets

class FlatButton(tk.Label):
    def __init__(self, parent, app, text, command, accent=False, danger=False, pad=(14, 8), bg=None):
        self.normal = ACCENT if accent else (bg or BTN)
        self.hover = ACCENT_HOVER if accent else BTN_HOVER
        super().__init__(parent, text=text, font=app.f_bold, bg=self.normal, cursor="hand2", takefocus=1,
                         fg=ON_ACCENT if accent else (DANGER if danger else TEXT),
                         padx=app.px(pad[0]), pady=app.px(pad[1]),
                         highlightthickness=1, highlightbackground=self.normal, highlightcolor=TEXT)
        self.command = command
        self.bind("<Enter>", lambda e: self.configure(bg=self.hover))
        self.bind("<Leave>", lambda e: self.configure(bg=self.normal))
        self.bind("<ButtonRelease-1>", self._click)
        self.bind("<Return>", self._click)
        self.bind("<space>", self._click)

    def _click(self, e):
        if e.type == tk.EventType.ButtonRelease and not (0 <= e.x < self.winfo_width() and 0 <= e.y < self.winfo_height()):
            return
        self.command()
        return "break"


class Dialog(tk.Toplevel):
    """Small dark window over the main one. result stays None when it is closed."""

    def __init__(self, app, title):
        super().__init__(app.root, bg=CARD, padx=app.px(24), pady=app.px(20))
        self.withdraw()
        self.app, self.result = app, None
        self.title(title)
        self.resizable(False, False)
        if app.root.winfo_viewable():
            self.transient(app.root)
        else:                                    # opened from the bar, there is no window behind it
            self.attributes("-topmost", True)
        self.bind("<Escape>", lambda e: self.destroy())
        tk.Label(self, text=title, font=app.f_title, bg=CARD, fg=TEXT, anchor="w").pack(fill="x")

    def note(self, text):
        tk.Label(self, text=text, font=self.app.f_norm, bg=CARD, fg=MUTED, anchor="w", justify="left",
                 wraplength=self.app.px(360)).pack(fill="x", pady=(self.app.px(6), 0))

    def buttons(self, *items):
        row = tk.Frame(self, bg=CARD)
        row.pack(fill="x", pady=(self.app.px(20), 0))
        for b in items:
            FlatButton(row, self.app, **b).pack(side="right", padx=(self.app.px(8), 0))

    def done(self, value):
        self.result = value
        self.destroy()

    def run(self, focus=None):
        self.update_idletasks()
        r = self.app.root
        if r.winfo_viewable():
            x, y, w, h = r.winfo_rootx(), r.winfo_rooty(), r.winfo_width(), r.winfo_height()
        else:
            x, y, w, h = self.app.screen()
        x += (w - self.winfo_reqwidth()) // 2
        y += (h - self.winfo_reqheight()) // 3
        self.geometry(f"+{max(0, x)}+{max(0, y)}")
        self.deiconify()
        dark_titlebar(self)
        self.wait_visibility()
        self.grab_set()
        (focus or self).focus_force()
        self.wait_window()
        return self.result


class DesktopPicker(Dialog):
    """The icons on the user's desktop; click the games, then add them all at once.
    result: list of paths, "browse" for the file window, or None."""

    COLS = 5

    def __init__(self, app, paths):
        super().__init__(app, "어떤 게임을 추가할까요?")
        px = app.px
        self.note("바탕화면에 있는 것들이에요. 추가할 게임을 눌러 주세요. 여러 개도 돼요.")
        self.paths, self.chosen = paths, []
        self.cw, self.ch = px(112), px(108)
        rows = math.ceil(len(paths) / self.COLS)
        self.cv = tk.Canvas(self, bg=CARD, highlightthickness=0, width=self.cw * self.COLS,
                            height=self.ch * min(rows, 3) + (px(40) if rows > 3 else 0),
                            scrollregion=(0, 0, self.cw * self.COLS, self.ch * rows), yscrollincrement=1)
        self.cv.pack(pady=(px(14), 0))
        self.scrolls = rows > 3
        self.icons = []
        side = px(48)
        for p in paths:
            im = win.game_icon(p)
            im = im.convert("RGBA").resize((side, side), Image.LANCZOS) if im else \
                game_picture(None, False, core.guess_name(p), side, side, app.font_path)
            self.icons.append(ImageTk.PhotoImage(im))
        self.cv.bind("<ButtonRelease-1>", self._toggle)
        self.cv.configure(cursor="hand2")
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.bind(seq, self._scroll)
        row = tk.Frame(self, bg=CARD)
        row.pack(fill="x", pady=(px(16), 0))
        self.ok = FlatButton(row, app, "추가", lambda: self.chosen and self.done(self.chosen), accent=True)
        self.ok.pack(side="right", padx=(px(8), 0))
        FlatButton(row, app, "취소", self.destroy).pack(side="right")
        FlatButton(row, app, "여기 없어요, 파일에서 찾기", lambda: self.done("browse")).pack(side="left")
        self._draw()

    def _draw(self):
        cv, px, app = self.cv, self.app.px, self.app
        cv.delete("all")
        for i, p in enumerate(self.paths):
            x, y = (i % self.COLS) * self.cw, (i // self.COLS) * self.ch
            on, have = p in self.chosen, app.lib.find_path(p) is not None
            if on:
                cv.create_rectangle(x + px(3), y + px(3), x + self.cw - px(3), y + self.ch - px(3),
                                    fill="#2f4a2a", outline=ACCENT, width=px(2))
            cv.create_image(x + self.cw // 2, y + px(38), image=self.icons[i])
            name = app._ellipsis(core.guess_name(p), app.f_small, self.cw - px(16))
            cv.create_text(x + self.cw // 2, y + px(74), text=name, font=app.f_small, fill=MUTED if have else TEXT)
            if have:
                cv.create_text(x + self.cw // 2, y + px(91), text="추가됨", font=app.f_small, fill=ACCENT)
        n = len(self.chosen)
        self.ok.configure(text=f"{n}개 추가" if n else "추가")

    def _toggle(self, e):
        i = int(self.cv.canvasy(e.y) // self.ch) * self.COLS + int(e.x // self.cw)
        if 0 <= i < len(self.paths) and 0 <= e.x < self.cw * self.COLS:
            p = self.paths[i]
            if self.app.lib.find_path(p) is None:
                self.chosen.remove(p) if p in self.chosen else self.chosen.append(p)
                self._draw()

    def _scroll(self, e):
        if self.scrolls:
            self.cv.yview_scroll((-1 if e.num == 4 or e.delta > 0 else 1) * self.app.px(60), "units")


# ---------------------------------------------------------------- the bar on the desktop

class Dock:
    """The bar along the bottom of the desktop, like the launcher in a PC방: categories in a strip,
    the games of the chosen one above it. It lies behind other windows and never takes the focus."""

    def __init__(self, app):
        self.app = app
        self.win = tk.Toplevel(app.root, bg=BG)
        self.win.withdraw()
        self.win.overrideredirect(True)
        self.win.title(core.APP_NAME)
        self.cv = tk.Canvas(self.win, bg=BG, highlightthickness=0)
        self.cv.pack(fill="both", expand=True)
        self.toast_lbl = tk.Label(self.win, font=app.f_bold, bg="#2b333c", fg=TEXT, padx=app.px(18), pady=app.px(8))
        self.toast_job = None
        self.cat, self.hover, self.boxes = "", None, []
        self.off = {"game": 0, "cat": 0}         # how far each row is scrolled
        self.room = {"game": 0, "cat": 0}        # and how far it can be
        self.on, self.raised, self.place, self.job = False, False, None, None
        cv = self.cv
        cv.bind("<Motion>", self._motion)
        cv.bind("<Leave>", lambda e: self._set_hover(None))
        cv.bind("<ButtonRelease-1>", self._click)
        cv.bind("<ButtonRelease-3>", self._right)
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            cv.bind(seq, self._wheel)

    def show(self):
        self.on = True
        self._follow()
        self.draw()
        self.win.deiconify()
        self.win.update_idletasks()
        self._tick()

    def hide(self):
        self.on = False
        self.win.after_cancel(self.job)
        self.win.withdraw()

    def _tick(self):
        if self.on:
            self._follow()
            self.raised = win.keep_on_desktop(win.top_window(self.win), self.raised)
            self.job = self.win.after(300, self._tick)

    def height(self) -> int:
        px = self.app.px
        return px(12) + (px(134) if self.app.lib.settings["dock_open"] else 0) + px(72) + px(12)

    def _follow(self):
        """Stay just above the taskbar, also after the screen or the taskbar changed."""
        x, y, w, h = self.app.screen()
        place = (x, y + h - self.height(), w, self.height())
        if place != self.place:
            self.place = place
            self.win.geometry(f"{w}x{place[3]}+{x}+{place[1]}")
            self.draw()

    # -- drawing

    def draw(self):
        if not self.on or not self.place:
            return
        app, px, cv = self.app, self.app.px, self.cv
        if self.cat and not app.lib.category(self.cat):
            self.cat = ""
        cv.delete("all")
        self.boxes, self.refs = [], []
        width, height = self.place[2], self.place[3]
        cv.create_rectangle(0, 0, width, max(1, px(1)), fill=LINE, width=0)
        if app.lib.settings["dock_open"]:
            self._games(px(12), px(12), width - px(24))
        size, gap = px(72), px(8)
        y = height - size - px(12)
        controls = [("add", "게임 추가"), ("big", "크게 보기"), ("set", "설정"),
                    ("fold", "접기" if app.lib.settings["dock_open"] else "펼치기")]
        right = width - px(12) - len(controls) * (size + gap) + gap
        self._tiles(px(12), y, right - gap * 2 - px(12), size)
        cv.create_rectangle(right - gap * 2, y, width, height, fill=BG, width=0)
        for i, (name, label) in enumerate(controls):
            self._control(right + i * (size + gap), y, size, name, label)

    def _row(self, kind, x, avail, w, gap, count):
        """Remember how far the row can scroll; returns (index, x) of what is visible."""
        self.room[kind] = max(0, count * (w + gap) - gap - avail)
        self.off[kind] = max(0, min(self.off[kind], self.room[kind]))
        out = []
        for i in range(count):
            at = x + i * (w + gap) - self.off[kind]
            if at + w > 0 and at < x + avail:
                out.append((i, at))
        return out

    def _arrows(self, kind, x, y, avail, h):
        px, cv = self.app.px, self.cv
        r, cy = px(15), y + h // 2
        for side, cx, there in ((-1, x + r, self.off[kind] > 0),
                                (1, x + avail - r, self.off[kind] < self.room[kind])):
            if there:
                hov = self.hover == ("arrow", (kind, side))
                cv.create_oval(cx - r, cy - r, cx + r, cy + r, fill=ACCENT if hov else "#14181d", outline=LINE)
                a = px(5)
                cv.create_line(cx - side * a // 2, cy - a, cx + side * a // 2, cy, cx - side * a // 2, cy + a,
                               fill=ON_ACCENT if hov else TEXT, width=px(2))
                self.boxes.insert(0, (cx - r, cy - r, cx + r, cy + r, "arrow", (kind, side)))

    def _games(self, x, y, avail):
        app, px, cv = self.app, self.app.px, self.cv
        games = app.lib.pick(self.cat)
        w, h, gap = px(128), px(94), px(10)
        if not games:
            text = "여기에 넣을 게임을 골라 주세요" if app.lib.games else "아직 비어 있어요. 좋아하는 게임을 골라서 채워 보세요."
            cv.create_text(x + avail // 2, y + px(34), text=text, font=app.f_norm, fill=MUTED)
            bw, bh, cx = px(130), px(38), x + avail // 2
            hov = self.hover == ("ctl", "add2")
            cv.create_rectangle(cx - bw // 2, y + px(58), cx + bw // 2, y + px(58) + bh, width=0,
                                fill=ACCENT_HOVER if hov else ACCENT)
            cv.create_text(cx, y + px(58) + bh // 2, text="+ 게임 추가", font=app.f_bold, fill=ON_ACCENT)
            self.boxes.append((cx - bw // 2, y + px(58), cx + bw // 2, y + px(58) + bh, "ctl", "add2"))
            return
        for i, at in self._row("game", x, avail, w, gap, len(games)):
            g = games[i]
            hov = self.hover == ("game", g["id"])
            ph = app._game(g, w, h, hov)
            self.refs.append(ph)
            cv.create_image(at, y, image=ph, anchor="nw")
            if hov:
                app._dots(cv, at + w - px(18), y + px(18))
            cv.create_text(at + w // 2, y + h + px(15), text=app._ellipsis(g["name"], app.f_small, w - px(6)),
                           font=app.f_small, fill=TEXT)
            self.boxes.append((at, y, at + w, y + h + px(26), "game", g["id"]))
        self._arrows("game", x, y, avail, h)

    def _tiles(self, x, y, avail, h):
        app, px, cv = self.app, self.app.px, self.cv
        items = [{"id": "", "name": "전체", "color": ALL_COLOR}] + app.lib.categories
        gap, plus = px(8), px(72)
        w = max(px(118), min(px(210), (avail - plus - gap) // len(items) - gap))
        # the "new category" square is one more, narrower item at the end
        visible = self._row("cat", x, avail - plus - gap, w, gap, len(items))
        for i, at in visible:
            c = items[i]
            inside = app.lib.pick(c["id"])
            hov = self.hover == ("cat", c["id"])
            ph = app._tile(c, inside, w, h, hov)
            self.refs.append(ph)
            cv.create_image(at, y, image=ph, anchor="nw")
            cv.create_text(at + px(12), y + px(11), anchor="nw", font=app.f_bold, fill="#ffffff",
                           text=app._ellipsis(c["name"], app.f_bold, w - px(24)))
            cv.create_text(at + px(12), y + px(32), anchor="nw", font=app.f_small, fill="#ffffff", text=f"{len(inside)}개")
            if c["id"] == self.cat and app.lib.settings["dock_open"]:
                cv.create_rectangle(at + px(12), y + h - px(11), at + px(36), y + h - px(8), fill="#ffffff", width=0)
            if hov and c["id"]:
                app._dots(cv, at + w - px(18), y + px(18))
            self.boxes.append((at, y, at + w, y + h, "cat", c["id"]))
        end = min(x + avail - plus, x + len(items) * (w + gap))
        cv.create_rectangle(end - gap // 2, y, x + avail + gap, y + h, fill=BG, width=0)
        self.boxes = [b for b in self.boxes if b[4] != "cat" or b[0] < end]
        self._control(end, y, plus, "cat", "카테고리")
        self._arrows("cat", x, y, avail - plus - gap, h)

    def _control(self, x, y, size, name, label):
        """A small dark square with a drawn sign and a word under it."""
        px, cv = self.app.px, self.cv
        hov = self.hover == ("ctl", name)
        cv.create_rectangle(x, y, x + size, y + size, fill=BTN_HOVER if hov else CARD, outline=LINE)
        cx, cy, a, t = x + size // 2, y + px(27), px(8), max(1, px(2))
        color = ACCENT if name in ("add", "cat") else TEXT
        if name in ("add", "cat"):
            cv.create_line(cx - a, cy, cx + a, cy, fill=color, width=t)
            cv.create_line(cx, cy - a, cx, cy + a, fill=color, width=t)
        elif name == "big":
            for dx in (-1, 1):
                for dy in (-1, 1):
                    mx, my, s = cx + dx * px(5), cy + dy * px(5), px(3)
                    cv.create_rectangle(mx - s, my - s, mx + s, my + s, fill=color, width=0)
        elif name == "set":
            for k, knob in ((-1, 3), (0, -3), (1, 1)):
                ly = cy + k * px(6)
                cv.create_line(cx - a, ly, cx + a, ly, fill=color, width=t)
                kx, s = cx + px(knob), px(3)
                cv.create_oval(kx - s, ly - s, kx + s, ly + s, fill=color, outline="")
        else:
            d = 1 if self.app.lib.settings["dock_open"] else -1
            cv.create_line(cx - a, cy - d * px(4), cx, cy + d * px(4), cx + a, cy - d * px(4), fill=color, width=t)
        cv.create_text(cx, y + px(54), text=label, font=self.app.f_small, fill=TEXT if hov else MUTED)
        self.boxes.append((x, y, x + size, y + size, "ctl", name))

    def toast(self, text, ms=2600):
        if not self.on:
            return
        self.toast_lbl.configure(text=text)
        self.toast_lbl.place(relx=0.5, y=self.app.px(12), anchor="n")
        self.toast_lbl.lift()
        if self.toast_job:
            self.win.after_cancel(self.toast_job)
        self.toast_job = self.win.after(ms, self.toast_lbl.place_forget)

    # -- mouse

    def _hit(self, e):
        for x1, y1, x2, y2, kind, i in self.boxes:
            if x1 <= e.x < x2 and y1 <= e.y < y2:
                m = self.app.px(18)
                dots = kind in ("game", "cat") and i and abs(e.x - (x2 - m)) <= self.app.px(14) \
                    and abs(e.y - (y1 + m)) <= self.app.px(14)
                return kind, i, bool(dots)
        return None

    def _set_hover(self, h):
        if h != self.hover:
            self.hover = h
            self.draw()

    def _motion(self, e):
        hit = self._hit(e)
        self.cv.configure(cursor="hand2" if hit else "")
        self._set_hover(hit[:2] if hit else None)

    def _right(self, e):
        hit = self._hit(e)
        if hit and hit[0] in ("game", "cat"):
            self.app._menu(e, hit)

    def _click(self, e):
        app, hit = self.app, self._hit(e)
        if not hit:
            return
        kind, i, dots = hit
        if dots:
            app._menu(e, hit)
        elif kind == "game":
            app.play(i)
        elif kind == "arrow":
            self._scroll(i[0], i[1] * app.px(420))
        elif kind == "cat":
            if i == self.cat or not app.lib.settings["dock_open"]:
                self._fold(app.lib.settings["dock_open"])
            self.cat, self.off["game"] = i, 0
            self.draw()
        elif i in ("add", "add2"):
            app.add_games(self.cat)
        elif i == "cat":
            c = app.add_category(select=False)
            if c:
                self.cat, self.off["cat"] = c["id"], 10 ** 6
                self.draw()
        elif i == "big":
            app.show()
        elif i == "set":
            app.settings_menu(e.x_root, e.y_root)
        elif i == "fold":
            self._fold(app.lib.settings["dock_open"])

    def _fold(self, fold):
        self.app.lib.set("dock_open", not fold)
        self._follow()

    def _scroll(self, kind, by):
        self.off[kind] = max(0, min(self.off[kind] + by, self.room[kind]))
        self.draw()

    def _wheel(self, e):
        tiles = e.y > self.place[3] - self.app.px(84)
        self._scroll("cat" if tiles else "game", (-1 if e.num == 4 or e.delta > 0 else 1) * self.app.px(140))


# ---------------------------------------------------------------- app

class App:
    def __init__(self, root: tk.Tk, instance_sock=None, bar_only: bool = False):
        self.root = root
        root.withdraw()
        self.lib = core.Library()
        self.scale = max(1.0, root.winfo_fpixels("1i") / 96)
        self.current = ""                        # category id, '' = 전체
        self.shown = []
        self.hover = None                        # ("game", id) | ("cat", id)
        self.photos = {}
        self.images = {}
        self.started = {}
        self.toast_job = None
        self.calls = queue.Queue()               # work other threads hand to the window's thread
        self.update_file, self.update_version = None, ""

        fam = "Malgun Gothic" if os.name == "nt" else "WenQuanYi Zen Hei"
        self.fam = fam
        self.font_path = "C:/Windows/Fonts/malgunbd.ttf" if os.name == "nt" else "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"

        def f(size, bold=False):
            return tkfont.Font(family=fam, size=-self.px(size), weight="bold" if bold else "normal")
        self.f_norm, self.f_small, self.f_bold = f(13), f(12), f(13, True)
        self.f_title, self.f_big, self.f_tile = f(17, True), f(24, True), f(17, True)

        root.title(core.APP_NAME)
        w = min(self.px(1080), root.winfo_screenwidth() - 40)
        h = min(self.px(720), root.winfo_screenheight() - 100)
        root.geometry(f"{w}x{h}")
        root.minsize(self.px(720), self.px(480))
        root.configure(bg=BG)
        try:
            root.iconbitmap(default=str(resource("icon.ico")))
        except Exception:
            pass
        self._build()
        dark_titlebar(root)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<Control-n>", lambda e: self.add_games())
        root.bind("<Control-f>", lambda e: self.search.focus_set())
        root.report_callback_exception = self._crash
        self.dock = Dock(self)
        if instance_sock is not None:
            threading.Thread(target=self._listen, args=(instance_sock,), daemon=True).start()
        self.refresh()
        if self.lib.settings["dock"]:
            self.dock.show()
        if not (bar_only and self.lib.settings["dock"]):
            self.show()
        self._drain()
        if not updater.disabled():
            threading.Thread(target=self._update_loop, daemon=True).start()
        core.log(f"시작 (v{VERSION}, 카테고리 {len(self.lib.categories)}개, 게임 {len(self.lib.games)}개)")

    def px(self, n: float) -> int:
        return round(n * self.scale)

    def _crash(self, *exc):
        import traceback
        core.log("오류: " + "".join(traceback.format_exception(*exc)))
        self.toast("문제가 생겼어요. 다시 시도해 주세요.")

    def _drain(self):
        try:
            while True:
                self.calls.get_nowait()()
        except queue.Empty:
            pass
        finally:
            self.root.after(150, self._drain)

    def _listen(self, srv):
        while True:
            try:
                conn, _ = srv.accept()
                conn.settimeout(2)
                try:
                    want = conn.recv(8)
                finally:
                    conn.close()
                if want == b"show":
                    self.calls.put(self.show)
            except TimeoutError:
                continue
            except OSError:
                return

    def screen(self) -> tuple:
        """(x, y, w, h) of the main screen without the taskbar."""
        return win.work_area() or (0, 0, self.root.winfo_screenwidth(), self.root.winfo_screenheight())

    def show(self):
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def close(self):
        """The X button: with the bar on, only the window goes away."""
        if self.lib.settings["dock"]:
            self.root.withdraw()
        else:
            self.quit()

    def quit(self):
        if self.update_file and self.lib.settings["auto_update"]:
            updater.install(self.update_file)
        self.root.destroy()

    # ------------------------------------------------------------ settings and updates

    def settings_menu(self, x, y):
        m = self._new_menu()
        m.configure(selectcolor=ACCENT)
        self.flags = {                           # Tk forgets the check marks if these are not kept
            "autostart": tk.BooleanVar(value=win.autostart()),
            "dock": tk.BooleanVar(value=self.lib.settings["dock"]),
            "auto_update": tk.BooleanVar(value=self.lib.settings["auto_update"]),
        }
        m.add_checkbutton(label="컴퓨터를 켤 때 같이 켜기", variable=self.flags["autostart"], command=self._set_autostart)
        m.add_checkbutton(label="바탕화면 아래에 보이기", variable=self.flags["dock"], command=self._set_dock)
        m.add_checkbutton(label="자동 업데이트", variable=self.flags["auto_update"],
                          command=lambda: self.lib.set("auto_update", self.flags["auto_update"].get()))
        m.add_command(label="업데이트 확인", command=self.check_update)
        m.add_separator()
        m.add_command(label=f"버전 {VERSION}", state="disabled")
        m.add_command(label=f"{core.APP_NAME} 끄기", command=self.quit)
        try:
            m.tk_popup(x, y)
        finally:
            m.grab_release()

    def _set_autostart(self):
        on = self.flags["autostart"].get()
        if getattr(sys, "frozen", False):
            command = f'"{sys.executable}" --bar'
        else:
            command = f'"{sys.executable}" "{Path(__file__).resolve()}" --bar'
        if win.set_autostart(on, command):
            self.toast("이제 컴퓨터를 켜면 같이 켜져요" if on else "이제 컴퓨터를 켜도 저절로 켜지지 않아요")
        else:
            self.toast("설정을 바꾸지 못했어요")

    def _set_dock(self):
        on = self.flags["dock"].get()
        self.lib.set("dock", on)
        if on:
            self.dock.show()
        else:
            self.dock.hide()
            self.show()                          # otherwise nothing would be left on the screen

    def _update_loop(self):
        time.sleep(updater.FIRST_CHECK)
        while True:
            if self.lib.settings["auto_update"] and not self.update_file:
                try:
                    info = updater.check(VERSION)
                    # an installer that did not work twice would otherwise restart the app forever
                    if info and self.lib.settings.get("update_tries", {}).get(info["version"], 0) < 2:
                        self.update_file, self.update_version = updater.download(info), info["version"]
                        self.calls.put(self._auto_install)
                except Exception as e:
                    core.log(f"업데이트 확인 실패: {e}")
            time.sleep(updater.CHECK_EVERY)

    def _auto_install(self):
        """Install when nobody would notice: only the bar is on and no full-screen game is running."""
        if not self.update_file or not self.lib.settings["auto_update"]:
            return
        if self.lib.settings["dock"] and not self.root.winfo_viewable() and not self.root.grab_current() \
                and not win.busy():
            n = self.lib.settings.get("update_tries", {}).get(self.update_version, 0)
            self.lib.set("update_tries", {self.update_version: n + 1})
            path, self.update_file = self.update_file, None
            updater.install(path, "/BAR")
        else:
            self.root.after(60000, self._auto_install)

    def check_update(self):
        self.toast("새 버전이 있는지 확인하는 중…")

        def work():
            try:
                info = updater.check(VERSION)
            except Exception as e:
                core.log(f"업데이트 확인 실패: {e}")
                self.calls.put(lambda: self.message("업데이트를 확인하지 못했어요", "인터넷 연결을 확인하고 조금 뒤에 다시 눌러 주세요."))
                return
            self.calls.put(lambda: self._offer_update(info))
        threading.Thread(target=work, daemon=True).start()

    def _offer_update(self, info):
        if not info:
            self.message("최신 버전이에요", f"지금 쓰는 버전: {VERSION}")
            return
        if not self.confirm(f"새 버전({info['version']})이 나왔어요", "지금 업데이트할까요? 정리해 둔 게임은 그대로 있어요.",
                            "업데이트", danger=False):
            return
        self.toast("업데이트를 받는 중…", 60000)
        after = "/SHOW" if self.root.winfo_viewable() else "/BAR"

        def work():
            try:
                ok = updater.install(updater.download(info), after)
            except Exception as e:
                core.log(f"업데이트 받기 실패: {e}")
                ok = False
            if not ok:
                self.calls.put(lambda: self.message("업데이트를 하지 못했어요", "조금 뒤에 다시 해 주세요."))
        threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------------------ layout

    def _build(self):
        px, r = self.px, self.root
        head = tk.Frame(r, bg=HEAD, height=px(62))
        head.pack(fill="x")
        head.pack_propagate(False)
        try:
            im = Image.open(resource("assets/mark.png")).resize((px(34), px(34)), Image.LANCZOS)
            self.logo = ImageTk.PhotoImage(im)
            tk.Label(head, image=self.logo, bg=HEAD).pack(side="left", padx=(px(20), px(10)))
        except OSError:
            self.logo = None
        tk.Label(head, text=core.APP_NAME, font=self.f_title, fg=TEXT, bg=HEAD).pack(side="left")
        gear = FlatButton(head, self, "설정", lambda: self.settings_menu(gear.winfo_rootx(), gear.winfo_rooty() + gear.winfo_height()))
        gear.pack(side="right", padx=(px(8), px(20)))
        FlatButton(head, self, "+ 게임 추가", self.add_games, accent=True).pack(side="right", padx=(px(8), 0))
        FlatButton(head, self, "+ 카테고리 추가", self.add_category).pack(side="right")

        self.search_box = tk.Frame(head, bg=BTN, highlightthickness=1, highlightbackground=LINE, highlightcolor=ACCENT)
        self.query = tk.StringVar()
        self.search = tk.Entry(self.search_box, textvariable=self.query, font=self.f_norm, bg=BTN, fg=TEXT,
                               insertbackground=TEXT, relief="flat", bd=0, width=24, highlightthickness=0)
        self.search.pack(side="left", padx=px(12), pady=px(8))
        self.hint = tk.Label(self.search_box, text="게임 찾기 (초성도 돼요)", font=self.f_norm, bg=BTN, fg=MUTED, cursor="xterm")
        self.hint.place(x=px(11), rely=0.5, anchor="w")
        self.hint.bind("<Button-1>", lambda e: self.search.focus_set())
        self.query.trace_add("write", lambda *a: self._searched())
        self.search.bind("<Return>", lambda e: self.shown and self.query.get().strip() and self.play(self.shown[0]["id"]))
        self.search.bind("<Escape>", lambda e: self.query.set(""))
        tk.Frame(r, bg=LINE, height=1).pack(fill="x")

        self.band = tk.Canvas(r, bg=BG, highlightthickness=0, height=1)
        self.body = tk.Frame(r, bg=BG)
        self.body.pack(fill="both", expand=True)
        self.grid = tk.Canvas(self.body, bg=BG, highlightthickness=0, yscrollincrement=1)
        self.sbar = tk.Canvas(self.body, bg=BG, highlightthickness=0, width=px(12))
        self.sbar.pack(side="right", fill="y")
        self.grid.pack(side="left", fill="both", expand=True)
        self.grid.configure(yscrollcommand=self._scrolled)
        self.empty = tk.Frame(self.body, bg=BG)
        self.toast_lbl = tk.Label(r, font=self.f_bold, bg="#2b333c", fg=TEXT, padx=px(18), pady=px(10))

        self.band.bind("<Configure>", lambda e: self.draw_band())
        self.grid.bind("<Configure>", lambda e: self.draw_grid())
        for cv in (self.band, self.grid):
            cv.bind("<Motion>", self._motion)
            cv.bind("<Leave>", lambda e: self._set_hover(None))
            cv.bind("<ButtonRelease-1>", self._click)
            cv.bind("<ButtonRelease-3>", self._menu)
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.root.bind_all(seq, self._wheel)
        self.sbar.bind("<Button-1>", self._bar_drag)
        self.sbar.bind("<B1-Motion>", self._bar_drag)
        self.cells, self.tiles = [], []
        self.top_frac = (0.0, 1.0)

    # ------------------------------------------------------------ drawing

    def refresh(self):
        """Redraw everything after the library changed."""
        blank = not self.lib.games and not self.lib.categories
        if self.current and not self.lib.category(self.current):
            self.current = ""
        if blank:
            self.band.pack_forget()
        elif not self.band.winfo_manager():
            self.band.pack(fill="x", before=self.body, padx=self.px(20), pady=(self.px(18), 0))
        if self.lib.games:
            if not self.search_box.winfo_manager():
                self.search_box.pack(side="right", padx=self.px(14))
        else:
            self.search_box.pack_forget()
            if self.query.get():
                self.query.set("")
        self.shown = self.lib.pick(self.current, self.query.get())
        self.draw_band()
        self.draw_grid()
        self._draw_empty()
        self.dock.draw()

    def _searched(self):
        if self.query.get():
            self.hint.place_forget()
        else:
            self.hint.place(x=self.px(11), rely=0.5, anchor="w")
        self.shown = self.lib.pick(self.current, self.query.get())
        self.grid.yview_moveto(0)
        self.draw_grid()
        self._draw_empty()

    def _draw_empty(self):
        """What to say when there is nothing to show, and the button that fixes it."""
        for w in self.empty.winfo_children():
            w.destroy()
        if self.shown:
            self.empty.place_forget()
            return
        px = self.px
        q = self.query.get().strip()
        cat = self.lib.category(self.current)
        if q:
            title, sub = f"'{q}' 게임이 없어요", "다른 이름으로 찾아 보세요."
        elif not self.lib.games and not self.lib.categories:
            title, sub = "아직 비어 있어요", "카테고리를 만들고, 좋아하는 게임을 골라서 채워 보세요."
        elif cat:
            title, sub = f"{cat['name']}에 게임이 없어요", "여기에 넣을 게임을 골라 주세요."
        else:
            title, sub = "아직 게임이 없어요", "바탕화면 바로가기나 게임 실행 파일을 고르면 여기에 올라와요."
        tk.Label(self.empty, text=title, font=self.f_big, bg=BG, fg=TEXT).pack()
        tk.Label(self.empty, text=sub, font=self.f_norm, bg=BG, fg=MUTED).pack(pady=(px(8), px(22)))
        if not q:
            row = tk.Frame(self.empty, bg=BG)
            row.pack()
            if not self.lib.categories:
                FlatButton(row, self, "+ 카테고리 추가", self.add_category, pad=(20, 12)).pack(side="left", padx=px(5))
            FlatButton(row, self, "+ 게임 추가", self.add_games, accent=True, pad=(20, 12)).pack(side="left", padx=px(5))
        self.empty.place(relx=0.5, rely=0.44, anchor="center")

    def _image(self, g):
        """The saved PIL picture of a game, or None."""
        p = self.lib.image_path(g)
        if p is None:
            return None
        if p.name not in self.images:
            try:
                with Image.open(p) as im:
                    self.images[p.name] = im.convert("RGBA")
            except OSError:
                self.images[p.name] = None
        return self.images[p.name]

    def _photo(self, key, make):
        if key not in self.photos:
            if len(self.photos) > 600:
                self.photos.clear()              # canvases are redrawn right after, so nothing vanishes
            self.photos[key] = ImageTk.PhotoImage(make())
        return self.photos[key]

    def _ellipsis(self, text, fnt, width):
        if fnt.measure(text) <= width:
            return text
        while text and fnt.measure(text + "…") > width:
            text = text[:-1]
        return text.rstrip() + "…"

    def draw_band(self):
        cv, px = self.band, self.px
        cv.delete("all")
        self.tiles = []
        width = cv.winfo_width()
        if width < 50 or not cv.winfo_manager():
            return
        items = [{"id": "", "name": "전체", "color": ALL_COLOR}] + self.lib.categories
        gap, tile_h = px(8), px(84)
        per_row = max(3, (width + gap) // (px(150) + gap))
        per_row = min(per_row, max(len(items), 5))
        rows = math.ceil(len(items) / per_row)
        w = (width - gap * (per_row - 1)) // per_row
        need = rows * tile_h + (rows - 1) * gap
        if int(cv.cget("height")) != need:
            cv.configure(height=need)
        keep = []
        for i, c in enumerate(items):
            x, y = (i % per_row) * (w + gap), (i // per_row) * (tile_h + gap)
            inside = self.lib.pick(c["id"])
            on, hov = c["id"] == self.current, self.hover == ("cat", c["id"])
            ph = self._tile(c, inside, w, tile_h, hov)
            keep.append(ph)
            cv.create_image(x, y, image=ph, anchor="nw")
            cv.create_text(x + px(14), y + px(13), anchor="nw", font=self.f_tile, fill="#ffffff",
                           text=self._ellipsis(c["name"], self.f_tile, w - px(28)))
            cv.create_text(x + px(14), y + px(40), anchor="nw", font=self.f_small, fill="#ffffff", text=f"{len(inside)}개")
            if on:
                cv.create_rectangle(x + px(14), y + tile_h - px(12), x + px(42), y + tile_h - px(8), fill="#ffffff", width=0)
            if hov and c["id"]:
                self._dots(cv, x + w - px(22), y + px(20))
            self.tiles.append((x, y, x + w, y + tile_h, c["id"]))
        cv.photo_refs = keep

    def _tile(self, c, inside, w, h, hov):
        """The picture of a category tile, with the first game in it that has a picture."""
        first = next((g for g in inside if g.get("image")), None)
        art = self._image(first) if first else None
        custom, lift = bool(first and first.get("custom")), 0.10 if hov else 0.0
        key = ("tile", c["color"], first and first["image"], w, h, lift)
        return self._photo(key, lambda: rounded(tile_picture(c["color"], art, custom, w, h, lift), self.px(8), BG))

    def _game(self, g, w, h, hov):
        key = ("game", g["id"], g.get("image"), g["name"][:1], w, h, hov)
        return self._photo(key, lambda: self._card(g, w, h, hov))

    def _dots(self, cv, x, y):
        """The ⋯ menu button."""
        r, d = self.px(12), self.px(5)
        cv.create_oval(x - r, y - r, x + r, y + r, fill="#14181d", outline="")
        for k in (-1, 0, 1):
            s = max(1, self.px(1.5))
            cv.create_oval(x + k * d - s, y - s, x + k * d + s, y + s, fill="#ffffff", outline="")

    def _grid_size(self):
        px, width = self.px, self.grid.winfo_width()
        pad, gap = px(20), px(14)
        inner = max(px(100), width - pad - px(8))
        cols = max(2, (inner + gap) // (px(150) + gap))
        w = min((inner - gap * (cols - 1)) // cols, px(210))
        return pad, gap, cols, w, round(w * 0.92), px(40)

    def draw_grid(self):
        """Only the rows on screen are drawn, so hundreds of games stay quick."""
        cv, px = self.grid, self.px
        cv.delete("all")
        self.cells = []
        if cv.winfo_width() < 50:
            return
        pad, gap, cols, w, ih, th = self._grid_size()
        row_h, top = ih + th + gap, px(18)
        rows = math.ceil(len(self.shown) / cols)
        total = max(top * 2 + rows * row_h, cv.winfo_height())
        cv.configure(scrollregion=(0, 0, cv.winfo_width(), total))
        y0 = cv.canvasy(0)
        first = max(0, int((y0 - top) // row_h))
        last = min(rows, int((y0 + cv.winfo_height() - top) // row_h) + 1)
        keep = []
        for i in range(first * cols, min(len(self.shown), last * cols)):
            g = self.shown[i]
            x, y = pad + (i % cols) * (w + gap), top + (i // cols) * row_h
            hov = self.hover == ("game", g["id"])
            ph = self._game(g, w, ih, hov)
            keep.append(ph)
            cv.create_image(x, y, image=ph, anchor="nw")
            if hov:
                self._dots(cv, x + w - px(20), y + px(20))
            cv.create_text(x + px(2), y + ih + px(9), anchor="nw", font=self.f_bold, fill=TEXT,
                           text=self._ellipsis(g["name"], self.f_bold, w - px(4)))
            self.cells.append((x, y, x + w, y + ih + th - px(8), g["id"]))
        cv.photo_refs = keep

    def _card(self, g, w, h, hov):
        im = game_picture(self._image(g), bool(g.get("custom")), g["name"], w, h, self.font_path)
        if hov:
            im = Image.blend(im, Image.new("RGB", im.size, (0, 0, 0)), 0.35)
            k, r = 3, self.px(26)
            big = Image.new("L", (r * 2 * k, r * 2 * k), 0)
            ImageDraw.Draw(big).ellipse((0, 0, r * 2 * k - 1, r * 2 * k - 1), fill=255)
            tri = Image.new("L", big.size, 0)
            c = r * k
            ImageDraw.Draw(tri).polygon([(c - c * 0.28, c - c * 0.42), (c - c * 0.28, c + c * 0.42), (c + c * 0.46, c)], fill=255)
            at = (w // 2 - r, h // 2 - r)
            im.paste(rgb(ACCENT), at, big.resize((r * 2, r * 2), Image.LANCZOS))
            im.paste(rgb(ON_ACCENT), at, tri.resize((r * 2, r * 2), Image.LANCZOS))
        return rounded(im, self.px(10), BG)

    # ------------------------------------------------------------ scrolling

    def _scrolled(self, a, b):
        a, b = float(a), float(b)
        moved = (a, b) != self.top_frac
        self.top_frac = (a, b)
        self.sbar.delete("all")
        if b - a < 0.999:
            h, w = self.sbar.winfo_height(), self.sbar.winfo_width()
            size = max(self.px(36), (b - a) * h)
            y = (h - size) * a / max(1e-6, 1 - (b - a))
            self.sbar.create_rectangle(self.px(3), y, w - self.px(3), y + size, fill="#39424c", width=0)
        if moved and not getattr(self, "_redraw", None):
            self._redraw = self.root.after_idle(self._scroll_redraw)

    def _scroll_redraw(self):
        self._redraw = None
        self.draw_grid()

    def _bar_drag(self, e):
        a, b = self.top_frac
        self.grid.yview_moveto(max(0, e.y / max(1, self.sbar.winfo_height()) - (b - a) / 2))

    def _wheel(self, e):
        if not str(e.widget).startswith((str(self.grid), str(self.band), str(self.empty), str(self.sbar))):
            return                               # the bar and the dialogs scroll by themselves
        if self.root.grab_current() or self.top_frac[1] - self.top_frac[0] >= 0.999:
            return
        step = -1 if e.num == 4 or e.delta > 0 else 1
        times = max(1, abs(e.delta) // 120) if e.delta else 1
        self.grid.yview_scroll(step * times * self.px(90), "units")

    # ------------------------------------------------------------ mouse

    def _hit(self, e):
        """(kind, id, on the ⋯ button) under the mouse."""
        kind, boxes = ("cat", self.tiles) if e.widget is self.band else ("game", self.cells)
        x, y = e.widget.canvasx(e.x), e.widget.canvasy(e.y)
        for x1, y1, x2, y2, i in boxes:
            if x1 <= x < x2 and y1 <= y < y2:
                off = self.px(22 if kind == "cat" else 20)
                dots = abs(x - (x2 - off)) <= self.px(14) and abs(y - (y1 + self.px(20))) <= self.px(14)
                return kind, i, dots and not (kind == "cat" and not i)
        return None

    def _set_hover(self, h):
        if h == self.hover:
            return
        old, self.hover = self.hover, h
        kinds = {x[0] for x in (old, h) if x}
        if "cat" in kinds:
            self.draw_band()
        if "game" in kinds:
            self.draw_grid()

    def _motion(self, e):
        hit = self._hit(e)
        e.widget.configure(cursor="hand2" if hit else "")
        self._set_hover(hit[:2] if hit else None)

    def _click(self, e):
        hit = self._hit(e)
        if not hit:
            return
        kind, i, dots = hit
        if dots:
            self._menu(e)
        elif kind == "game":
            self.play(i)
        else:
            self.current = i
            self.grid.yview_moveto(0)
            self.refresh()

    def _popup(self, e, menu):
        try:
            menu.tk_popup(e.x_root, e.y_root)
        finally:
            menu.grab_release()

    def _new_menu(self, parent=None):
        return tk.Menu(parent or self.root, tearoff=0, bg=BTN, fg=TEXT, activebackground="#2f4a2a",
                       activeforeground=TEXT, disabledforeground=MUTED, font=self.f_norm, bd=0, relief="flat")

    def _menu(self, e, hit=None):
        hit = hit or self._hit(e)
        if not hit:
            return
        kind, i, _ = hit
        m = self._new_menu()
        if kind == "game":
            g = self.lib.game(i)
            m.add_command(label="게임 켜기", command=lambda: self.play(i))
            m.add_separator()
            m.add_command(label="이름 바꾸기", command=lambda: self.rename_game(i))
            m.add_command(label="그림 바꾸기", command=lambda: self.change_image(i))
            sub = self._new_menu(m)
            for c in self.lib.categories:
                here = " ✓" if g.get("category") == c["id"] else ""
                sub.add_command(label=c["name"] + here, command=lambda c=c: self.move_game(i, c["id"]))
            if self.lib.categories:
                sub.add_separator()
            if g.get("category"):
                sub.add_command(label="카테고리에서 빼기", command=lambda: self.move_game(i, ""))
            sub.add_command(label="+ 새 카테고리", command=lambda: self.move_to_new(i))
            m.add_cascade(label="카테고리 옮기기", menu=sub)
            m.add_command(label="맨 앞으로", command=lambda: (self.lib.move_first(i), self.refresh()))
            m.add_separator()
            m.add_command(label="목록에서 빼기", command=lambda: self.remove_game(i))
        elif i:
            m.add_command(label="이름 바꾸기", command=lambda: self.rename_category(i))
            m.add_command(label="색 바꾸기", command=lambda: self.recolor_category(i))
            m.add_command(label="앞으로 옮기기", command=lambda: (self.lib.move_category(i, -1), self.refresh()))
            m.add_command(label="뒤로 옮기기", command=lambda: (self.lib.move_category(i, 1), self.refresh()))
            m.add_separator()
            m.add_command(label="카테고리 지우기", command=lambda: self.remove_category(i))
        else:
            return
        self._popup(e, m)

    # ------------------------------------------------------------ dialogs

    def toast(self, text, ms=2600):
        if not self.root.winfo_viewable():
            self.dock.toast(text, ms)
            return
        self.toast_lbl.configure(text=text)
        self.toast_lbl.place(relx=0.5, rely=1.0, y=-self.px(28), anchor="s")
        self.toast_lbl.lift()
        if self.toast_job:
            self.root.after_cancel(self.toast_job)
        self.toast_job = self.root.after(ms, self.toast_lbl.place_forget)

    def ask_text(self, title, note, value="", ok="확인"):
        d = Dialog(self, title)
        if note:
            d.note(note)
        box = tk.Frame(d, bg=BTN, highlightthickness=1, highlightbackground=LINE, highlightcolor=ACCENT)
        box.pack(fill="x", pady=(self.px(14), 0))
        var = tk.StringVar(value=value)
        e = tk.Entry(box, textvariable=var, font=self.f_norm, bg=BTN, fg=TEXT, insertbackground=TEXT,
                     relief="flat", bd=0, width=36, highlightthickness=0)
        e.pack(fill="x", padx=self.px(12), pady=self.px(9))
        e.select_range(0, "end")
        e.icursor("end")

        def submit(*_):
            if var.get().strip():
                d.done(var.get().strip())
        e.bind("<Return>", submit)
        d.buttons(dict(text=ok, command=submit, accent=True), dict(text="취소", command=d.destroy))
        return d.run(e)

    def confirm(self, title, note, ok, danger=True):
        d = Dialog(self, title)
        d.note(note)
        d.buttons(dict(text=ok, command=lambda: d.done(True), danger=danger, accent=not danger), dict(text="취소", command=d.destroy))
        return bool(d.run())

    def message(self, title, note):
        d = Dialog(self, title)
        d.note(note)
        d.buttons(dict(text="확인", command=d.destroy, accent=True))
        d.run()

    def ask_category(self, count):
        """Where new games go. A category id, '' for none, or None when cancelled."""
        d = Dialog(self, "어디에 넣을까요?")
        d.note(f"고른 게임 {count}개를 넣을 카테고리를 눌러 주세요.")
        area = tk.Frame(d, bg=CARD)
        area.pack(fill="x", pady=(self.px(14), 0))
        cols = 2 if len(self.lib.categories) < 9 else 3
        for i, c in enumerate(self.lib.categories):
            name = self._ellipsis(c["name"], self.f_bold, self.px(150))
            b = FlatButton(area, self, name, lambda c=c: d.done(c["id"]), pad=(14, 11), bg=c["color"])
            b.hover = "#%02x%02x%02x" % mix(rgb(c["color"]), (255, 255, 255), 0.12)
            b.configure(fg="#ffffff")
            b.grid(row=i // cols, column=i % cols, sticky="ew", padx=self.px(3), pady=self.px(3))
        for k in range(cols):
            area.columnconfigure(k, weight=1, uniform="c", minsize=self.px(180))

        def new():
            d.grab_release()
            d.withdraw()
            c = self.add_category(select=False)
            d.done(c["id"]) if c else d.destroy()
        d.buttons(dict(text="카테고리 없이 넣기", command=lambda: d.done("")), dict(text="+ 새 카테고리", command=new))
        return d.run()

    # ------------------------------------------------------------ actions

    def add_category(self, select=True):
        name = self.ask_text("카테고리 추가", "예: FPS, RPG, 친구랑 하는 게임", ok="추가")
        if not name:
            return None
        c = self.lib.add_category(name)
        if select:
            self.current = c["id"]
            self.query.set("")
        self.refresh()
        return c

    def add_games(self, cat=None):
        paths = win.desktop_games()
        chosen = DesktopPicker(self, paths).run() if paths else "browse"
        if chosen == "browse":
            chosen = win.pick_games(win.top_window(self.root) if self.root.winfo_viewable() else 0)
        self.import_files(chosen or [], cat)

    def import_files(self, paths, cat=None):
        """Put the picked files on the shelf."""
        good = [p for p in paths if Path(p).suffix.lower() in core.PLAYABLE]
        if not good:
            if paths:
                self.message("추가할 수 없는 파일이에요", "게임 바로가기(.lnk, .url)나 실행 파일(.exe)을 골라 주세요.")
            return
        cat = self.current if cat is None else cat
        if not cat and self.lib.categories:
            cat = self.ask_category(len(good))
            if cat is None:
                return
        new, old, failed = [], [], []
        for p in good:
            try:
                g, is_new = self.lib.add_game(p, cat, core.guess_name(p, win.product_name(p)))
            except OSError as e:
                core.log(f"추가 실패: {p}: {e}")
                failed.append(p)
                continue
            (new if is_new else old).append(g)
            if is_new:
                icon = win.game_icon(p)
                if icon is not None:
                    self.lib.set_image(g["id"], icon, custom=False)
        self.query.set("")
        self.refresh()
        if new:
            self.root.update_idletasks()
            self.grid.yview_moveto(1.0)
        if failed:
            self.toast(f"{len(failed)}개는 읽지 못해서 못 넣었어요.")
        elif new:
            self.toast(f"{new[0]['name']} 추가했어요" if len(new) == 1 else f"게임 {len(new)}개 추가했어요")
        elif old:
            self.toast("이미 있는 게임이에요")

    def play(self, gid):
        g = self.lib.game(gid)
        if not g or time.time() - self.started.get(gid, 0) < 3:     # a double click must not start it twice
            return
        self.started[gid] = time.time()
        problem = win.launch(g["launch"])
        if problem:
            self.started.pop(gid)
            self.message(f"{g['name']}", problem)
        else:
            self.toast(f"{g['name']} 켜는 중…")

    def rename_game(self, gid):
        name = self.ask_text("이름 바꾸기", "", self.lib.game(gid)["name"], ok="바꾸기")
        if name:
            self.lib.edit_game(gid, name=name)
            self.refresh()

    def move_game(self, gid, cid):
        self.lib.edit_game(gid, category=cid)
        self.refresh()

    def move_to_new(self, gid):
        c = self.add_category(select=False)
        if c:
            self.move_game(gid, c["id"])

    def change_image(self, gid):
        p = filedialog.askopenfilename(parent=self.root, title="그림 고르기", filetypes=[
            ("그림", "*.png *.jpg *.jpeg *.webp *.bmp *.gif *.ico"), ("모든 파일", "*.*")])
        if not p:
            return
        try:
            with Image.open(p) as im:
                im = im.convert("RGBA")
        except Exception:
            self.message("그림을 열 수 없어요", "PNG나 JPG 파일을 골라 주세요.")
            return
        im.thumbnail((900, 900), Image.LANCZOS)
        self.lib.set_image(gid, im, custom=True)
        self.refresh()

    def remove_game(self, gid):
        g = self.lib.game(gid)
        if self.confirm(f"{g['name']}을(를) 목록에서 뺄까요?", "Maeshil Game 목록에서만 빠지고, 게임은 PC에서 지워지지 않아요.", "빼기"):
            self.lib.remove_game(gid)
            self.refresh()

    def rename_category(self, cid):
        name = self.ask_text("카테고리 이름 바꾸기", "", self.lib.category(cid)["name"], ok="바꾸기")
        if name:
            self.lib.edit_category(cid, name=name)
            self.refresh()

    def recolor_category(self, cid):
        d = Dialog(self, "색 고르기")
        area = tk.Frame(d, bg=CARD)
        area.pack(pady=(self.px(14), 0))
        for i, color in enumerate(core.PALETTE):
            b = FlatButton(area, self, "      ", lambda c=color: d.done(c), pad=(14, 14), bg=color)
            b.hover = "#%02x%02x%02x" % mix(rgb(color), (255, 255, 255), 0.15)
            b.grid(row=i // 4, column=i % 4, padx=self.px(4), pady=self.px(4))
        color = d.run()
        if color:
            self.lib.edit_category(cid, color=color)
            self.refresh()

    def remove_category(self, cid):
        c = self.lib.category(cid)
        n = len(self.lib.pick(cid))
        note = f"안에 있는 게임 {n}개는 지워지지 않고 '전체'에 남아요." if n else "이 카테고리는 비어 있어요."
        if self.confirm(f"{c['name']} 카테고리를 지울까요?", note, "지우기"):
            self.lib.remove_category(cid)
            self.refresh()


def main():
    bar_only = "--bar" in sys.argv[1:]           # how Windows starts it after login
    win.dpi_aware()
    sock = claim_single_instance(show=not bar_only)
    if sock is None:
        return
    root = tk.Tk()
    App(root, sock, bar_only)
    root.mainloop()


if __name__ == "__main__":
    main()
