"""MSHLbar GUI: a bar on the desktop, empty at first, that the user fills with their own
categories and games."""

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

import mshlbar_core as core
import mshlbar_update as updater
import mshlbar_win as win

VERSION = "0.4.0"
INSTANCE_PORT = 47394          # 47392 and 47393 belong to 매실락

BG = "#0d0f12"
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
    """The listening socket, or None after asking the app that is already on to show its bar."""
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
    """Small dark window in the middle of the screen. result stays None when it is closed."""

    def __init__(self, app, title):
        super().__init__(app.root, bg=CARD, padx=app.px(24), pady=app.px(20))
        self.withdraw()
        self.app, self.result = app, None
        self.title(title)
        self.resizable(False, False)
        self.attributes("-topmost", True)
        self.bind("<Escape>", lambda e: self.destroy())
        tk.Label(self, text=title, font=app.f_title, bg=CARD, fg=TEXT, anchor="w").pack(fill="x")

    def note(self, text, width=360):
        tk.Label(self, text=text, font=self.app.f_norm, bg=CARD, fg=MUTED, anchor="w", justify="left",
                 wraplength=self.app.px(width)).pack(fill="x", pady=(self.app.px(6), 0))

    def text_box(self, var):
        px = self.app.px
        box = tk.Frame(self, bg=BTN, highlightthickness=1, highlightbackground=LINE, highlightcolor=ACCENT)
        box.pack(fill="x", pady=(px(14), 0))
        e = tk.Entry(box, textvariable=var, font=self.app.f_norm, bg=BTN, fg=TEXT, insertbackground=TEXT,
                     relief="flat", bd=0, width=36, highlightthickness=0)
        e.pack(fill="x", padx=px(12), pady=px(9))
        return e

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
        self.note("바탕화면에 있는 것들이에요. 추가할 게임을 눌러 주세요. 여러 개도 돼요.", 540)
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


class Finder(Dialog):
    """Type a part of a name, then Enter or a click starts the game."""

    COLS, ROWS = 5, 2

    def __init__(self, app):
        super().__init__(app, "게임 찾기")
        px = app.px
        self.note("이름이나 초성을 쳐 보세요. Enter를 누르면 맨 앞 게임이 켜져요.", 640)
        self.query = tk.StringVar()
        self.entry = self.text_box(self.query)
        self.entry.bind("<Return>", lambda e: self.found and self.done(self.found[0]["id"]))
        self.cw, self.ch = px(138), px(130)
        self.cv = tk.Canvas(self, bg=CARD, highlightthickness=0, width=self.cw * self.COLS, height=self.ch * self.ROWS)
        self.cv.pack(pady=(px(14), 0))
        self.cv.bind("<Motion>", self._motion)
        self.cv.bind("<ButtonRelease-1>", self._click)
        self.query.trace_add("write", lambda *a: self._draw())
        self.found, self.hover = [], None
        self._draw()

    def _draw(self):
        app, px, cv = self.app, self.app.px, self.cv
        self.found = app.lib.pick("", self.query.get())
        self.refs = []
        cv.delete("all")
        w, h = px(128), px(94)
        for i, g in enumerate(self.found[:self.COLS * self.ROWS]):
            x, y = (i % self.COLS) * self.cw + px(5), (i // self.COLS) * self.ch
            self.refs.append(app._game(g, w, h, i == self.hover, CARD))
            cv.create_image(x, y, image=self.refs[-1], anchor="nw")
            cv.create_text(x + w // 2, y + h + px(14), font=app.f_small, fill=TEXT,
                           text=app._ellipsis(g["name"], app.f_small, w - px(6)))
        if not self.found:
            cv.create_text(self.cw * self.COLS // 2, self.ch // 2, font=app.f_norm, fill=MUTED,
                           text=f"'{self.query.get().strip()}' 게임이 없어요")

    def _at(self, e):
        i = e.y // self.ch * self.COLS + e.x // self.cw
        return i if 0 <= e.x < self.cw * self.COLS and i < min(len(self.found), self.COLS * self.ROWS) else None

    def _motion(self, e):
        i = self._at(e)
        self.cv.configure(cursor="" if i is None else "hand2")
        if i != self.hover:
            self.hover = i
            self._draw()

    def _click(self, e):
        i = self._at(e)
        if i is not None:
            self.done(self.found[i]["id"])


# ---------------------------------------------------------------- the bar on the desktop

class Dock:
    """The bar along the bottom of the desktop, like the launcher in a PC방: categories in a strip,
    the games of the chosen one above it. It lies behind other windows and never takes the focus.
    Hidden, only a small handle stays in the corner, so the icons under the bar can be used."""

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
        self.hidden, self.raised, self.place = False, False, None
        cv = self.cv
        cv.bind("<Motion>", self._motion)
        cv.bind("<Leave>", lambda e: self._set_hover(None))
        cv.bind("<ButtonRelease-1>", self._click)
        cv.bind("<ButtonRelease-3>", self._right)
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            cv.bind(seq, self._wheel)

    def show(self):
        self._follow()
        self.win.deiconify()
        self.win.update_idletasks()
        self._tick()

    def hide(self, hidden: bool = True):
        self.hidden, self.hover = hidden, None
        self.toast_lbl.place_forget()
        self._follow()

    def _tick(self):
        self._follow()
        self.raised = win.keep_on_desktop(win.top_window(self.win), self.raised)
        self.win.after(300, self._tick)

    def height(self) -> int:
        px = self.app.px
        return px(12) + (px(134) if self.app.lib.settings["dock_open"] else 0) + px(72) + px(12)

    def _follow(self):
        """Stay just above the taskbar, also after the screen or the taskbar changed."""
        x, y, w, h = self.app.screen()
        width, height = (self.app.px(84), self.app.px(30)) if self.hidden else (w, self.height())
        place = (x + w - width - (self.app.px(12) if self.hidden else 0), y + h - height, width, height)
        if place != self.place:
            self.place = place
            self.win.geometry("%dx%d+%d+%d" % (width, height, place[0], place[1]))
            self.draw()

    # -- drawing

    def draw(self):
        if not self.place:
            return
        app, px, cv = self.app, self.app.px, self.cv
        if self.cat and not app.lib.category(self.cat):
            self.cat = ""
        cv.delete("all")
        self.boxes, self.refs = [], []
        width, height = self.place[2], self.place[3]
        if self.hidden:
            self._handle(width, height)
            return
        cv.create_rectangle(0, 0, width, max(1, px(1)), fill=LINE, width=0)
        if app.lib.settings["dock_open"]:
            self._games(px(12), px(12), width - px(24))
        size, gap = px(72), px(8)
        y = height - size - px(12)
        controls = [("add", "게임 추가"), ("find", "찾기"), ("set", "설정"), ("hide", "숨기기")]
        right = width - px(12) - len(controls) * (size + gap) + gap
        self._tiles(px(12), y, right - gap * 2 - px(12), size)
        cv.create_rectangle(right - gap * 2, y, width, height, fill=BG, width=0)
        for i, (name, label) in enumerate(controls):
            self._control(right + i * (size + gap), y, size, name, label)

    def _handle(self, w, h):
        """What is left of the hidden bar."""
        px, cv = self.app.px, self.cv
        hov = self.hover == ("ctl", "unhide")
        cv.create_rectangle(0, 0, w - 1, h - 1, fill=BTN_HOVER if hov else CARD, outline=LINE)
        self._chevron(px(20), h // 2, px(6), -1, ACCENT)
        cv.create_text(px(36), h // 2, text="게임", font=self.app.f_bold, fill=TEXT, anchor="w")
        self.boxes = [(0, 0, w, h, "ctl", "unhide")]

    def _chevron(self, cx, cy, a, d, color):
        self.cv.create_line(cx - a, cy - d * a // 2, cx, cy + d * a // 2, cx + a, cy - d * a // 2, fill=color,
                            width=max(1, self.app.px(2)))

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
        elif name == "find":
            r = px(6)
            cv.create_oval(cx - r - px(2), cy - r - px(2), cx + r - px(2), cy + r - px(2), outline=color, width=t)
            cv.create_line(cx + px(3), cy + px(3), cx + a, cy + a, fill=color, width=t)
        elif name == "set":
            for k, knob in ((-1, 3), (0, -3), (1, 1)):
                ly = cy + k * px(6)
                cv.create_line(cx - a, ly, cx + a, ly, fill=color, width=t)
                kx, s = cx + px(knob), px(3)
                cv.create_oval(kx - s, ly - s, kx + s, ly + s, fill=color, outline="")
        else:
            self._chevron(cx, cy, a, 1, color)
        cv.create_text(cx, y + px(54), text=label, font=self.app.f_small, fill=TEXT if hov else MUTED)
        self.boxes.append((x, y, x + size, y + size, "ctl", name))

    def toast(self, text, ms=2600):
        if self.hidden:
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
            c = app.add_category()
            if c:
                self.cat, self.off["cat"] = c["id"], 10 ** 6
                self.draw()
        elif i == "find":
            app.find_game()
        elif i == "set":
            app.settings_menu(e.x_root, e.y_root)
        else:
            self.hide(i == "hide")

    def _fold(self, fold):
        self.app.lib.set("dock_open", not fold)
        self._follow()

    def show_last(self):
        self._scroll("game", 10 ** 6)

    def _scroll(self, kind, by):
        self.off[kind] = max(0, min(self.off[kind] + by, self.room[kind]))
        self.draw()

    def _wheel(self, e):
        if self.hidden:
            return
        tiles = e.y > self.place[3] - self.app.px(84)
        self._scroll("cat" if tiles else "game", (-1 if e.num == 4 or e.delta > 0 else 1) * self.app.px(140))


# ---------------------------------------------------------------- app

class App:
    def __init__(self, root: tk.Tk, instance_sock=None, bar_only: bool = False):
        self.root = root
        root.withdraw()
        self.lib = core.Library()
        self.scale = max(1.0, root.winfo_fpixels("1i") / 96)
        self.photos = {}
        self.images = {}
        self.started = {}
        self.calls = queue.Queue()               # work other threads hand to the window's thread
        self.update_file, self.update_version = None, ""

        fam = "Malgun Gothic" if os.name == "nt" else "WenQuanYi Zen Hei"
        self.fam = fam
        self.font_path = "C:/Windows/Fonts/malgunbd.ttf" if os.name == "nt" else "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"

        def f(size, bold=False):
            return tkfont.Font(family=fam, size=-self.px(size), weight="bold" if bold else "normal")
        self.f_norm, self.f_small, self.f_bold = f(13), f(12), f(13, True)
        self.f_title = f(17, True)

        root.title(core.APP_NAME)
        try:
            root.iconbitmap(default=str(resource("icon.ico")))
        except Exception:
            pass
        root.report_callback_exception = self._crash
        self.dock = Dock(self)
        self.toast = self.dock.toast
        # after an update the bar comes back the way it was; after login it is always there
        if self.lib.settings.get("stay_hidden"):
            self.lib.set("stay_hidden", False)
            self.dock.hide()
        self.dock.show()
        if instance_sock is not None:
            threading.Thread(target=self._listen, args=(instance_sock,), daemon=True).start()
        if not bar_only:
            root.after(400, self.show)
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
        """The user started the app by hand: make sure they can see the bar."""
        self.dock.hide(False)
        self.root.update_idletasks()
        if not self.root.grab_current() and win.covered(win.top_window(self.dock.win)):
            win.show_desktop()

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
            "auto_update": tk.BooleanVar(value=self.lib.settings["auto_update"]),
        }
        m.add_checkbutton(label="컴퓨터를 켤 때 같이 켜기", variable=self.flags["autostart"], command=self._set_autostart)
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
        """Install when nobody would notice: no dialog is open and no full-screen game is running."""
        if not self.update_file or not self.lib.settings["auto_update"]:
            return
        if not self.root.grab_current() and not win.busy():
            n = self.lib.settings.get("update_tries", {}).get(self.update_version, 0)
            self.lib.set("update_tries", {self.update_version: n + 1})
            path, self.update_file = self.update_file, None
            self.lib.set("stay_hidden", self.dock.hidden)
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
        def work():
            try:
                ok = updater.install(updater.download(info), "/BAR")
            except Exception as e:
                core.log(f"업데이트 받기 실패: {e}")
                ok = False
            if not ok:
                self.calls.put(lambda: self.message("업데이트를 하지 못했어요", "조금 뒤에 다시 해 주세요."))
        threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------------------ drawing

    def refresh(self):
        """Redraw after the library changed."""
        self.dock.draw()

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

    def _tile(self, c, inside, w, h, hov):
        """The picture of a category tile, with the first game in it that has a picture."""
        first = next((g for g in inside if g.get("image")), None)
        art = self._image(first) if first else None
        custom, lift = bool(first and first.get("custom")), 0.10 if hov else 0.0
        key = ("tile", c["color"], first and first["image"], w, h, lift)
        return self._photo(key, lambda: rounded(tile_picture(c["color"], art, custom, w, h, lift), self.px(8), BG))

    def _game(self, g, w, h, hov, back=BG):
        key = ("game", g["id"], g.get("image"), g["name"][:1], w, h, hov, back)
        return self._photo(key, lambda: self._card(g, w, h, hov, back))

    def _dots(self, cv, x, y):
        """The ⋯ menu button."""
        r, d = self.px(12), self.px(5)
        cv.create_oval(x - r, y - r, x + r, y + r, fill="#14181d", outline="")
        for k in (-1, 0, 1):
            s = max(1, self.px(1.5))
            cv.create_oval(x + k * d - s, y - s, x + k * d + s, y + s, fill="#ffffff", outline="")

    def _card(self, g, w, h, hov, back):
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
        return rounded(im, self.px(10), back)

    # ------------------------------------------------------------ menus

    def _popup(self, e, menu):
        try:
            menu.tk_popup(e.x_root, e.y_root)
        finally:
            menu.grab_release()

    def _new_menu(self, parent=None):
        return tk.Menu(parent or self.root, tearoff=0, bg=BTN, fg=TEXT, activebackground="#2f4a2a",
                       activeforeground=TEXT, disabledforeground=MUTED, font=self.f_norm, bd=0, relief="flat")

    def _menu(self, e, hit):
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

    def ask_text(self, title, note, value="", ok="확인"):
        d = Dialog(self, title)
        if note:
            d.note(note)
        var = tk.StringVar(value=value)
        e = d.text_box(var)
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
            c = self.add_category()
            d.done(c["id"]) if c else d.destroy()
        d.buttons(dict(text="카테고리 없이 넣기", command=lambda: d.done("")), dict(text="+ 새 카테고리", command=new))
        return d.run()

    # ------------------------------------------------------------ actions

    def find_game(self):
        if not self.lib.games:
            self.toast("아직 게임이 없어요. 먼저 게임을 추가해 주세요.")
            return
        d = Finder(self)
        gid = d.run(d.entry)
        if gid:
            self.play(gid)

    def add_category(self):
        name = self.ask_text("카테고리 추가", "예: FPS, RPG, 친구랑 하는 게임", ok="추가")
        if not name:
            return None
        c = self.lib.add_category(name)
        self.refresh()
        return c

    def add_games(self, cat=""):
        paths = win.desktop_games()
        chosen = DesktopPicker(self, paths).run() if paths else "browse"
        if chosen == "browse":
            chosen = win.pick_games()
        self.import_files(chosen or [], cat)

    def import_files(self, paths, cat=""):
        """Put the picked files on the shelf, in the category if one is given."""
        good = [p for p in paths if Path(p).suffix.lower() in core.PLAYABLE]
        if not good:
            if paths:
                self.message("추가할 수 없는 파일이에요", "게임 바로가기(.lnk, .url)나 실행 파일(.exe)을 골라 주세요.")
            return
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
        self.refresh()
        if new:
            self.dock.show_last()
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
        c = self.add_category()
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
        if self.confirm(f"{g['name']}을(를) 목록에서 뺄까요?", "MSHLbar 목록에서만 빠지고, 게임은 PC에서 지워지지 않아요.", "빼기"):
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
    bar_only = "--bar" in sys.argv[1:]           # how Windows starts it after login: other windows stay
    win.dpi_aware()
    sock = claim_single_instance(show=not bar_only)
    if sock is None:
        return
    moved = core.adopt_old_data()
    root = tk.Tk()
    App(root, sock, bar_only)
    if moved:
        core.log("Maeshil Game에서 쓰던 목록을 가져옴")
    root.mainloop()


if __name__ == "__main__":
    main()
