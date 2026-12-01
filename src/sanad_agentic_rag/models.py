"""Records produced by the source parsers and returned by the store.

Source text fields are exactly what the parser read. Nothing here trims or rewrites them.
"""

from datetime import date
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Dataset(StrEnum):
    QURAN_UTHMANI = "quran-uthmani"
    QURAN_SIMPLE = "quran-simple"
    TAFSIR_MUYASSAR = "tafsir-muyassar"
    HADITH = "hadith"


class Record(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class SourceStamp(Record):
    """Where a stored dataset came from."""

    dataset: Dataset
    version: str = Field(min_length=1)
    retrieved: str
    sha256: str
    notice: str | None = None
    """Copyright notice that has to travel with the text (Tanzil)."""

    @field_validator("retrieved")
    @classmethod
    def _date_or_unknown(cls, value: str) -> str:
        if value != "unknown":
            date.fromisoformat(value)
        return value


class AyahRecord(Record):
    sura: int = Field(ge=1, le=114)
    aya: int = Field(ge=1)


class UthmaniAyah(AyahRecord):
    """For display only."""

    text: str = Field(min_length=1)


class SimpleAyah(AyahRecord):
    """Modern spelling. For matching only, never display."""

    text: str = Field(min_length=1)
    matching_text: str = Field(min_length=1)


class Ayah(AyahRecord):
    """An ayah assembled from whichever Quran text datasets are stored."""

    uthmani: str | None = None
    simple: str | None = None
    matching_text: str | None = None


class Tafsir(AyahRecord):
    text: str = Field(min_length=1)
    footnotes: str | None = None


class WordMeaning(Record):
    word: str
    meaning: str | None
    """A few published entries have null or an empty string. Both are kept as they are."""


class Hadith(Record):
    """One source row. It may hold several narrations and is never split."""

    id: int
    title: str = Field(min_length=1)
    text: str = Field(min_length=1)
    explanation: str | None = None
    hints_raw: str | None = None
    hints: list[str] | None = None
    words_meanings_raw: str | None = None
    words_meanings: list[WordMeaning] | None = None
    grade: str | None = None
    attribution: str | None = None
    reference: str | None = None
    tarteeb: int
    version: int
    """Meaning unknown. Stored, not interpreted."""
    current: int
    category_ids: list[int] = []


class Category(Record):
    id: int
    title: str = Field(min_length=1)
    parent_id: int
    num: int


class HadithData(Record):
    hadiths: list[Hadith]
    categories: list[Category]
