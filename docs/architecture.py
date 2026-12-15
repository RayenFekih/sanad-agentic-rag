# ruff: noqa: E501  -- the icon paths are long strings
"""Draws the README's architecture picture: `python docs/architecture.py` writes architecture.svg.

Plain SVG with no dependencies. Colour says what kind of part a box is, and the legend at the
bottom spells it out. After changing the code's structure, edit the boxes below and run it again.
"""

from html import escape
from pathlib import Path

OUTPUT = Path(__file__).with_name("architecture.svg")
WIDTH, HEIGHT = 1200, 930

INK, SOFT, LINE = "#1f2933", "#66737f", "#c9d1d9"
KINDS = {  # fill, border, dashed
    "own": ("#e6f4f2", "#0f766e", False),
    "lib": ("#ffffff", "#8896a5", False),
    "guard": ("#f3edfb", "#6d28d9", False),
    "ext": ("#f8fafc", "#8896a5", True),
    "store": ("#eef3fb", "#1d4ed8", False),
    "quran": ("#ffffff", "#1d4ed8", False),
    "hadith": ("#ffffff", "#9a3412", False),
}
ICONS = {  # Simple Icons (CC0), 24 x 24: colour and path. The marks belong to their owners.
    "python": (
        "#3776AB",
        "M11.858 0c-.978.005-1.913.088-2.736.234C6.7.662 6.26 1.558 6.26 3.21v2.182h5.725v.727H4.111c-1.664 0-3.121 1-3.577 2.903-.526 2.181-.549 3.542 0 5.82.407 1.694 1.379 2.902 3.043 2.902h1.969v-2.616c0-1.89 1.635-3.557 3.576-3.557h5.72c1.591 0 2.862-1.31 2.862-2.91v-5.45c0-1.553-1.309-2.718-2.863-2.977A18 18 0 0 0 11.858 0M8.762 1.755c.591 0 1.074.491 1.074 1.095 0 .601-.483 1.087-1.074 1.087A1.08 1.08 0 0 1 7.688 2.85c0-.604.48-1.095 1.074-1.095m9.656 4.364v2.543c0 1.971-1.671 3.63-3.577 3.63H9.122c-1.566 0-2.862 1.34-2.862 2.91v5.452c0 1.551 1.349 2.464 2.862 2.91 1.813.532 3.55.628 5.72 0 1.44-.418 2.862-1.258 2.862-2.91V18.47h-5.719v-.727h8.582c1.664 0 2.284-1.16 2.862-2.903.598-1.793.573-3.518 0-5.819-.41-1.656-1.196-2.903-2.862-2.903zm-3.216 13.807a1.08 1.08 0 0 1 1.074 1.088c0 .604-.48 1.094-1.074 1.094-.592 0-1.075-.49-1.075-1.094 0-.601.483-1.088 1.075-1.088",
    ),
    "modelcontextprotocol": (
        "#000000",
        "M13.85 0a4.16 4.16 0 0 0-2.95 1.217L1.456 10.66a.835.835 0 0 0 0 1.18.835.835 0 0 0 1.18 0l9.442-9.442a2.49 2.49 0 0 1 3.541 0 2.49 2.49 0 0 1 0 3.541L8.59 12.97l-.1.1a.835.835 0 0 0 0 1.18.835.835 0 0 0 1.18 0l.1-.098 7.03-7.034a2.49 2.49 0 0 1 3.542 0l.049.05a2.49 2.49 0 0 1 0 3.54l-8.54 8.54a1.96 1.96 0 0 0 0 2.755l1.753 1.753a.835.835 0 0 0 1.18 0 .835.835 0 0 0 0-1.18l-1.753-1.753a.266.266 0 0 1 0-.394l8.54-8.54a4.185 4.185 0 0 0 0-5.9l-.05-.05a4.16 4.16 0 0 0-2.95-1.218c-.2 0-.401.02-.6.048a4.17 4.17 0 0 0-1.17-3.552A4.16 4.16 0 0 0 13.85 0m0 3.333a.84.84 0 0 0-.59.245L6.275 10.56a4.186 4.186 0 0 0 0 5.902 4.186 4.186 0 0 0 5.902 0L19.16 9.48a.835.835 0 0 0 0-1.18.835.835 0 0 0-1.18 0l-6.985 6.984a2.49 2.49 0 0 1-3.54 0 2.49 2.49 0 0 1 0-3.54l6.983-6.985a.835.835 0 0 0 0-1.18.84.84 0 0 0-.59-.245",
    ),
    "claudecode": (
        "#D97757",
        "M21 10.5h3v3h-3v3h-1.5v3H18v-3h-1.5v3H15v-3H9v3H7.5v-3H6v3H4.5v-3H3v-3H0v-3h3v-6h18Zm-15 0h1.5v-3H6Zm10.5 0H18v-3h-1.5z",
    ),
    "fastapi": (
        "#009688",
        "M12 .0387C5.3729.0384.0003 5.3931 0 11.9988c-.001 6.6066 5.372 11.9628 12 11.9625 6.628.0003 12.001-5.3559 12-11.9625-.0003-6.6057-5.3729-11.9604-12-11.96m-.829 5.4153h7.55l-7.5805 5.3284h5.1828L5.279 18.5436q2.9466-6.5444 5.892-13.0896",
    ),
    "nvidia": (
        "#76B900",
        "M8.948 8.798v-1.43a6.7 6.7 0 0 1 .424-.018c3.922-.124 6.493 3.374 6.493 3.374s-2.774 3.851-5.75 3.851c-.398 0-.787-.062-1.158-.185v-4.346c1.528.185 1.837.857 2.747 2.385l2.04-1.714s-1.492-1.952-4-1.952a6.016 6.016 0 0 0-.796.035m0-4.735v2.138l.424-.027c5.45-.185 9.01 4.47 9.01 4.47s-4.08 4.964-8.33 4.964c-.37 0-.733-.035-1.095-.097v1.325c.3.035.61.062.91.062 3.957 0 6.82-2.023 9.593-4.408.459.371 2.34 1.263 2.73 1.652-2.633 2.208-8.772 3.984-12.253 3.984-.335 0-.653-.018-.971-.053v1.864H24V4.063zm0 10.326v1.131c-3.657-.654-4.673-4.46-4.673-4.46s1.758-1.944 4.673-2.262v1.237H8.94c-1.528-.186-2.73 1.245-2.73 1.245s.68 2.412 2.739 3.11M2.456 10.9s2.164-3.197 6.5-3.533V6.201C4.153 6.59 0 10.653 0 10.653s2.35 6.802 8.948 7.42v-1.237c-4.84-.6-6.492-5.936-6.492-5.936z",
    ),
    "onnx": (
        "#005CED",
        "M23.0325 11.2963c-.0503 0-.1006 0-.1508.0126l-4.021-7.4387c.0754-.1383.1131-.289.1131-.4524 0-.5403-.4398-.9675-.9675-.9675-.2765 0-.5278.113-.7037.3015L9.286 1.156C9.2357.6785 8.821.3016 8.3184.3016c-.5277 0-.9675.4398-.9675.9675 0 .1634.0377.3141.113.4524l-6.245 8.9591c-.0753-.0251-.1633-.0377-.2513-.0377-.5403 0-.9675.4398-.9675.9676 0 .5403.4398.9675.9675.9675h.0377l3.3676 8.3309c-.0503.1257-.088.2639-.088.402 0 .5404.4398.9676.9676.9676.2764 0 .5277-.113.7036-.3015l10.1152.9926c.1005.4273.49.7288.9424.7288.5403 0 .9676-.4398.9676-.9675 0-.2388-.088-.465-.2262-.6283l5.1141-8.8712c.0503.0126.1005.0126.1634.0126.5403 0 .9675-.4398.9675-.9676 0-.5403-.4272-.98-.9675-.98zM17.2272 4.021c.1131.1508.2765.264.4524.3267l-1.533 11.5728c-.1005.0252-.1885.0503-.2764.1005L7.4513 8.708c.0251-.0754.0377-.1634.0377-.2514 0-.0628-.0126-.1256-.0126-.1884zm4.8754 8.5068l-5.177 3.556a1.105 1.105 0 0 0-.1256-.0753L18.3455 4.335h.0126l3.9456 7.288c-.1508.1759-.2388.3895-.2388.6408 0 .1005.0126.1885.0377.2638zM6.3832 7.5016c-.4649.0754-.8293.4775-.8293.955v.0628l-3.4555 2.0481 5.378-7.7026zm.3519 1.91c.1256-.0252.2513-.088.3518-.1634l8.356 7.2628c-.0377.113-.0628.2262-.0628.3518v.0503l-9.311 3.845c-.1382-.201-.3518-.3518-.6031-.402zm8.8963 8.1172c.1257.1382.3016.2513.5026.289l.465 4.046c-.201.1006-.3519.264-.4524.4524l-9.8136-.955zm1.1435.2136c.3267-.1633.5403-.49.5403-.867 0-.088-.0126-.1634-.0377-.2513l4.7372-3.2545-4.8 8.331zm.2513-14.3497l-9.889 4.31-.1131-.0755 1.2565-5.3906h.0377c.3393 0 .6409-.1759.8168-.4397l7.891 1.5706zM1.935 11.6105c0-.0629-.0126-.1257-.0126-.1885l3.9079-2.2995c.0754.0754.1633.1508.2638.201L4.8252 20.243l-3.2043-7.9036c.1885-.176.3142-.4398.3142-.7288Z",
    ),
    "langgraph": (
        "#7FC8FF",
        "M5 19H10A5 5 0 115 14ZM19 14A5 5 0 1114 19H19ZM10 5A5 5 0 105 10V5ZM19 5V10A5 5 0 1014 5Z",
    ),
    "opensearch": (
        "#005EB8",
        "M23.1515 8.8125a.8484.8484 0 0 0-.8484.8485c0 6.982-5.6601 12.6421-12.6421 12.6421a.8485.8485 0 0 0 0 1.6969C17.5802 24 24 17.5802 24 9.661a.8485.8485 0 0 0-.8485-.8485Zm-5.121 5.4375c.816-1.3311 1.6051-3.1058 1.4498-5.5905-.3216-5.1468-4.9832-9.0512-9.3851-8.6281C8.372.1971 6.6025 1.6017 6.7598 4.1177c.0683 1.0934.6034 1.7386 1.473 2.2348.8279.4722 1.8914.7713 3.097 1.1104 1.4563.4096 3.1455.8697 4.4438 1.8265 1.5561 1.1467 2.6198 2.4759 2.2569 4.9606Zm-16.561-9C.6535 6.581-.1355 8.3558.0197 10.8405c.3216 5.1468 4.9832 9.0512 9.385 8.6281 1.7233-.1657 3.4927-1.5703 3.3355-4.0863-.0683-1.0934-.6034-1.7386-1.4731-2.2348-.8278-.4722-1.8913-.7713-3.0969-1.1104-1.4563-.4096-3.1455-.8697-4.4438-1.8265-1.5561-1.1467-2.6198-2.476-2.257-4.9606Z",
    ),
    "sqlite": (
        "#003B57",
        "M21.678.521c-1.032-.92-2.28-.55-3.513.544a8.71 8.71 0 0 0-.547.535c-2.109 2.237-4.066 6.38-4.674 9.544.237.48.422 1.093.544 1.561a13.044 13.044 0 0 1 .164.703s-.019-.071-.096-.296l-.05-.146a1.689 1.689 0 0 0-.033-.08c-.138-.32-.518-.995-.686-1.289-.143.423-.27.818-.376 1.176.484.884.778 2.4.778 2.4s-.025-.099-.147-.442c-.107-.303-.644-1.244-.772-1.464-.217.804-.304 1.346-.226 1.478.152.256.296.698.422 1.186.286 1.1.485 2.44.485 2.44l.017.224a22.41 22.41 0 0 0 .056 2.748c.095 1.146.273 2.13.5 2.657l.155-.084c-.334-1.038-.47-2.399-.41-3.967.09-2.398.642-5.29 1.661-8.304 1.723-4.55 4.113-8.201 6.3-9.945-1.993 1.8-4.692 7.63-5.5 9.788-.904 2.416-1.545 4.684-1.931 6.857.666-2.037 2.821-2.912 2.821-2.912s1.057-1.304 2.292-3.166c-.74.169-1.955.458-2.362.629-.6.251-.762.337-.762.337s1.945-1.184 3.613-1.72C21.695 7.9 24.195 2.767 21.678.521m-18.573.543A1.842 1.842 0 0 0 1.27 2.9v16.608a1.84 1.84 0 0 0 1.835 1.834h9.418a22.953 22.953 0 0 1-.052-2.707c-.006-.062-.011-.141-.016-.2a27.01 27.01 0 0 0-.473-2.378c-.121-.47-.275-.898-.369-1.057-.116-.197-.098-.31-.097-.432 0-.12.015-.245.037-.386a9.98 9.98 0 0 1 .234-1.045l.217-.028c-.017-.035-.014-.065-.031-.097l-.041-.381a32.8 32.8 0 0 1 .382-1.194l.2-.019c-.008-.016-.01-.038-.018-.053l-.043-.316c.63-3.28 2.587-7.443 4.8-9.791.066-.069.133-.128.198-.194Z",
    ),
}
LOGOS = {  # box title: icon
    "Your Python code": "python",
    "AI agents": "claudecode",
    "MCP server": "modelcontextprotocol",
    "REST API + demo page": "fastapi",
    "Rules": "nvidia",
    "Classifier": "onnx",
    "OpenSearch": "opensearch",
    "SQLite": "sqlite",
    "Agents": "langgraph",
}
parts: list[str] = []


def add(svg: str) -> None:
    parts.append(svg)


def text(x, y, content, size=13, weight=400, fill=INK, anchor="middle", mono=False) -> None:
    family = "ui-monospace, Consolas, Menlo, monospace" if mono else "inherit"
    add(
        f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" fill="{fill}" '
        f'text-anchor="{anchor}" font-family="{family}">{escape(content)}</text>'
    )


def icon(name, x, y, size=20) -> None:
    color, path = ICONS[name]
    add(f'<path transform="translate({x} {y}) scale({size / 24})" fill="{color}" d="{path}"/>')


def box(x, y, w, h, title, lines=(), kind="lib", tag=None, title_size=14) -> None:
    fill, stroke, dashed = KINDS[kind]
    dash = ' stroke-dasharray="5 4"' if dashed else ""
    add(
        f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="9" fill="{fill}" '
        f'stroke="{stroke}" stroke-width="1.5"{dash}/>'
    )
    top = y + 22 if lines else y + h / 2 + 5
    text(x + w / 2, top, title, title_size, 700, stroke if kind in KINDS else INK)
    for i, line in enumerate(lines):
        text(x + w / 2, top + 19 + i * 16, line, 11.5, 400, SOFT)
    if title in LOGOS:
        icon(LOGOS[title], x + 10, y + 9)
    if tag:
        width = 7 * len(tag) + 14
        add(
            f'<rect x="{x + w - width - 8}" y="{y - 9}" width="{width}" height="18" rx="9" '
            f'fill="{stroke}"/>'
        )
        text(x + w - width / 2 - 8, y + 4, tag, 10.5, 700, "#ffffff")


def arrow(x1, y1, x2, y2, dashed=False, label=None) -> None:
    dash = ' stroke-dasharray="5 4"' if dashed else ""
    add(
        f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="#5b6772" stroke-width="1.6"'
        f'{dash} marker-end="url(#head)"/>'
    )
    if label:
        text((x1 + x2) / 2, (y1 + y2) / 2 - 6, label, 10.5, 400, SOFT)


def layer(y, h, name, sub="") -> None:
    add(f'<rect x="14" y="{y}" width="904" height="{h}" rx="12" fill="#fbfcfd" stroke="#e4e9ee"/>')
    text(28, y + 22, name.upper(), 11, 700, SOFT, "start")
    if name in LOGOS:
        icon(LOGOS[name], 28, y + 46, 16)
    if sub:
        text(
            48 if name in LOGOS else 28,
            y + 58 if name in LOGOS else y + 38,
            sub,
            10.5,
            400,
            SOFT,
            "start",
        )


add(
    f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" width="{WIDTH}" '
    "font-family=\"Inter, 'Segoe UI', Helvetica, Arial, sans-serif\">"
    '<defs><marker id="head" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" '
    'markerHeight="8" orient="auto"><path d="M0 0 L10 5 L0 10 z" fill="#5b6772"/></marker></defs>'
    f'<rect width="{WIDTH}" height="{HEIGHT}" fill="#ffffff"/>'
)

X0, X1 = 170, 900  # the main column
MID = (X0 + X1) / 2
late: list[str] = []  # arrows between layers, drawn last so that no layer covers them


def down(x, y1, y2) -> None:
    late.append(
        f'<line x1="{x}" y1="{y1}" x2="{x}" y2="{y2}" stroke="#5b6772" stroke-width="2.2" '
        'marker-end="url(#head)"/>'
    )


def elbow(points, dashed=False) -> None:
    path = " ".join(f"{x},{y}" for x, y in points)
    dash = ' stroke-dasharray="5 4"' if dashed else ""
    add(
        f'<polyline points="{path}" fill="none" stroke="#5b6772" stroke-width="1.6"{dash} '
        'marker-end="url(#head)"/>'
    )


# Callers
layer(20, 90, "Callers")
box(170, 38, 230, 56, "Your Python code", ["answer() · Answerer · Searcher"])
box(420, 38, 230, 56, "AI agents", ["Claude Code · any MCP client"])
box(670, 38, 230, 56, "Apps and browsers", ["REST clients · the demo page"])
for x in (285, 535, 785):
    down(x, 94, 148)

# Serving
layer(124, 156, "Serving", "optional extras")
box(170, 150, 240, 62, "Python library", ["same calls, in your process"], "own")
box(430, 150, 230, 62, "MCP server", ["stdio · ask, search,", "get_ayah, get_hadith"], "lib", "mcp")
box(680, 150, 220, 62, "REST API + demo page", ["JSON · server-sent events"], "lib", "FastAPI")
box(
    170,
    226,
    730,
    46,
    "Access and limits",
    ["API key · rate limit · questions at once · daily token cap · allowed hosts · CSP"],
    "own",
    "limits",
)
down(MID, 280, 318)

# Guards
layer(294, 130, "Guards", "before anything is searched")
box(
    170,
    318,
    160,
    92,
    "Rules",
    ["text posing as a", "system message;", "tool-call checks"],
    "guard",
    "NeMo",
)
box(360, 318, 160, 92, "PII mask", ["emails and phone", "numbers (demo)"], "guard", "Presidio")
box(550, 318, 160, 92, "Classifier", ["prompt injection,", "on CPU, ~675 MB"], "guard", "ONNX")
box(740, 318, 160, 92, "Router", ["search · ruling ·", "greeting · injection…"], "ext", "Jev")
for x in (330, 520, 710):
    arrow(x, 364, x + 30, 364)
text(425, 420, "optional, off by default", 10.5, 400, "#6d28d9")
text(820, 420, "always on", 10.5, 400, SOFT)
down(MID, 424, 456)

# Agents
layer(432, 196, "Agents", "LangGraph")
box(170, 458, 100, 70, "Lookup", ["2:255 or a", "quoted phrase"], "own")
box(286, 458, 100, 70, "Planner", ["search", "queries"], "own")
box(
    402,
    458,
    190,
    70,
    "Quran researcher",
    ["tools: search, phrase,", "ayah, context, quote"],
    "quran",
)
box(
    402,
    542,
    190,
    70,
    "Hadith researcher",
    ["tools: search, phrase, hadith,", "categories, quote"],
    "hadith",
)
box(
    608,
    458,
    130,
    154,
    "Reviewer",
    ["reads both picks,", "may ask for one", "more search,", "never selects"],
    "own",
)
box(754, 458, 146, 70, "Checks in code", ["labels · grade order", "· budgets"], "own")
box(754, 542, 146, 70, "Answer", ["stored text only,", "never model-written"], "own")
arrow(270, 493, 286, 493)
arrow(386, 493, 402, 493)
elbow([(386, 493), (394, 493), (394, 577), (402, 577)])
arrow(592, 493, 608, 493)
arrow(592, 577, 608, 577)
arrow(738, 493, 754, 493)
arrow(827, 528, 827, 542)
down(MID, 630, 664)

# Knowledge
layer(640, 142, "Knowledge", "your machine")
box(
    170,
    666,
    240,
    100,
    "OpenSearch",
    ["keyword + vector search", "(hybrid, kNN)", "Docker, local only"],
    "store",
)
box(
    430,
    666,
    240,
    100,
    "SQLite",
    ["source text exactly as parsed,", "attributions, grades,", "vector cache"],
    "store",
)
box(690, 666, 210, 100, "Quote detectors", ["quran-detector (optional)", "hadith-detector"], "lib")
arrow(410, 716, 430, 716)

# Providers, on the right
add('<rect x="930" y="20" width="256" height="762" rx="12" fill="#f4f6f8" stroke="#e4e9ee"/>')
text(1058, 44, "MODEL PROVIDERS", 11, 700, SOFT)
text(1058, 60, "you choose; bring your own key", 10.5, 400, SOFT)
box(950, 328, 216, 72, "Router API", ["TypeSafe System One", "Jev · jev-latest"], "ext")
box(
    950,
    466,
    216,
    100,
    "Chat API",
    ["any OpenAI-compatible", "Chat Completions with", "tool calls and JSON schema"],
    "ext",
)
text(1058, 584, "planner, researchers, reviewer", 10.5, 400, SOFT)
box(950, 680, 216, 80, "Embeddings API", ["any OpenAI-compatible", "text-embedding-3-large"], "ext")
arrow(918, 364, 950, 364, True)
arrow(918, 516, 950, 516, True)
arrow(918, 720, 950, 720, True)

# Sources
box(
    170,
    806,
    730,
    50,
    "Source data you download",
    ["QuranEnc (Uthmani text, al-Muyassar tafsir) · Tanzil (matching text) · HadeethEnc (hadith)"],
    "lib",
)
late.append(
    '<line x1="550" y1="806" x2="550" y2="772" stroke="#5b6772" stroke-width="2.2" '
    'marker-end="url(#head)"/>'
)

# Legend
legend = [
    ("own", "This project"),
    ("lib", "Open-source library"),
    ("guard", "Optional guard"),
    ("store", "Data store"),
    ("ext", "External API"),
]
x = 170
for kind, name in legend:
    fill, stroke, dashed = KINDS[kind]
    dash = ' stroke-dasharray="4 3"' if dashed else ""
    add(
        f'<rect x="{x}" y="880" width="22" height="14" rx="4" fill="{fill}" stroke="{stroke}" '
        f'stroke-width="1.5"{dash}/>'
    )
    text(x + 30, 892, name, 11.5, 400, SOFT, "start")
    x += 160
text(
    170,
    918,
    "Researchers: blue for the Quran, brown for hadith. Dashed arrows leave the machine. Logos: Simple Icons.",
    11,
    400,
    SOFT,
    "start",
)

parts.extend(late)
add("</svg>")
OUTPUT.write_text("\n".join(parts), encoding="utf-8", newline="\n")
print(f"wrote {OUTPUT}")
