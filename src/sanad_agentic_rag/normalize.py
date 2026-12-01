"""Builds the matching copy of an Arabic text. The result is never displayed."""

import re
import unicodedata

# Harakat and other combining marks, dagger alef, Quranic annotation marks, and tatweel.
_REMOVE = re.compile(
    "[\u0640\u064b-\u065f\u0670\u06d6-\u06dc\u06df-\u06e4\u06e7\u06e8\u06ea-\u06ed]"
)
# Alef with madda, hamza above, hamza below and wasla become bare alef; alef maqsura becomes yeh.
_FOLD = str.maketrans("\u0622\u0623\u0625\u0671\u0649", "\u0627\u0627\u0627\u0627\u064a")

# The basmala as Tanzil writes it at the start of ayah 1.
BASMALA = (
    "\u0628\u0650\u0633\u0645\u0650 "
    "\u0627\u0644\u0644\u0651\u064e\u0647\u0650 "
    "\u0627\u0644\u0631\u0651\u064e\u062d\u0645\u0670\u0646\u0650 "
    "\u0627\u0644\u0631\u0651\u064e\u062d\u064a\u0645\u0650"
)


def matching_copy(text: str) -> str:
    """Light normalization: drop diacritics and tatweel, unify alef forms and alef maqsura."""
    # NFC first, so a hamza typed as a combining mark joins its carrier instead of being dropped.
    composed = unicodedata.normalize("NFC", text)
    return _REMOVE.sub("", composed).translate(_FOLD)


def has_basmala_prefix(sura: int, aya: int) -> bool:
    """True for the 112 first ayat that carry the basmala. In 1:1 it is the ayah itself."""
    return aya == 1 and sura not in (1, 9)


def ayah_matching_copy(sura: int, aya: int, text: str) -> str:
    if has_basmala_prefix(sura, aya):
        prefix = BASMALA + " "
        if not text.startswith(prefix):
            raise ValueError(f"{sura}:{aya} does not start with the expected basmala")
        text = text.removeprefix(prefix)
    return matching_copy(text)
