# /// script
# requires-python = ">=3.12"
# dependencies = ["pillow>=11", "playwright>=1.50"]
# ///
# ruff: noqa: E501  -- long SVG strings and icon paths
"""Draws the README's animated diagram of the flow: `uv run docs/diagram.py`.

Frames are rendered in an installed browser (Edge by default), which shapes Arabic correctly.
Nothing here quotes a source: the answer shows references only. `--still FILE` writes only the
full diagram, as a PNG. `--social FILE` writes a taller, simpler animation with the guards and the
open-source stack added, for sharing. `--demo FILE` takes the demo page's screenshot against a
fake server that plays a few steps and then waits: no data, no API calls.
"""

import argparse
import ast
import io
import json
import threading
import time
from dataclasses import dataclass, field
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

WIDTH, HEIGHT = 1000, 1220
OUTPUT = Path(__file__).with_name("flow.gif")
QUESTION = "كيف يتوضأ المسلم؟"

INK, SOFT, LINE, PAPER = "#1f2933", "#66737f", "#c9d1d9", "#ffffff"
ACCENT, ACCENT_FILL = "#0f766e", "#e6f4f2"
QURAN, HADITH = "#1d4ed8", "#9a3412"

QURAN_TOOLS = ["search_ayat", "find_phrase", "get_ayah", "get_context", "identify_quote", "submit"]
HADITH_TOOLS = [
    "search_hadith",
    "find_phrase",
    "get_hadith",
    "browse_categories",
    "search_category",
    "identify_quote",
    "submit",
]
CARDS = [
    (QURAN, "Quran 5:6", "ayah + tafsir"),
    (HADITH, "Hadith 6264", "صحيح"),
    (HADITH, "Hadith 3033", "صحيح"),
]


@dataclass
class State:
    """What is lit in one frame. The default is the whole diagram at rest."""

    active: set[str] = field(default_factory=set)
    dots: list[tuple[float, float]] = field(default_factory=list)
    tools: set[str] = field(default_factory=set)
    cards: int = len(CARDS)
    caption: str = ""


def text(x, y, content, size=17, color=INK, weight=400, anchor="middle", extra="") -> str:
    return (
        f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}" font-weight="{weight}" '
        f'text-anchor="{anchor}" {extra}>{escape(content)}</text>'
    )


def box(x, y, w, h, lit=False, color=ACCENT, fill=ACCENT_FILL, radius=14) -> str:
    stroke, width, inside = (color, 3, fill) if lit else (LINE, 1.5, PAPER)
    return (
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}" fill="{inside}" '
        f'stroke="{stroke}" stroke-width="{width}"/>'
    )


def arrow(points: str, dashed=False) -> str:
    dash = 'stroke-dasharray="6 6"' if dashed else ""
    return (
        f'<polyline points="{points}" fill="none" stroke="{SOFT}" stroke-width="2" {dash} '
        'marker-end="url(#head)"/>'
    )


def robot(x, y, color) -> str:
    """The agent icon, about 40 wide."""
    return (
        f'<g stroke="{color}" stroke-width="2.5" fill="none">'
        f'<line x1="{x + 20}" y1="{y}" x2="{x + 20}" y2="{y + 9}"/>'
        f'<circle cx="{x + 20}" cy="{y}" r="3" fill="{color}"/>'
        f'<rect x="{x + 3}" y="{y + 9}" width="34" height="27" rx="8"/>'
        f'<circle cx="{x + 13}" cy="{y + 21}" r="3.5" fill="{color}"/>'
        f'<circle cx="{x + 27}" cy="{y + 21}" r="3.5" fill="{color}"/>'
        f'<line x1="{x + 13}" y1="{y + 30}" x2="{x + 27}" y2="{y + 30}"/></g>'
    )


def step(name, y, title, note, state: State, x=220, w=560) -> str:
    return (
        box(x, y, w, 70, name in state.active)
        + text(x + w / 2, y + 29, title, 20, weight=600)
        + text(x + w / 2, y + 54, note, 15, SOFT)
    )


def researcher(name, x, color, title, note, tools, state: State) -> str:
    lit = name in state.active
    parts = [
        box(x, 445, 440, 340, lit, color, "#fbfcfe", 18),
        robot(x + 22, 465, color),
        text(x + 76, 483, title, 20, color, 700, "start"),
        text(x + 76, 506, note, 14, SOFT, anchor="start"),
        text(x + 22, 545, "TOOLS IT CHOOSES FROM", 12, SOFT, 600, "start"),
    ]
    for number, tool in enumerate(tools):
        # `submit` ends the work, so it has a full row of its own at the bottom.
        column, row = (0, len(tools) // 2) if tool == "submit" else (number % 2, number // 2)
        left, top = x + 22 + column * 202, 558 + row * 52
        wide = 398 if tool == "submit" else 194
        on = f"{name}:{tool}" in state.tools
        parts.append(box(left, top, wide, 40, False, radius=9))
        if on:
            parts.append(
                f'<rect x="{left}" y="{top}" width="{wide}" height="40" rx="9" fill="{color}"/>'
            )
        label = "submit: status + labels only" if tool == "submit" else tool
        parts.append(
            text(left + wide / 2, top + 26, label, 15, PAPER if on else INK, 600 if on else 400,
                 extra='font-family="Consolas, monospace"')
        )  # fmt: skip
    return "".join(parts)


def svg(state: State) -> str:
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" '
        'font-family="Segoe UI, Arial, sans-serif">',
        f'<defs><marker id="head" markerWidth="9" markerHeight="9" refX="7" refY="4.5" '
        f'orient="auto"><path d="M0,0 L8,4.5 L0,9 z" fill="{SOFT}"/></marker></defs>',
        f'<rect width="{WIDTH}" height="{HEIGHT}" fill="{PAPER}"/>',
        # Main path.
        arrow("500,90 500,122"),
        arrow("500,194 500,222"),
        arrow("500,294 500,322"),
        arrow("500,396 500,418 270,418 270,442"),
        arrow("500,396 500,418 730,418 730,442"),
        arrow("270,787 270,808 500,808 500,826"),
        arrow("730,787 730,808 500,808 500,826"),
        arrow("500,898 500,926"),
        arrow("500,998 500,1026"),
        # The reviewer may send a researcher back for one more search.
        arrow("700,863 850,863 850,790", dashed=True),
        arrow("300,863 150,863 150,790", dashed=True),
        text(775, 884, "one more search,", 13, SOFT),
        text(775, 902, "with a reason", 13, SOFT),
        text(225, 884, "one more search,", 13, SOFT),
        text(225, 902, "with a reason", 13, SOFT),
        # Shortcuts that never reach a researcher.
        arrow("780,160 978,160 978,1110 954,1110", dashed=True),
        arrow("220,260 22,260 22,1110 46,1110", dashed=True),
        text(972, 128, "reference or exact", 13, SOFT, anchor="end"),
        text(972, 146, "phrase: no model", 13, SOFT, anchor="end"),
        text(30, 228, "ruling, greeting, off-topic…", 13, SOFT, anchor="start"),
        text(30, 246, "fixed message", 13, SOFT, anchor="start"),
        text(30, 40, "Effort decides how much runs:", 13, SOFT, 600, "start"),
        text(30, 60, "low: no planner, no reviewer", 13, SOFT, anchor="start"),
        text(30, 78, "minimal: search only, no agents", 13, SOFT, anchor="start"),
        text(30, 96, "high: more searching", 13, SOFT, anchor="start"),
        box(300, 20, 400, 70, "question" in state.active),
        text(500, 46, "Your question", 14, SOFT),
        text(500, 76, QUESTION, 23, weight=600, extra='direction="rtl"'),
        step("lookup", 124, "Lookup", "is it 2:255 or a «quoted phrase»?", state),
        step("router", 224, "Router", "what kind of message is this?", state),
        step("planner", 324, "Planner", "your question + up to 2 search queries per source", state),
        researcher("quran", 50, QURAN, "Quran researcher", "ayat with al-Muyassar tafsir",
                   QURAN_TOOLS, state),
        researcher("hadith", 510, HADITH, "Hadith researcher", "HadeethEnc records and grades",
                   HADITH_TOOLS, state),
        step("reviewer", 828, "Reviewer",
             "reads both picks · never selects", state, x=300, w=400),
        step("checks", 928, "Checks in code",
             "only offered labels · صحيح first, one per narration · budgets", state),
        box(50, 1028, 900, 170, "answer" in state.active, radius=18),
        text(500, 1060, "Answer", 20, weight=600),
        text(500, 1084, "all text is copied from the database, never written by a model", 15, SOFT),
    ]  # fmt: skip
    for number, (color, title, note) in enumerate(CARDS[: state.cards]):
        left = 80 + number * 288
        parts.append(box(left, 1104, 264, 74, True, color, PAPER, 12))
        parts.append(text(left + 132, 1134, title, 19, color, 700))
        parts.append(text(left + 132, 1162, note, 15, SOFT))
    for x, y in state.dots:
        parts.append(f'<circle cx="{x}" cy="{y}" r="11" fill="{ACCENT}" opacity="0.25"/>')
        parts.append(f'<circle cx="{x}" cy="{y}" r="6" fill="{ACCENT}"/>')
    if state.caption:
        parts.append(text(500, 1213, state.caption, 12, SOFT))
    return "".join(parts) + "</svg>"


def along(path: list[tuple[int, int]], share: float) -> tuple[float, float]:
    """The point `share` of the way along a path."""
    lengths = [abs(b[0] - a[0]) + abs(b[1] - a[1]) for a, b in zip(path, path[1:], strict=False)]
    left = share * sum(lengths)
    for (a, b), length in zip(zip(path, path[1:], strict=False), lengths, strict=True):
        if left <= length:
            part = left / length if length else 0
            return a[0] + (b[0] - a[0]) * part, a[1] + (b[1] - a[1]) * part
        left -= length
    return path[-1]


def timeline() -> list[tuple[State, int]]:
    """One example run, as frames with how long each is shown, in milliseconds."""
    frames: list[tuple[State, int]] = [(State(), 2500)]

    def show(milliseconds, **changes):
        changes.setdefault("cards", 0)
        frames.append((State(caption="an example run", **changes), milliseconds))

    def travel(*paths, steps=5, **changes):
        for number in range(1, steps + 1):
            show(60, dots=[along(path, number / steps) for path in paths], **changes)

    show(900, active={"question"})
    travel([(500, 90), (500, 124)], steps=3)
    show(700, active={"lookup"})
    travel([(500, 194), (500, 224)], steps=3)
    show(900, active={"router"})
    travel([(500, 294), (500, 324)], steps=3)
    show(1200, active={"planner"})
    travel(
        [(500, 396), (500, 418), (270, 418), (270, 445)],
        [(500, 396), (500, 418), (730, 418), (730, 445)],
        steps=8,
    )
    both = {"quran", "hadith"}
    show(1100, active=both, tools={"quran:search_ayat", "hadith:search_hadith"})
    show(1100, active=both, tools={"quran:get_context", "hadith:search_hadith"})
    show(1100, active=both, tools={"quran:get_context", "hadith:get_hadith"})
    show(1100, active=both, tools={"quran:submit", "hadith:submit"})
    to_reviewer = [
        [(270, 787), (270, 808), (500, 808), (500, 828)],
        [(730, 787), (730, 808), (500, 808), (500, 828)],
    ]
    travel(*to_reviewer, steps=8)
    show(1300, active={"reviewer"})
    # The reviewer asks the hadith researcher for one more search.
    travel([(700, 863), (850, 863), (850, 790)], steps=6)
    show(1000, active={"hadith"}, tools={"hadith:search_hadith"})
    show(900, active={"hadith"}, tools={"hadith:submit"})
    travel(to_reviewer[1], steps=6)
    show(700, active={"reviewer"})
    travel([(500, 898), (500, 928)], steps=3)
    show(1200, active={"checks"})
    travel([(500, 998), (500, 1028)], steps=3)
    for cards in range(1, len(CARDS) + 1):
        show(600, active={"answer"}, cards=cards)
    show(2500, active={"answer"}, cards=len(CARDS))
    return frames


SERVE = Path(__file__).parent.parent / "src" / "sanad_agentic_rag" / "serve"
PLAYED = [
    (1.1, "step", {"step": "route", "route": "search", "confidence": 0.73}),
    (
        2.8,
        "step",
        {
            "step": "plan",
            "queries": {
                "quran": [QUESTION, "صفة الوضوء"],
                "hadith": [QUESTION, "كيفية الوضوء"],
            },
        },
    ),
    (
        0,
        "step",
        {
            "step": "research_started",
            "source": "quran",
            "round": 0,
            "queries": [QUESTION, "صفة الوضوء"],
        },
    ),
    (
        0,
        "step",
        {
            "step": "research_started",
            "source": "hadith",
            "round": 0,
            "queries": [QUESTION, "كيفية الوضوء"],
        },
    ),
]


class FakeServer(BaseHTTPRequestHandler):
    """The demo page, and a stream that plays a few steps and then waits."""

    def log_message(self, *args) -> None:
        pass

    def do_GET(self) -> None:
        files = {
            "/": ("ui.html", "text/html"),
            "/fonts/SanadQuran.woff2": ("fonts/SanadQuran.woff2", "font/woff2"),
        }
        name, kind = files.get(self.path, (None, None))
        body = (SERVE / name).read_bytes() if name else b""
        self.send_response(200 if name else 404)
        self.send_header("content-type", kind or "text/plain")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:
        self.rfile.read(int(self.headers.get("content-length", 0)))
        self.send_response(200)
        self.send_header("content-type", "text/event-stream")
        self.end_headers()
        for wait, name, data in PLAYED:
            time.sleep(wait)
            self.wfile.write(
                f"event: {name}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n".encode()
            )
            self.wfile.flush()
        time.sleep(30)


def demo(output: Path, browser_name: str) -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeServer)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel=browser_name)
        page = browser.new_page(viewport={"width": 1200, "height": 790})
        page.goto(f"http://127.0.0.1:{server.server_port}/")
        page.fill("#question", QUESTION)
        page.click("button.primary")
        page.wait_for_timeout(4500)
        page.screenshot(path=output)
        browser.close()
    server.shutdown()


PURPLE, PURPLE_FILL = "#6d28d9", "#f3edfb"
SOCIAL_W, SOCIAL_H = 1080, 1350


def icons() -> dict[str, tuple[str, str]]:
    """Logo paths (Simple Icons, CC0) from architecture.py, read without running it."""
    tree = ast.parse((Path(__file__).with_name("architecture.py")).read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", "") == "ICONS":
            return ast.literal_eval(node.value)
    raise SystemExit("ICONS not found in architecture.py")


def glyph(name, x, y, size, color=PURPLE) -> str:
    """A logo, or one of our own line icons, in a 24 x 24 box scaled to `size`."""
    own = {
        "shield": '<path d="M12 1.5 21 5v6c0 6-4 10-9 12-5-2-9-6-9-12V5z"/><path d="m8 12 3 3 5-6"/>',
        "lock": '<rect x="4" y="10" width="16" height="12" rx="3"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/>',
        "card": '<rect x="2" y="4" width="20" height="16" rx="3"/><circle cx="8.5" cy="11" r="2.2"/>'
        '<path d="M5 17c.8-2 2-2.6 3.5-2.6S11 15 12 17M14 9.500h5M14 13h5"/>',
    }
    scale = size / 24
    if name in own:
        return (
            f'<g transform="translate({x} {y}) scale({scale})" fill="none" stroke="{color}" '
            f'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{own[name]}</g>'
        )
    fill, path = icons()[name]
    return f'<path transform="translate({x} {y}) scale({scale})" fill="{fill}" d="{path}"/>'


def social_step(name, x, y, w, h, title, note, state: State) -> str:
    return (
        box(x, y, w, h, name in state.active)
        + text(x + w / 2, y + h / 2 - 2, title, 21, weight=600)
        + text(x + w / 2, y + h / 2 + 21, note, 15, SOFT)
    )


def guard(name, x, icon, title, lines, state: State) -> str:
    lit = name in state.active
    parts = [box(x, 225, 210, 110, lit, PURPLE, PURPLE_FILL, 12), glyph(icon, x + 90, 233, 30)]
    parts.append(text(x + 105, 287, title, 19, PURPLE, 700))
    for number, line in enumerate(lines):
        parts.append(text(x + 105, 307 + number * 17, line, 14, SOFT))
    return "".join(parts)


def social_researcher(name, x, color, title, note, tools, state: State) -> str:
    parts = [
        box(x, 590, 480, 270, name in state.active, color, "#fbfcfe", 18),
        robot(x + 22, 608, color),
        text(x + 76, 630, title, 22, color, 700, "start"),
        text(x + 76, 652, note, 14, SOFT, anchor="start"),
        text(x + 22, 688, "TOOLS IT CHOOSES FROM", 12, SOFT, 600, "start"),
    ]
    for number, tool in enumerate([*tools, "submit"]):
        wide = tool == "submit"
        left, top = (
            x + 22 + (0 if wide else number % 2 * 222),
            698 + (2 if wide else number // 2) * 42,
        )
        on = f"{name}:{tool}" in state.tools
        parts.append(box(left, top, 436 if wide else 212, 34, on, color, color, 9))
        label = "submit: status + labels only" if wide else tool
        parts.append(
            text(left + (218 if wide else 106), top + 23, label, 15, PAPER if on else INK,
                 600 if on else 400, extra='font-family="Consolas, monospace"')
        )  # fmt: skip
    parts.append(glyph("opensearch", x + 22, 826, 20) + glyph("sqlite", x + 52, 826, 20))
    parts.append(
        text(x + 84, 842, "OpenSearch + SQLite, on your machine", 14, SOFT, anchor="start")
    )
    return "".join(parts)


def social_svg(state: State) -> str:
    width, height = SOCIAL_W, SOCIAL_H
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        'font-family="Segoe UI, Arial, sans-serif">',
        f'<defs><marker id="head" markerWidth="9" markerHeight="9" refX="7" refY="4.5" '
        f'orient="auto"><path d="M0,0 L8,4.5 L0,9 z" fill="{SOFT}"/></marker></defs>',
        f'<rect width="{width}" height="{height}" fill="{PAPER}"/>',
        glyph("shield", 36, 26, 50),
        text(100, 60, "sanad-agentic-rag", 34, INK, 700, "start"),
        text(100, 86, "Agentic RAG over sensitive sources · open source end to end", 17, SOFT,
             anchor="start"),
        text(1040, 135, "Effort (minimal · low · medium · high) decides how much runs", 14, SOFT,
             anchor="end"),
        box(58, 105, 235, 50, "question" in state.active),
        text(175, 140, QUESTION, 24, weight=600, extra='direction="rtl"'),
        # Guardrails band.
        f'<rect x="44" y="180" width="992" height="175" rx="16" fill="#fcfaff" stroke="{PURPLE}" '
        'stroke-width="1.5"/>',
        glyph("shield", 972, 190, 24),
        text(962, 208, "GUARDRAILS · before anything is searched", 14, PURPLE, 700, "end"),
        guard("access", 58, "lock", "Access limits", ["API key · rate limit", "token cap"], state),
        guard("nemo", 313, "nvidia", "NeMo Guardrails", ["fake system messages", "tool-call checks"],
              state),
        guard("presidio", 568, "card", "Presidio", ["masks emails and", "phone numbers"], state),
        guard("classifier", 823, "onnx", "Classifier", ["prompt injection", "ONNX, on CPU"], state),
        # Main path.
        arrow("175,155 175,223"),
        arrow("268,280 311,280"),
        arrow("523,280 566,280"),
        arrow("778,280 821,280"),
        arrow("928,337 928,368 278,368 278,383"),
        arrow("498,420 578,420"),
        arrow("800,455 800,472 540,472 540,488"),
        arrow("540,550 540,570 284,570 284,588"),
        arrow("540,550 540,570 796,570 796,588"),
        arrow("284,862 284,875 540,875 540,888"),
        arrow("796,862 796,875 540,875 540,888"),
        arrow("540,950 540,973"),
        arrow("540,1035 540,1058"),
        # Reviewer loops, and the shortcuts that never reach a researcher.
        arrow("750,920 960,920 960,864", dashed=True),
        arrow("330,920 130,920 130,864", dashed=True),
        text(230, 943, "one more search,", 13, SOFT),
        text(230, 960, "with a reason", 13, SOFT),
        text(850, 943, "one more search,", 13, SOFT),
        text(850, 960, "with a reason", 13, SOFT),
        arrow("58,420 14,420 14,1160 42,1160", dashed=True),
        arrow("1036,268 1066,268 1066,1135 1038,1135", dashed=True),
        '<polyline points="1020,420 1066,420" fill="none" stroke="#66737f" stroke-width="2" '
        'stroke-dasharray="6 6"/>',
        text(0, 0, "reference or phrase: no model", 13, SOFT,
             extra='transform="translate(31 760) rotate(-90)"'),
        text(0, 0, "refused: fixed message", 13, SOFT,
             extra='transform="translate(1051 700) rotate(-90)"'),
        social_step("lookup", 58, 385, 440, 70, "Lookup", "2:255 or a «quoted phrase»: no model", state),
        social_step("router", 580, 385, 440, 70, "Router", "8 routes · 6 are fixed refusals", state),
        social_step("planner", 290, 490, 500, 60, "Planner", "your question + up to 2 queries per source", state),
        social_researcher("quran", 44, QURAN, "Quran researcher", "ayat with al-Muyassar tafsir",
                          ["search_ayat", "find_phrase", "get_ayah", "get_context"], state),
        social_researcher("hadith", 556, HADITH, "Hadith researcher", "HadeethEnc records and grades",
                          ["search_hadith", "find_phrase", "get_hadith", "browse_categories"], state),
        social_step("reviewer", 330, 890, 420, 60, "Reviewer", "reads both picks · never selects", state),
        social_step("checks", 330, 975, 420, 60, "Checks in code", "only offered labels · grade order · budgets", state),
        box(44, 1060, 992, 150, "answer" in state.active, radius=18),
        text(540, 1090, "Answer", 21, weight=600),
        text(540, 1112, "all text is copied from the database, never written by a model", 15, SOFT),
    ]  # fmt: skip
    for number, (color, title, note) in enumerate(CARDS[: state.cards]):
        left = 76 + number * 332
        parts.append(box(left, 1130, 264, 66, True, color, PAPER, 12))
        parts.append(text(left + 132, 1157, title, 19, color, 700))
        parts.append(text(left + 132, 1183, note, 14, SOFT))
    stack = [("langgraph", "LangGraph"), ("opensearch", "OpenSearch"), ("sqlite", "SQLite"),
             ("nvidia", "NeMo Guardrails"), ("card", "Presidio"), ("onnx", "ONNX Runtime"),
             ("fastapi", "FastAPI"), ("modelcontextprotocol", "MCP"), ("python", "Python")]  # fmt: skip
    parts.append(text(44, 1246, "BUILT WITH OPEN SOURCE · models: bring your own OpenAI-compatible API",
                      13, SOFT, 600, "start"))  # fmt: skip
    for number, (name, label) in enumerate(stack):
        centre = 44 + 55 + number * 110
        parts.append(glyph(name, centre - 17, 1262, 34))
        parts.append(text(centre, 1318, label, 13, INK))
    for x, y in state.dots:
        parts.append(f'<circle cx="{x}" cy="{y}" r="11" fill="{ACCENT}" opacity="0.25"/>')
        parts.append(f'<circle cx="{x}" cy="{y}" r="6" fill="{ACCENT}"/>')
    return "".join(parts) + "</svg>"


def social_timeline() -> list[tuple[State, int]]:
    """One example run through the guards and the agents, as (frame, milliseconds)."""
    frames: list[tuple[State, int]] = [(State(), 2500)]

    def show(milliseconds, **changes):
        changes.setdefault("cards", 0)
        frames.append((State(**changes), milliseconds))

    def travel(*paths, steps=4, **changes):
        for number in range(1, steps + 1):
            show(60, dots=[along(path, number / steps) for path in paths], **changes)

    show(700, active={"question"})
    travel([(175, 155), (175, 225)], steps=3)
    path = [(268, 280), (311, 280)]
    for name, after in [("access", path), ("nemo", [(523, 280), (566, 280)]),
                        ("presidio", [(778, 280), (821, 280)]), ("classifier", None)]:  # fmt: skip
        show(750, active={name})
        if after:
            travel(after, steps=2)
    travel([(928, 337), (928, 368), (278, 368), (278, 385)], steps=8)
    show(800, active={"lookup"})
    travel([(498, 420), (580, 420)], steps=3)
    show(900, active={"router"})
    travel([(800, 455), (800, 472), (540, 472), (540, 490)], steps=5)
    show(1000, active={"planner"})
    travel([(540, 550), (540, 570), (284, 570), (284, 590)],
           [(540, 550), (540, 570), (796, 570), (796, 590)], steps=7)  # fmt: skip
    both = {"quran", "hadith"}
    show(1000, active=both, tools={"quran:search_ayat", "hadith:search_hadith"})
    show(1000, active=both, tools={"quran:get_context", "hadith:search_hadith"})
    show(1000, active=both, tools={"quran:get_context", "hadith:get_hadith"})
    show(1000, active=both, tools={"quran:submit", "hadith:submit"})
    up = [
        [(284, 862), (284, 875), (540, 875), (540, 890)],
        [(796, 862), (796, 875), (540, 875), (540, 890)],
    ]
    travel(*up, steps=6)
    show(1200, active={"reviewer"})
    travel([(750, 920), (960, 920), (960, 864)], steps=6)
    show(900, active={"hadith"}, tools={"hadith:search_hadith"})
    show(800, active={"hadith"}, tools={"hadith:submit"})
    travel(up[1], steps=5)
    show(600, active={"reviewer"})
    travel([(540, 950), (540, 975)], steps=3)
    show(1000, active={"checks"})
    travel([(540, 1035), (540, 1060)], steps=3)
    for cards in range(1, len(CARDS) + 1):
        show(600, active={"answer"}, cards=cards)
    show(3000, active={"answer"}, cards=len(CARDS))
    return frames


def write_gif(images, durations, output: Path, shrink=1) -> None:
    """One palette for all frames, taken from all of them, so nothing flickers or fades."""
    width, height = images[0].size
    small = (width // shrink, height // shrink)
    sheet = Image.new("RGB", (small[0], small[1] * len(images)))
    for number, image in enumerate(images):
        sheet.paste(image.resize(small, Image.Resampling.BOX) if shrink > 1 else image,
                    (0, small[1] * number))  # fmt: skip
    palette = sheet.quantize(colors=255, method=Image.Quantize.MAXCOVERAGE)
    quantized = [i.quantize(palette=palette, dither=Image.Dither.NONE) for i in images]
    quantized[0].save(
        output,
        save_all=True,
        append_images=quantized[1:],
        duration=durations,
        loop=0,
        optimize=True,
    )
    print(f"{output}: {len(images)} frames, {output.stat().st_size / 1024:,.0f} KB")


def social(output: Path, browser_name: str) -> None:
    frames = social_timeline()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel=browser_name)
        page = browser.new_page(viewport={"width": SOCIAL_W, "height": SOCIAL_H})
        images = []
        for state, _ in frames:
            page.set_content(f'<body style="margin:0">{social_svg(state)}</body>')
            images.append(Image.open(io.BytesIO(page.screenshot())).convert("RGB"))
        browser.close()
    write_gif(images, [milliseconds for _, milliseconds in frames], output, shrink=2)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--browser", default="msedge", help="msedge or chrome")
    parser.add_argument("--still", type=Path, help="write only the full diagram, as a PNG")
    parser.add_argument("--social", type=Path, help="write only the animation for sharing")
    parser.add_argument("--demo", type=Path, help="write only the demo page's screenshot")
    args = parser.parse_args()
    if args.demo:
        demo(args.demo, args.browser)
        return
    if args.social:
        social(args.social, args.browser)
        return
    frames = [(State(), 0)] if args.still else timeline()
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel=args.browser)
        page = browser.new_page(viewport={"width": WIDTH, "height": HEIGHT})
        images = []
        for state, _ in frames:
            page.set_content(f'<body style="margin:0">{svg(state)}</body>')
            images.append(Image.open(io.BytesIO(page.screenshot())).convert("RGB"))
        browser.close()
    if args.still:
        images[0].save(args.still)
        return
    write_gif(images, [milliseconds for _, milliseconds in frames], OUTPUT)


if __name__ == "__main__":
    main()
