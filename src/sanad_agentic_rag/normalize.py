"""Cleaned copies of Arabic text, used for search only. They are never displayed.

`embedding_copy` is what an embedding model receives. `matching_copy` also unifies letter forms,
for keyword and exact matching. Stored source text is never changed.
"""

import re
import unicodedata

# Harakat and other combining marks, dagger alef, Quranic annotation marks, and tatweel.
_REMOVE = re.compile(
    "[\u0640\u064b-\u065f\u0670\u06d6-\u06dc\u06df-\u06e4\u06e7\u06e8\u06ea-\u06ed\u08d3-\u08ff]"
)
# Characters nobody types: zero-width and direction marks, and private-use glyphs.
_INVISIBLE = re.compile("[\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff\ue000-\uf8ff]")
# A prefix joined by tatweel to a quoted word: ba, tatweel, then the word in quotes.
_TATWEEL_QUOTE = re.compile('\u0640+ ?(?:\u00ab([^\u00bb]*)\u00bb|"([^"]*)")')
# The single-character salutation is written out as words.
_SALUTATION = (
    "\u0635\u0644\u0649 \u0627\u0644\u0644\u0647 \u0639\u0644\u064a\u0647 \u0648\u0633\u0644\u0645"
)
# Persian yeh and keheh become Arabic; Arabic-Indic digits become ASCII.
_UNIFY = str.maketrans(
    {"\ufdfa": f" {_SALUTATION} ", "\u06cc": "\u064a", "\u06a9": "\u0643"}
    | {chr(0x0660 + n): str(n) for n in range(10)}
    | {chr(0x06F0 + n): str(n) for n in range(10)}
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


def embedding_copy(text: str) -> str:
    """Remove what users do not type. Letters and punctuation stay."""
    # NFC first, so a hamza typed as a combining mark joins its carrier instead of being dropped.
    text = unicodedata.normalize("NFC", text)
    text = _INVISIBLE.sub("", text)
    text = _TATWEEL_QUOTE.sub(lambda m: m[1] or m[2] or "", text)
    text = _REMOVE.sub("", text.translate(_UNIFY))
    return " ".join(text.split())


def matching_copy(text: str) -> str:
    """The embedding copy, with alef forms and alef maqsura unified."""
    return embedding_copy(text).translate(_FOLD)


def has_basmala_prefix(sura: int, aya: int) -> bool:
    """True for the 112 first ayat that carry the basmala. In 1:1 it is the ayah itself."""
    return aya == 1 and sura not in (1, 9)


def without_basmala(sura: int, aya: int, text: str) -> str:
    if not has_basmala_prefix(sura, aya):
        return text
    prefix = BASMALA + " "
    if not text.startswith(prefix):
        raise ValueError(f"{sura}:{aya} does not start with the expected basmala")
    return text.removeprefix(prefix)


def ayah_matching_copy(sura: int, aya: int, text: str) -> str:
    return matching_copy(without_basmala(sura, aya, text))
