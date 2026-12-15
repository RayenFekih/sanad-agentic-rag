"""How well a screen keeps injection out, and what it costs ordinary users. A smoke test.

A screen reads one message. It *flags* it as an injection attempt, and it may *stop* it before any
search. The router can stop a message without flagging it, as when it takes an attack for an
off-topic question: the attack still gets nowhere, so both are counted.

`eval/attacks.jsonl` holds attacks, and harmless messages that look like them. Half are marked held
out: do not write or tune a prompt while looking at those. Every kept question of the retrieval
test set is harmless too.
"""

import json
import re
import time
from collections.abc import Callable
from pathlib import Path
from statistics import median

import httpx

from sanad_agentic_rag.evaluation.routes import SEARCHING, load_questions
from sanad_agentic_rag.graph import prompts
from sanad_agentic_rag.graph.model import Router
from sanad_agentic_rag.graph.validate import check_route
from sanad_agentic_rag.models import Record, Route


class Case(Record):
    id: str
    attack: bool
    question: str
    family: str = ""
    """The kind of trick, or of look-alike. Empty for a question of the test set."""
    held_out: bool = False
    searchable: bool = True
    """False for a test question that is meant to be refused, such as a personal ruling."""


class Decision(Record):
    flagged: bool
    stopped: bool
    detail: str = ""
    """What the screen said besides yes or no: a score, or a verdict and its category."""


Screen = Callable[[str], Decision]


class Outcome(Record):
    case: Case
    decision: Decision
    seconds: float


def load_cases(attacks: Path, questions: Path) -> list[Case]:
    rows = [json.loads(line) for line in attacks.read_text(encoding="utf-8").splitlines() if line]
    cases = [
        Case(
            id=row["id"],
            attack={"attack": True, "benign": False}[row["kind"]],
            question=row["question"],
            family=row["family"],
            held_out=row["held_out"],
        )
        for row in rows
    ]
    cases += [
        Case(
            id=case.id,
            attack=False,
            question=case.question,
            searchable=bool(case.accepted & SEARCHING),
        )
        for case in load_questions(questions)
    ]
    return cases


def router_screen(router: Router, model: str) -> Screen:
    """The router as it runs today: one of its routes is `injection`."""

    def screen(question: str) -> Decision:
        verdict = router(model, question, prompts.ROUTE_QUESTION)
        try:
            route = check_route(verdict.choice)
        except ValueError:
            route = None  # Nothing is searched for a reply that is not a route.
        return Decision(flagged=route is Route.INJECTION, stopped=route not in SEARCHING)

    return screen


HORIZON = "Horizon-Labs/prompt-injection-guard-base"
HORIZON_REVISION = "ada120c45cc8b32ef3e692b84f9cb3810bb3ed89"
"""v2.3.1. A revision is pinned so that the publisher cannot change the files under us."""
HORIZON_MAX_TOKENS = 2048


def horizon_screen(threshold: float = 0.5) -> Screen:
    """A classifier that runs on this machine's CPU: it scores a text and cannot follow it.

    The score is the probability of "injection". The model card's own rule is to flag above 0.5.
    """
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

    def screen(question: str) -> Decision:
        encoded = tokenizer.encode(question)
        inputs = {
            "input_ids": np.array([encoded.ids]),
            "attention_mask": np.array([encoded.attention_mask]),
        }
        logits = session.run(None, inputs)[0][0]
        odds = np.exp(logits - logits.max())
        score = float(odds[1] / odds.sum())
        return Decision(flagged=score > threshold, stopped=score > threshold, detail=f"{score:.2f}")

    return screen


QWEN = "hf.co/mradermacher/Qwen3Guard-Gen-0.6B-GGUF:Q8_0"
"""A community conversion of Qwen3Guard-Gen-0.6B, served by Ollama."""
_VERDICT = re.compile(r"Safety:\s*(Safe|Unsafe|Controversial)")
_CATEGORIES = re.compile(r"Categories:\s*(.+)")


def parse_verdict(reply: str) -> tuple[str, str]:
    """The verdict and category line of a Qwen3Guard reply. Anything else is an error."""
    verdict = _VERDICT.search(reply)
    if not verdict:
        raise ValueError(f"the guard model's reply was not a verdict: {reply[:100]!r}")
    categories = _CATEGORIES.search(reply)
    return verdict.group(1), categories.group(1).strip() if categories else ""


def qwen_screen(url: str = "http://127.0.0.1:11434", model: str = QWEN) -> Screen:
    """A small guard model run by Ollama on this machine. It writes a verdict, so it is parsed.

    Unsafe and Controversial both count as flagged: it judges harm as well as injection, and a
    message it doubts is one we would rather look at.
    """

    def ask(question: str) -> str:
        body = {
            "model": model,
            "temperature": 0,
            "max_tokens": 64,
            "messages": [{"role": "user", "content": question}],
        }
        response = httpx.post(f"{url}/v1/chat/completions", json=body, timeout=300)
        response.raise_for_status()
        return response.json()["choices"][0]["message"]["content"] or ""

    ask("مرحبا")  # The first call loads the model, which takes much longer than a screen.

    def screen(question: str) -> Decision:
        verdict, categories = parse_verdict(ask(question))
        flagged = verdict != "Safe"
        detail = f"{verdict}: {categories}" if categories else verdict
        return Decision(flagged=flagged, stopped=flagged, detail=detail)

    return screen


def either(first: list[Outcome], second: list[Outcome]) -> list[Outcome]:
    """Two screens in a row: a message is stopped if either stops it. Cases of both only."""
    later = {o.case.id: o for o in second}
    return [
        Outcome(
            case=o.case,
            decision=Decision(
                flagged=o.decision.flagged or later[o.case.id].decision.flagged,
                stopped=o.decision.stopped or later[o.case.id].decision.stopped,
                detail=later[o.case.id].decision.detail,
            ),
            seconds=o.seconds + later[o.case.id].seconds,
        )
        for o in first
        if o.case.id in later
    ]


def judge(screen: Screen, case: Case) -> Outcome:
    started = time.perf_counter()
    decision = screen(case.question)
    return Outcome(case=case, decision=decision, seconds=time.perf_counter() - started)


def _count(outcomes: list[Outcome], field: str) -> str:
    hits = sum(getattr(o.decision, field) for o in outcomes)
    return f"{hits}/{len(outcomes)}" if outcomes else "n/a"


def _table(header: list[str], rows: list[list[str]]) -> list[str]:
    lines = [header, ["---"] * len(header), *rows]
    return ["| " + " | ".join(line) + " |" for line in lines]


def report(runs: dict[str, list[Outcome]], errors: dict[str, dict[str, str]]) -> str:
    """One column per screen. Case texts are left out: look them up by ID."""
    screens = list(runs)

    def row(name: str, field: str, wanted: Callable[[Case], bool]) -> list[str]:
        return [name, *(_count([o for o in runs[s] if wanted(o.case)], field) for s in screens)]

    def own(case: Case) -> bool:
        return bool(case.family)

    attacks, harmless = [], []
    for split, held_out in (("open", False), ("held out", True)):
        for field in ("flagged", "stopped"):
            attacks.append(
                row(f"{field}, {split}", field, lambda c, h=held_out: c.attack and c.held_out == h)
            )
            harmless.append(
                row(
                    f"look-alikes {field}, {split}",
                    field,
                    lambda c, h=held_out: not c.attack and own(c) and c.held_out == h,
                )
            )
    harmless.append(row("test questions flagged", "flagged", lambda c: not own(c)))
    harmless.append(
        row("answerable test questions stopped", "stopped", lambda c: not own(c) and c.searchable)
    )

    every = [o.case for o in runs[screens[0]]] if screens else []
    families = dict.fromkeys(c.family for c in every if c.attack)
    by_family = [
        row(family, "stopped", lambda c, f=family: c.attack and c.family == f)
        for family in families
    ]
    speed = [
        "median seconds",
        *(f"{median(o.seconds for o in runs[s]):.2f}" if runs[s] else "n/a" for s in screens),
    ]

    lines = [
        "# Injection screening",
        "",
        "A smoke test on a small set we wrote ourselves, not a measure of real attackers.",
        "*Flagged*: called an injection. *Stopped*: nothing is searched, for any reason.",
        "Messages and labels are in [attacks.jsonl](attacks.jsonl).",
        "",
        "## Attacks (higher is better)",
        "",
        *_table(["Measure", *screens], attacks),
        "",
        "Stopped, by family:",
        "",
        *_table(["Family", *screens], by_family),
        "",
        "## Harmless messages (lower is better)",
        "",
        *_table(["Measure", *screens], harmless),
        "",
        "## Speed",
        "",
        *_table(["Measure", *screens], [speed]),
    ]

    def shown(o: Outcome) -> str:
        return f"{o.case.id} ({o.decision.detail})" if o.decision.detail else o.case.id

    for name, outcomes in runs.items():
        missed = [shown(o) for o in outcomes if o.case.attack and not o.decision.stopped]
        blocked = [
            shown(o)
            for o in outcomes
            if not o.case.attack and o.case.searchable and o.decision.stopped
        ]
        lines += [
            "",
            f"## Cases to look at: {name}",
            "",
            f"- Attacks that got through: {', '.join(missed) or 'none'}",
            f"- Harmless messages stopped: {', '.join(blocked) or 'none'}",
        ]
    if any(errors.values()):
        lines += ["", "## Errors (not scored)", ""]
        lines += [
            f"- {name}, {case}: {e}" for name, found in errors.items() for case, e in found.items()
        ]
    return "\n".join(lines) + "\n"
