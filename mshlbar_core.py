"""MSHLbar core: the user's categories and games, and search.

Nothing here touches Windows or the screen, so it can be tested on any OS."""

import json
import os
import re
import shutil
import time
import uuid
from datetime import datetime
from pathlib import Path

APP_NAME = "MSHLbar"
DATA_DIR = Path.home() / ".mshlbar"
OLD_DATA_DIR = Path.home() / ".maeshilgame"      # the app was called Maeshil Game up to 0.3.0
LOG_FILE = DATA_DIR / "log.txt"

# Tile colors, handed out in order to new categories.
PALETTE = ["#1c5fc4", "#6d9a12", "#c9921a", "#6a4fb3", "#1597cf", "#3f9a3a", "#d0682f", "#c0436b"]
SHORTCUTS = {".lnk", ".url"}
PLAYABLE = SHORTCUTS | {".exe", ".bat", ".cmd"}

# dock_open: the bar on the desktop has its row of games
DEFAULT_SETTINGS = {"dock_open": True, "auto_update": True}

# exe files whose name says little about the game
EXE_NAMES = {
    "leagueclient": "리그 오브 레전드", "valorant": "발로란트", "maplestory": "메이플스토리",
    "fifa4zf": "FC 온라인", "suddenattack": "서든어택", "overwatch": "오버워치",
    "tslgame": "배틀그라운드", "lostark": "로스트아크", "dnf": "던전앤파이터",
    "minecraftlauncher": "마인크래프트", "robloxplayerbeta": "로블록스",
    "cs2": "카운터 스트라이크 2", "gta5": "GTA 5",
}


def log(msg: str) -> None:
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {msg}\n")
    except OSError:
        pass


def adopt_old_data(new: Path = None, old: Path = None) -> bool:
    """Brings the list over from the time the app was called Maeshil Game. Call it before anything
    is written to DATA_DIR. The old folder is only left behind when it could not be moved."""
    new, old = Path(new or DATA_DIR), Path(old or OLD_DATA_DIR)
    if (new / "library.json").exists() or not (old / "library.json").is_file():
        return False
    try:
        if new.exists():
            raise OSError("the new folder is already there")
        os.rename(old, new)
    except OSError:
        try:                                     # the list itself comes last: without it this runs again
            shutil.copytree(old, new, dirs_exist_ok=True, ignore=lambda d, _: ["library.json"] if Path(d) == old else [])
            shutil.copyfile(old / "library.json", new / "library.json")
        except OSError as e:
            log(f"옛 목록을 가져오지 못함: {e}")
            return False
    return True


# ---------------------------------------------------------------- search

_CHO = "ㄱㄲㄴㄷㄸㄹㅁㅂㅃㅅㅆㅇㅈㅉㅊㅋㅌㅍㅎ"


def norm(text: str) -> str:
    """Lowercase, without spaces and symbols."""
    return "".join(c for c in (text or "").lower() if c.isalnum())


def _char_match(q: str, t: str, last: bool) -> bool:
    if q == t:
        return True
    ti = ord(t) - 0xAC00
    if not 0 <= ti < 11172:
        return False
    if q in _CHO:                               # ㄹ matches 리, 레, 롤 ...
        return _CHO[ti // 588] == q
    qi = ord(q) - 0xAC00                        # last syllable still being typed: 바라 -> 바람
    return last and 0 <= qi < 11172 and qi % 28 == 0 and qi == ti - ti % 28


def text_match(query: str, text: str) -> int:
    """0 = no, 1 = somewhere inside, 2 = at the start. Understands 초성 (ㄹㄱ -> 리그)."""
    q, t = norm(query), norm(text)
    if not q:
        return 1
    n = len(q)
    for i in range(len(t) - n + 1):
        if all(_char_match(q[j], t[i + j], j == n - 1) for j in range(n)):
            return 2 if i == 0 else 1
    return 0


# ---------------------------------------------------------------- names

def guess_name(path: str, product: str = "") -> str:
    """A title for a picked file. product is the name written inside the exe, if any."""
    base = re.split(r"[\\/]", path)[-1]
    stem, ext = os.path.splitext(base)
    if ext.lower() in SHORTCUTS:
        stem = re.sub(r"\s*-\s*(바로 ?가기|shortcut)(\s*\(\d+\))?$", "", stem, flags=re.I)
        return stem.strip() or base
    if stem.lower() in EXE_NAMES:
        return EXE_NAMES[stem.lower()]
    product = re.sub(r"[™®©]", "", product or "").strip()
    if product and not re.search(r"microsoft|windows|unreal|unity|bootstrap|electron", product, re.I):
        return product
    return stem.strip() or base


# ---------------------------------------------------------------- library

class Library:
    """categories: [{id, name, color}], games: [{id, name, path, launch, category, image, added}]
    path   = the file the user picked
    launch = what we start. Shortcuts are copied into our folder, so the user can clean up
             the desktop afterwards and the game still starts."""

    def __init__(self, folder: Path = None):
        self.dir = Path(folder or DATA_DIR)
        self.file = self.dir / "library.json"
        data = self._load()
        self.categories = [c for c in data.get("categories") or [] if c.get("id") and c.get("name")]
        self.games = [g for g in data.get("games") or [] if g.get("id") and g.get("launch")]
        self.settings = {**DEFAULT_SETTINGS, **(data.get("settings") or {})}
        for g in self.games:                     # the folder may have moved since the shortcut was copied
            own = self.dir / "shortcuts" / re.split(r"[\\/]", g["launch"])[-1]
            if own.suffix.lower() in SHORTCUTS and own.is_file():
                g["launch"] = str(own)

    def _load(self) -> dict:
        try:
            d = json.loads(self.file.read_text(encoding="utf-8"))
            if isinstance(d, dict):
                return d
        except FileNotFoundError:
            return {}
        except (OSError, ValueError):
            pass
        try:                                     # keep a broken file instead of writing over it
            os.replace(self.file, self.dir / "library.broken.json")
        except OSError:
            pass
        return {}

    def save(self) -> None:
        self.dir.mkdir(parents=True, exist_ok=True)
        tmp = self.file.with_suffix(".tmp")
        tmp.write_text(json.dumps({"categories": self.categories, "games": self.games, "settings": self.settings},
                                  ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, self.file)

    def set(self, key: str, value) -> None:
        self.settings[key] = value
        self.save()

    # -- categories

    def category(self, cid: str):
        return next((c for c in self.categories if c["id"] == cid), None)

    def add_category(self, name: str):
        """Returns the new category, or the one that already has this name. None for an empty name."""
        name = " ".join(name.split())
        if not name:
            return None
        for c in self.categories:
            if c["name"].lower() == name.lower():
                return c
        used = [c["color"] for c in self.categories]
        color = min(PALETTE, key=lambda p: (used.count(p), PALETTE.index(p)))
        c = {"id": uuid.uuid4().hex[:8], "name": name, "color": color}
        self.categories.append(c)
        self.save()
        return c

    def edit_category(self, cid: str, name: str = None, color: str = None) -> None:
        c = self.category(cid)
        if c and name and name.strip():
            c["name"] = " ".join(name.split())
        if c and color:
            c["color"] = color
        self.save()

    def move_category(self, cid: str, step: int) -> None:
        i = next((i for i, c in enumerate(self.categories) if c["id"] == cid), None)
        if i is None:
            return
        j = max(0, min(len(self.categories) - 1, i + step))
        self.categories.insert(j, self.categories.pop(i))
        self.save()

    def remove_category(self, cid: str) -> None:
        """The games in it stay, without a category."""
        self.categories = [c for c in self.categories if c["id"] != cid]
        for g in self.games:
            if g.get("category") == cid:
                g["category"] = ""
        self.save()

    # -- games

    def game(self, gid: str):
        return next((g for g in self.games if g["id"] == gid), None)

    def find_path(self, path: str):
        key = str(path).replace("/", "\\").lower()
        return next((g for g in self.games if g.get("path", "").replace("/", "\\").lower() == key), None)

    def add_game(self, path: str, category: str = "", name: str = "", now: float = None) -> tuple:
        """Returns (game, is_new). A file that is already here is only moved to the category."""
        old = self.find_path(path)
        if old:
            if category:
                old["category"] = category
                self.save()
            return old, False
        gid = uuid.uuid4().hex[:12]
        launch = str(path)
        ext = Path(path).suffix.lower()
        if ext in SHORTCUTS:
            folder = self.dir / "shortcuts"
            folder.mkdir(parents=True, exist_ok=True)
            launch = str(folder / (gid + ext))
            shutil.copyfile(path, launch)
        g = {"id": gid, "name": name.strip() or guess_name(str(path)), "path": str(path), "launch": launch,
             "category": category if self.category(category) else "", "image": "",
             "added": int(time.time() if now is None else now)}
        self.games.append(g)
        self.save()
        return g, True

    def edit_game(self, gid: str, name: str = None, category: str = None) -> None:
        g = self.game(gid)
        if g and name and name.strip():
            g["name"] = " ".join(name.split())
        if g and category is not None:
            g["category"] = category if self.category(category) else ""
        self.save()

    def move_first(self, gid: str) -> None:
        g = self.game(gid)
        if g:
            self.games.remove(g)
            self.games.insert(0, g)
            self.save()

    def remove_game(self, gid: str) -> None:
        """Takes the game off the list. Only our own copies are deleted, never the game."""
        g = self.game(gid)
        if not g:
            return
        self.games.remove(g)
        self.save()
        if Path(g["path"]).suffix.lower() in SHORTCUTS:
            self._delete_own(self.dir / "shortcuts" / Path(g["launch"]).name)
        for f in (self.dir / "images").glob(gid + "*"):
            self._delete_own(f)

    @staticmethod
    def _delete_own(p: Path) -> None:
        try:
            p.unlink()
        except OSError:
            pass

    def set_image(self, gid: str, image, custom: bool) -> None:
        """image: a PIL image. Saved in our folder, so the original file may be moved later."""
        g = self.game(gid)
        if not g:
            return
        folder = self.dir / "images"
        folder.mkdir(parents=True, exist_ok=True)
        old = g.get("image")
        name = f"{gid}_{uuid.uuid4().hex[:6]}.png"
        image.save(folder / name)
        g["image"], g["custom"] = name, custom
        self.save()
        if old:
            self._delete_own(folder / old)

    def image_path(self, g: dict):
        return self.dir / "images" / g["image"] if g.get("image") else None

    # -- reading

    def pick(self, category: str = "", query: str = "") -> list:
        """category '' = every game. While searching, names that start with the query come first."""
        out = [(text_match(query, g["name"]), g) for g in self.games
               if not category or g.get("category") == category]
        out = [x for x in out if x[0]]
        if query.strip():
            out.sort(key=lambda x: -x[0])
        return [g for _, g in out]
