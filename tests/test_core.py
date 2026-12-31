"""python tests/test_core.py"""

import json
import os
import sys
import tempfile
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="maeshilgame_test_"))
os.environ["HOME"] = os.environ["USERPROFILE"] = str(TMP)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image  # noqa: E402

import maeshilgame_core as core  # noqa: E402
import maeshilgame_win as win  # noqa: E402

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append(bool(ok))
    print(("  PASS  " if ok else "  FAIL  ") + name + (f"  ({detail})" if detail != "" and not ok else ""))


def make(name, data=b"x"):
    p = TMP / "desktop" / name
    p.parent.mkdir(exist_ok=True)
    p.write_bytes(data)
    return str(p)


print("[start]")
check("data dir is under test HOME", str(core.DATA_DIR).startswith(str(TMP)), core.DATA_DIR)
lib = core.Library()
check("starts empty", lib.games == [] and lib.categories == [])

print("[categories]")
fps = lib.add_category("  FPS  ")
rpg = lib.add_category("RPG")
check("trims the name", fps["name"] == "FPS")
check("each gets its own color", fps["color"] != rpg["color"])
check("same name gives the same category", lib.add_category("fps") is fps and len(lib.categories) == 2)
check("empty name is refused", lib.add_category("   ") is None)
lib.move_category(rpg["id"], -1)
check("moves forward", [c["name"] for c in lib.categories] == ["RPG", "FPS"])
lib.move_category(rpg["id"], -1)
check("stays inside the list", [c["name"] for c in lib.categories] == ["RPG", "FPS"])

print("[games]")
lnk = make("리그 오브 레전드 - 바로 가기.lnk", b"shortcut")
g, new = lib.add_game(lnk, rpg["id"])
check("adds a shortcut", new and g["name"] == "리그 오브 레전드" and g["category"] == rpg["id"], g)
os.unlink(lnk)
check("still starts after the desktop is cleaned", Path(g["launch"]).read_bytes() == b"shortcut")
exe = make("TslGame.exe")
g2, _ = lib.add_game(exe)
check("exe starts from where it is", g2["launch"] == exe and g2["name"] == "배틀그라운드", g2)
again, new = lib.add_game(exe, fps["id"])
check("same file is not added twice", again is g2 and not new and len(lib.games) == 2)
check("but moves to the picked category", g2["category"] == fps["id"])
g3, _ = lib.add_game(make("game.exe"), "no-such-category", "내 게임")
check("unknown category becomes none", g3["category"] == "" and g3["name"] == "내 게임")
lib.edit_game(g3["id"], name="  ")
check("empty rename is ignored", g3["name"] == "내 게임")
lib.move_first(g3["id"])
check("moves to the front", lib.games[0] is g3)

print("[pictures]")
lib.set_image(g["id"], Image.new("RGBA", (32, 32), "red"), custom=False)
first = lib.image_path(g)
lib.set_image(g["id"], Image.new("RGBA", (32, 32), "blue"), custom=True)
check("new picture replaces the old file", lib.image_path(g).exists() and not first.exists() and g["custom"])

print("[saved]")
lib2 = core.Library()
check("everything comes back", lib2.games == lib.games and lib2.categories == lib.categories)
lib2.remove_category(rpg["id"])
check("games stay when a category goes", lib2.game(g["id"])["category"] == "" and len(lib2.games) == 3)
copy, pic = Path(g["launch"]), lib2.image_path(lib2.game(g["id"]))
lib2.remove_game(g["id"])
check("removing cleans up our copies", not copy.exists() and not pic.exists())
lib2.remove_game(g2["id"])
check("removing never deletes the game", Path(exe).exists() and len(lib2.games) == 1)
lib2.file.write_text("{broken", encoding="utf-8")
lib3 = core.Library()
check("a broken file is kept aside", lib3.games == [] and (lib3.dir / "library.broken.json").exists())
lib3.save()
check("and a new one is written", json.loads(lib3.file.read_text(encoding="utf-8")) == {"categories": [], "games": []})

print("[names]")
for path, product, want in [
    (r"C:\d\오버워치.lnk", "", "오버워치"),
    (r"C:\d\Steam Game - Shortcut (2).lnk", "", "Steam Game"),
    (r"C:\d\Hollow Knight.url", "", "Hollow Knight"),
    (r"C:\g\hk.exe", "Hollow Knight™", "Hollow Knight"),
    (r"C:\g\MyGame.exe", "BootstrapPackagedGame", "MyGame"),
    (r"C:\g\MapleStory.exe", "Whatever", "메이플스토리"),
]:
    check(f"{path} -> {want}", core.guess_name(path, product) == want, core.guess_name(path, product))

print("[search]")
for q, t, want in [
    ("ㄹㄱ", "리그 오브 레전드", 2), ("ㄹㄱㅇㅂ", "리그 오브 레전드", 2), ("레전드", "리그 오브 레전드", 1),
    ("바라", "바람의나라", 2), ("바라의", "바람의나라", 0), ("pubg", "PUBG: BATTLEGROUNDS", 2),
    ("elden ring", "ELDENRING", 2), ("ㅋ", "리그 오브 레전드", 0), ("", "무엇이든", 1),
]:
    check(f"'{q}' in '{t}' = {want}", core.text_match(q, t) == want, core.text_match(q, t))
lib4 = core.Library(TMP / "search")
for n in ("새 메이플", "메이플스토리", "발로란트"):
    lib4.add_game(make(n + ".exe"))
check("names that start with it come first", [x["name"] for x in lib4.pick("", "메이플")] == ["메이플스토리", "새 메이플"])

print("[file window]")
check("one file", win.split_picked("C:\\a\\롤.lnk\0\0junk") == ["C:\\a\\롤.lnk"])
check("several files", win.split_picked("C:\\a\0x.lnk\0y.exe\0\0") == ["C:\\a\\x.lnk", "C:\\a\\y.exe"])
check("drive root", win.split_picked("C:\\\0x.exe\0y.exe\0\0") == ["C:\\x.exe", "C:\\y.exe"])
check("cancelled", win.split_picked("\0\0") == [])

print("[version]")
root = Path(__file__).resolve().parent.parent
version = (root / "VERSION").read_text().strip()
check("same in the app", f'VERSION = "{version}"' in (root / "maeshilgame_gui.py").read_text(encoding="utf-8"))
check("same in the installer", f'VERSION "{version}"' in (root / "installer.nsi").read_text(encoding="utf-8-sig"))

print(f"\n{sum(RESULTS)}/{len(RESULTS)} passed")
sys.exit(0 if all(RESULTS) else 1)
