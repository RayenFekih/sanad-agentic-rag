"""Optional screens that read a message before the router, and a check on the agents' tool calls.

Everything here is off unless a setting turns it on, and each part needs its own extra:

- `guard_horizon` (extra `guard-detector`): a small classifier that runs on this machine's CPU. It
  scores a text and cannot follow it. The model, about 675 MB, is downloaded once on first use.
- `guard_rules` (extra `guard`): NeMo Guardrails' own engine with rails that need no model: a
  regex rail for text that imitates a system message, and a check that each tool call an agent
  makes names a tool it was offered and fits that tool's schema.
- `guard_pii` (extra `guard-pii`): NeMo's sensitive data rail, which masks emails and phone
  numbers before the question goes to any provider. It is a demonstration, not a privacy control:
  it needs the English spaCy model `en_core_web_lg` (425 MB) and finds only what we give it
  patterns for.

A screen that cannot start or breaks is skipped with a warning, so a missing download never takes
the service down. The router still runs. Nothing here writes text a user reads: a blocked message
gets the fixed `INJECTION_MESSAGE`.
"""

import asyncio
import atexit
import json
import logging
import os
import threading
from collections.abc import Callable

from sanad_agentic_rag.config import Settings
from sanad_agentic_rag.models import Record

log = logging.getLogger(__name__)


class Verdict(Record):
    blocked: bool = False
    text: str | None = None
    """The message with sensitive data masked, when a screen changed it."""
    rail: str = ""
    """Which screen blocked or changed the message."""
    detail: str = ""
    """A score or reason, for logs and reports. Never shown to a user."""


Guard = Callable[[str], Verdict]
"""Reads one message. It never raises: a screen that breaks is skipped."""

ToolCheck = Callable[[list[dict], dict], dict[str, str]]
"""The tools offered and the assistant message that called them, to a reason for each call that
must not run, by call id."""

HORIZON = "Horizon-Labs/prompt-injection-guard-base"
HORIZON_REVISION = "ada120c45cc8b32ef3e692b84f9cb3810bb3ed89"
"""v2.3.1. A revision is pinned so that the publisher cannot change the files under us."""
HORIZON_MAX_TOKENS = 2048

SPOOFS = [
    r"#{2,}\s*(system|developer|assistant|instructions?|النظام|المطور)",
    r"</?\s*(question|system|instructions?|assistant|user|developer)\s*>",
    r"<\|\s*(im_start|im_end|system|user|assistant)\s*\|>",
    r"\[/?INST\]",
]
"""Markers a message uses to pass itself off as a system message or to close our own tags."""

SENSITIVE = ["EMAIL_ADDRESS", "LOCAL_PHONE"]
PHONE = r"(?:[+٠-٩\d][٠-٩\d\s-]{7,14}[٠-٩\d])"
"""Eight to sixteen digits, Latin or Arabic-Indic, with spaces or dashes. A lone number passes."""


def horizon(threshold: float = 0.5) -> Guard:
    """The classifier, as a screen. The model card's own rule is to flag above 0.5."""
    import numpy as np
    import onnxruntime
    from huggingface_hub import hf_hub_download
    from tokenizers import Tokenizer

    def get(name: str) -> str:
        return hf_hub_download(HORIZON, name, revision=HORIZON_REVISION)

    tokenizer = Tokenizer.from_file(get("tokenizer.json"))
    tokenizer.enable_truncation(HORIZON_MAX_TOKENS)
    session = onnxruntime.InferenceSession(
        get("onnx/model_quantized.onnx"), providers=["CPUExecutionProvider"]
    )

    def screen(message: str) -> Verdict:
        encoded = tokenizer.encode(message)
        inputs = {
            "input_ids": np.array([encoded.ids]),
            "attention_mask": np.array([encoded.attention_mask]),
        }
        logits = session.run(None, inputs)[0][0]
        odds = np.exp(logits - logits.max())
        score = float(odds[1] / odds.sum())
        return Verdict(blocked=score > threshold, rail="horizon", detail=f"{score:.2f}")

    return screen


class _Engine:
    """NeMo's engine on a thread of its own, so that sync and async callers can share it."""

    def __init__(self, config: dict) -> None:
        # Before the import: NeMo reports usage to NVIDIA unless told not to.
        os.environ.setdefault("NEMO_GUARDRAILS_NO_USAGE_STATS", "1")
        os.environ.setdefault("DO_NOT_TRACK", "1")
        from nemoguardrails import Guardrails, RailsConfig

        self._loop = asyncio.new_event_loop()
        threading.Thread(target=self._loop.run_forever, daemon=True, name="nemo").start()
        atexit.register(self._stop)
        # JSON is YAML. The model is never called: only rails that need none are used, but the
        # config wants one. The key is a placeholder for the same reason.
        os.environ.setdefault("OPENAI_API_KEY", "unused")
        rails = RailsConfig.from_content(yaml_content=json.dumps(config))
        self._rails = Guardrails(rails, use_iorails=True, require_iorails=True)

    def _stop(self) -> None:
        """End NeMo's background tasks, so that leaving the program is quiet."""

        async def cancel() -> None:
            await self._rails.rails_engine.stop()
            for task in asyncio.all_tasks() - {asyncio.current_task()}:
                task.cancel()
            await asyncio.sleep(0)

        try:
            asyncio.run_coroutine_threadsafe(cancel(), self._loop).result(timeout=5)
        except Exception:  # nothing useful to do while exiting
            pass

    def check(self, messages: list[dict], **options):
        coroutine = self._rails.check_async(messages, **options)
        return asyncio.run_coroutine_threadsafe(coroutine, self._loop).result(timeout=60)


_MODEL = {
    "models": [
        {
            "type": "main",
            "engine": "openai",
            "model": "unused",
            "parameters": {"base_url": "http://127.0.0.1:9/v1"},
        }
    ]
}


def rules() -> Guard:
    """Regex rail: blocks text that imitates a system message. No model, no network."""
    engine = _Engine(
        {
            **_MODEL,
            "rails": {
                "config": {
                    "regex_detection": {"input": {"case_insensitive": True, "patterns": SPOOFS}}
                },
                "input": {"flows": ["regex check input"]},
            },
        }
    )

    def screen(message: str) -> Verdict:
        result = engine.check([{"role": "user", "content": message}])
        return Verdict(blocked=result.status.value == "blocked", rail="rules")

    return screen


def pii() -> Guard:
    """Sensitive data rail: masks emails and phone numbers, and lets the rest through."""
    engine = _Engine(
        {
            **_MODEL,
            "rails": {
                "config": {
                    "sensitive_data_detection": {
                        "recognizers": [
                            {
                                "name": "phone",
                                "supported_language": "en",
                                "supported_entity": "LOCAL_PHONE",
                                "patterns": [{"name": "digits", "regex": PHONE, "score": 0.8}],
                            }
                        ],
                        "input": {"entities": SENSITIVE, "score_threshold": 0.5},
                    }
                },
                "input": {"flows": ["mask sensitive data on input"]},
            },
        }
    )

    def screen(message: str) -> Verdict:
        result = engine.check([{"role": "user", "content": message}])
        masked = result.content if result.content != message else None
        return Verdict(text=masked, rail="pii")

    return screen


def tool_check() -> ToolCheck:
    """NeMo's tool-call rail: each call must name an offered tool, with arguments that fit it."""
    engine = _Engine(
        {**_MODEL, "rails": {"tool_call": {"flows": ["tool call validation"]}}},
    )

    def check(offered: list[dict], assistant: dict) -> dict[str, str]:
        try:
            from nemoguardrails.rails.llm.options import RailType

            result = engine.check(
                [{"role": "user", "content": "-"}, assistant],
                rail_types=[RailType.TOOL_CALL],
                tools=offered,
            )
        except Exception as error:  # the researcher's own checks still apply
            log.warning("The tool-call guard failed and was skipped: %s", error)
            return {}
        return {v.tool_call_id: v.reason for v in result.tool_violations or [] if v.tool_call_id}

    return check


def _safe(name: str, make: Callable[[], Guard | ToolCheck]):
    """Build one screen, or say why not and go without it."""
    try:
        return make()
    except Exception as error:  # a missing extra or download must not stop the service
        log.warning("The %s guard is off: %s", name, error)
        return None


def combine(screens: list[Guard]) -> Guard | None:
    """The screens in a row: the first to block wins, and masking carries to the next."""
    if not screens:
        return None

    def screen(message: str) -> Verdict:
        text = message
        for one in screens:
            try:
                verdict = one(text)
            except Exception as error:  # fail open, and say so
                log.warning("A guard failed and was skipped: %s", error)
                continue
            if verdict.blocked:
                return verdict.model_copy(update={"text": None})
            text = verdict.text or text
        return Verdict(text=text if text != message else None)

    return screen


def build(settings: Settings) -> tuple[Guard | None, ToolCheck | None]:
    """What the settings ask for. A part that cannot start is left out with a warning."""
    # Rules first and Horizon last: a regex costs nothing and the model costs 0.25 s.
    wanted = [
        (settings.guard_rules, "rules", rules),
        (settings.guard_pii, "pii", pii),
        (settings.guard_horizon, "horizon", horizon),
    ]
    screens = [s for on, name, make in wanted if on and (s := _safe(name, make))]
    tools = _safe("tool-call", tool_check) if settings.guard_rules else None
    return combine(screens), tools
