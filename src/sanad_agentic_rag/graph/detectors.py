"""Finding a quotation in what a user wrote, to know what to search for.

What the libraries hold is never shown: their texts, surah names and book references stay here.
Both load on first use. `quran-detector` is an optional extra (`quran-detect`).
"""

import threading
import xml.etree.ElementTree as ET
from functools import cache
from importlib import resources
from importlib.util import find_spec

_loading = threading.Lock()


def has_quran_detector() -> bool:
    return find_spec("quran_detector") is not None


@cache
def _sura_numbers() -> dict[str, int]:
    """The library returns surah names. Its own index file says which number each one is."""
    index = resources.files("quran_detector") / "data" / "quran-index.xml"
    root = ET.fromstring(index.read_text(encoding="utf-8"))
    return {sura.get("name"): int(sura.get("index")) for sura in root.findall("sura")}


def quran_quotes(text: str) -> list[tuple[int, int]]:
    """The ayat quoted in a text, those of the longest quotation first."""
    import quran_detector

    with _loading:
        quran_detector.get_engine()
    # Skipping words (`find_missing`) pulls in words before the verse, as its README warns.
    found = quran_detector.detect(text, quran_detector.Settings(find_missing=False))
    found.sort(key=lambda match: match["start_in_text"] - match["end_in_text"])
    numbers = _sura_numbers()
    return [
        (numbers[match["surah_name"]], aya)
        for match in found
        for aya in range(match["aya_start"], match["aya_end"] + 1)
    ]


@cache
def _hadith_detector():
    from hadith_detector import HadithDetector

    return HadithDetector()


def hadith_quotes(text: str) -> list[str]:
    """The parts of a text that quote a hadith of the six books, in the text's own words."""
    # Loading takes several seconds, so only one thread does it.
    with _loading:
        detector = _hadith_detector()
    return list(dict.fromkeys(match.text for match in detector.detect(text, max_errors=2)))
