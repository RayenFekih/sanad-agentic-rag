"""What stops one caller from spending all the credit: a rate limit, a cap on runs at once and an
optional cap on chat tokens a day. The REST API and the MCP server share it.

Only questions (`ask`) use a chat model, so only they count against the run and token caps. Every
`/api` call counts against the rate limit, because a search sends the query to the embedding API.
"""

import sqlite3
import threading
from datetime import UTC, datetime
from pathlib import Path

from limits import parse
from limits.storage import MemoryStorage
from limits.strategies import MovingWindowRateLimiter

from sanad_agentic_rag.config import Settings
from sanad_agentic_rag.models import Answer


class Refused(Exception):
    """A call turned away. `status` is the HTTP status and `message` is safe to send back."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status, self.message = status, message


def tokens_spent(answer: Answer) -> int:
    """Chat tokens one answer used: the planner, the researchers and the reviewer. The router is
    another provider and counts its own input tokens, so it is left out."""
    return (
        answer.prompt_tokens
        + answer.completion_tokens
        + (answer.review.tokens if answer.review else 0)
    )


class Usage:
    """Tokens used each UTC day, in a small SQLite file so that a restart does not reset them."""

    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.execute("CREATE TABLE IF NOT EXISTS usage (day TEXT PRIMARY KEY, tokens INTEGER)")
        self._lock = threading.Lock()

    @staticmethod
    def _today() -> str:
        return datetime.now(UTC).strftime("%Y-%m-%d")

    def today(self) -> int:
        with self._lock:
            row = self._db.execute("SELECT tokens FROM usage WHERE day = ?", (self._today(),))
            found = row.fetchone()
        return found[0] if found else 0

    def add(self, tokens: int) -> None:
        with self._lock, self._db:
            self._db.execute(
                "INSERT INTO usage (day, tokens) VALUES (?, ?) "
                "ON CONFLICT(day) DO UPDATE SET tokens = tokens + excluded.tokens",
                (self._today(), tokens),
            )

    def close(self) -> None:
        self._db.close()


class Ticket:
    """One question's place among those running. End it once, with the tokens it used."""

    def __init__(self, limits: "Limits") -> None:
        self._limits = limits
        self._ended = False
        self._lock = threading.Lock()

    def end(self, tokens: int = 0) -> None:
        with self._lock:
            if self._ended:
                return
            self._ended = True
        self._limits._finish(tokens)


class Limits:
    def __init__(self, settings: Settings) -> None:
        self._rate = parse(f"{settings.rate_limit_per_minute}/minute")
        self._limiter = MovingWindowRateLimiter(MemoryStorage())
        self._free = threading.Semaphore(settings.max_concurrent_runs)
        self._cap = settings.daily_token_cap
        self._usage = Usage(settings.usage_path) if self._cap else None

    def hit(self, client: str) -> None:
        """Count one call by a client. Raises `Refused` once it has made too many."""
        if not self._limiter.hit(self._rate, "calls", client):
            raise Refused(429, "too many requests; wait a minute and try again")

    def begin(self) -> Ticket:
        """Take a place for one question, or raise `Refused`. The caller must end the ticket."""
        if self._cap and self._usage.today() >= self._cap:
            raise Refused(
                429, "the daily token cap is used up; questions work again tomorrow (UTC)"
            )
        if not self._free.acquire(blocking=False):
            raise Refused(429, "too many questions are being answered; try again in a moment")
        return Ticket(self)

    def _finish(self, tokens: int) -> None:
        self._free.release()
        if self._usage and tokens:
            self._usage.add(tokens)

    def close(self) -> None:
        if self._usage:
            self._usage.close()
