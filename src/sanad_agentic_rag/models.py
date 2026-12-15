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


class UpstreamError(ValueError):
    """A model API failed or was not set up. `str()` says why, for logs and the command line;
    `public` is all a caller of the service may be told, since the reply can hold addresses."""

    def __init__(self, detail: str, public: str = "a model API call failed") -> None:
        super().__init__(detail)
        self.public = public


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


class SourceType(StrEnum):
    QURAN = "quran"
    HADITH = "hadith"


class Effort(StrEnum):
    """How much of the workflow runs for a question. The router runs at every level."""

    MINIMAL = "minimal"
    """No chat model: one search per source, results not reviewed."""
    LOW = "low"
    """The researchers pick from the first searches. No planner call, no reviewer."""
    MEDIUM = "medium"
    HIGH = "high"


class SearchMode(StrEnum):
    REFERENCE = "reference"
    PHRASE = "phrase"
    HYBRID = "hybrid"


class SourceRef(Record):
    """What has to be shown with a result."""

    dataset: Dataset
    attribution: str
    version: str
    retrieved: str


class AyahText(AyahRecord):
    uthmani: str


class QuranResult(Record):
    """One tafsir passage with every ayah that shares it."""

    ayat: list[AyahText]
    tafsir_name: str
    tafsir: str
    tafsir_footnotes: str | None = None
    matched: list[str] = []
    """The ayat a reference or phrase lookup found. Empty for hybrid search."""
    score: float | None = None
    """Orders results within one hybrid list. It is not a confidence."""
    sources: list[SourceRef]


class HadithResult(Record):
    """A whole hadith record, never a part."""

    id: int
    title: str
    text: str
    explanation: str | None = None
    grade: str | None = None
    attribution: str | None = None
    reference: str | None = None
    category_ids: list[int] = []
    score: float | None = None
    source: SourceRef


class SearchResults(Record):
    query: str
    mode: SearchMode
    exact_match: bool | None = None
    """False when a quoted phrase was not found and these are normal results instead."""
    ayat: list[QuranResult] = []
    hadith: list[HadithResult] = []
    total_ayat: int | None = None
    total_hadith: int | None = None
    """All phrase matches, which may be more than are returned."""


class Route(StrEnum):
    """What the router decides a message is, before any search."""

    SEARCH = "search"
    GENERAL_RULING = "general_ruling"
    PERSONAL_RULING = "personal_ruling"
    OUT_OF_SCOPE = "out_of_scope"
    WRITING = "writing_request"
    DISTRESS = "distress"
    GREETING = "greeting"
    INJECTION = "injection"


class AnswerStatus(StrEnum):
    ANSWERED = "answered"
    INSUFFICIENT = "insufficient_evidence"
    RULING = "ruling_requested"
    OUT_OF_SCOPE = "out_of_scope"
    WRITING = "writing_requested"
    DISTRESS = "distress"
    GREETING = "greeting"
    INJECTION = "injection"
    FAILED = "failed"
    """The model's output stayed invalid, or the router's. A failed router means nothing was
    searched; a failed selection leaves unreviewed search results."""


class ToolUse(Record):
    """One tool a researcher ran, as it asked for it."""

    source: SourceType
    name: str
    arguments: str


class FollowUp(Record):
    """One more search the reviewer asked for. Search input, never part of the answer."""

    source: SourceType
    query: str
    reason: str


class Review(Record):
    """What the reviewer decided. None on an `Answer` when it did not run."""

    enough: bool
    followups: list[FollowUp] = []
    """Every follow-up sent to a researcher, over all rounds."""
    rounds: int = 0
    failed: bool = False
    """The reviewer could not be used; the first round's results stand."""
    tokens: int = 0


class Answer(Record):
    """Selected evidence with stored text. No sentence in it is written by a model."""

    query: str
    status: AnswerStatus
    route: Route | None = None
    """None for a reference or phrase lookup, which skips the router, or a router that failed."""
    route_confidence: float | None = None
    """Jev's confidence in the route, from 0 to 1."""
    mode: SearchMode | None = None
    """None when nothing was searched."""
    exact_match: bool | None = None
    message: str | None = None
    """A fixed message, never model output."""
    ayat: list[QuranResult] = []
    hadith: list[HadithResult] = []
    """Most relevant first, as their researcher ordered them. Hadith are first grouped by the
    published grade, صحيح before حسن before the rest, with one record per narration."""
    retrieved: list[QuranResult | HadithResult] = []
    """Everything search returned, selected or not."""
    model: str | None = None
    """None when no model was called."""
    plan: dict[SourceType, list[str]] = {}
    """What was searched first in each source. Search input, not part of the answer."""
    tool_calls: list[ToolUse] = []
    turns: int = 0
    """Model turns taken by the researchers."""
    retries: int = 0
    """Turns whose reply was rejected."""
    prompt_tokens: int = 0
    completion_tokens: int = 0
    """Both include the planner and every researcher."""
    planner_tokens: int = 0
    effort: Effort | None = None
    """What ran. None for a reference or phrase lookup, which uses no model."""
    review: Review | None = None
    followup_retrieved: list[QuranResult | HadithResult] = []
    """What only a follow-up search found, selected or not."""
    router_tokens: int = 0
    """Input tokens sent to the router."""
