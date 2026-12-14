# /// script
# requires-python = ">=3.12"
# dependencies = ["fonttools[woff]==4.63.0"]
# ///
"""Rebuild SanadQuran.woff2: `uv run src/sanad_agentic_rag/serve/fonts/build.py`.

The stored Uthmani text is in the King Fahd Complex (KFGQPC) Hafs encoding, which writes the
"open" tanween of the mushaf with three code points that mean something else in Unicode. An
ordinary font therefore draws the wrong marks. This takes Scheherazade New and points those three
code points at its open tanween glyphs. The text is never changed, only how it is drawn.

The result is a modified version under the SIL Open Font License (OFL.txt beside this file). The
licence reserves the original names, so it is called Sanad Quran.
"""

import hashlib
import io
import urllib.request
from pathlib import Path

from fontTools.ttLib import TTFont

SOURCE = (
    "https://raw.githubusercontent.com/google/fonts/0fb1bdc740dd9d495e639a160778db34c28807b7/"
    "ofl/scheherazadenew/ScheherazadeNew-Regular.ttf"
)
SHA256 = "794bac8dc9e83d1d620bc471ea694f5f31d0965ce8006490a79dfc51a2d283b3"
OUTPUT = Path(__file__).with_name("SanadQuran.woff2")
# code point in the stored text -> Unicode code point of the shape it stands for
OPEN_TANWEEN = {0x0657: 0x08F0, 0x065E: 0x08F1, 0x0656: 0x08F2}
# name table ids: family, style, unique id, full name, version, PostScript name
NAMES = {
    1: "Sanad Quran",
    2: "Regular",
    3: "Sanad Quran Regular; modified for sanad-agentic-rag",
    4: "Sanad Quran Regular",
    6: "SanadQuran-Regular",
}
# Preferred and compatible names would still carry the reserved one.
DROPPED_NAMES = (16, 17, 18, 21, 22, 25)


def main() -> None:
    with urllib.request.urlopen(SOURCE) as response:
        original = response.read()
    if hashlib.sha256(original).hexdigest() != SHA256:
        raise SystemExit("the source font is not the expected file")

    font = TTFont(io.BytesIO(original), recalcTimestamp=False)
    glyphs = font.getBestCmap()
    for table in font["cmap"].tables:
        if table.isUnicode():
            for stored, shape in OPEN_TANWEEN.items():
                table.cmap[stored] = glyphs[shape]

    names = font["name"]
    for name_id in DROPPED_NAMES:
        names.removeNames(nameID=name_id)
    for name_id, value in NAMES.items():
        names.removeNames(nameID=name_id)
        names.setName(value, name_id, 3, 1, 0x409)

    font.flavor = "woff2"
    font.save(OUTPUT)
    print(f"{OUTPUT.name}: {OUTPUT.stat().st_size:,} bytes")


if __name__ == "__main__":
    main()
