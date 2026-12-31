"""Writes the file PyInstaller puts into MaeshilGame.exe as its name, version and maker
(Properties > Details in Windows): python tools/version_info.py build/version_info.txt"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def text(version: str) -> str:
    numbers = tuple(int(x) for x in re.fullmatch(r"(\d+)\.(\d+)\.(\d+)", version).groups()) + (0,)
    fields = {
        "CompanyName": "MSHL",
        "FileDescription": "Maeshil Game",
        "FileVersion": version,
        "InternalName": "MaeshilGame",
        "LegalCopyright": "© 2026 MSHL",
        "OriginalFilename": "MaeshilGame.exe",
        "ProductName": "Maeshil Game",
        "ProductVersion": version,
    }
    rows = ", ".join(f"StringStruct({k!r}, {v!r})" for k, v in fields.items())
    # 0412 = Korean, 04b0 (1200) = Unicode
    return f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={numbers}, prodvers={numbers}, mask=0x3f, flags=0x0, OS=0x40004,
                    fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[StringFileInfo([StringTable('041204b0', [{rows}])]),
        VarFileInfo([VarStruct('Translation', [0x0412, 1200])])]
)
"""


if __name__ == "__main__":
    out = Path(sys.argv[1])
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text((ROOT / "VERSION").read_text(encoding="utf-8").strip()), encoding="utf-8")
