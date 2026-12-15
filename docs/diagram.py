# /// script
# requires-python = ">=3.12"
# dependencies = ["pillow>=11", "playwright>=1.50"]
# ///
"""Draws the README's animated diagram of the flow: `uv run docs/diagram.py`.

Frames are rendered in an installed browser (Edge by default), which shapes Arabic correctly.
Nothing here quotes a source: the answer shows references only. `--still FILE` writes only the
full diagram, as a PNG. `--demo FILE` takes the demo page's screenshot against a fake server that
plays a few steps and then waits: no data, no API calls.
"""

import argparse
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


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--browser", default="msedge", help="msedge or chrome")
    parser.add_argument("--still", type=Path, help="write only the full diagram, as a PNG")
    parser.add_argument("--demo", type=Path, help="write only the demo page's screenshot")
    args = parser.parse_args()
    if args.demo:
        demo(args.demo, args.browser)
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
    # One palette for all frames, taken from all of them, so nothing flickers or fades.
    sheet = Image.new("RGB", (WIDTH, HEIGHT * len(images)))
    for number, image in enumerate(images):
        sheet.paste(image, (0, HEIGHT * number))
    palette = sheet.quantize(colors=255, method=Image.Quantize.MAXCOVERAGE)
    quantized = [i.quantize(palette=palette, dither=Image.Dither.NONE) for i in images]
    quantized[0].save(
        OUTPUT,
        save_all=True,
        append_images=quantized[1:],
        duration=[milliseconds for _, milliseconds in frames],
        loop=0,
        optimize=True,
    )
    print(f"{OUTPUT}: {len(images)} frames, {OUTPUT.stat().st_size / 1024:,.0f} KB")


if __name__ == "__main__":
    main()
