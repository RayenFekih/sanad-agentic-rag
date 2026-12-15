# Long commands in one place. Install just once: winget install Casey.Just. List recipes: just
set windows-shell := ["powershell.exe", "-NoLogo", "-Command"]

# Keeps LangChain's tracing off, so no question or text goes to LangSmith.
export LANGSMITH_TRACING := "false"

cli := "uv run sanad-agentic-rag"

default:
    @just --list

# Lint, formatting and tests: the same checks as before a commit.
check:
    uv run ruff check .
    uv run ruff format --check .
    uv run pytest

fmt:
    uv run ruff check --fix .
    uv run ruff format .

test:
    uv run pytest

# Start OpenSearch and wait until it answers.
up:
    docker compose up -d --wait

down:
    docker compose down

# Load the four source files into the database (see docs/data-and-search.md for where to get them).
ingest:
    {{cli}} ingest quran-uthmani --file data/raw/quranenc/Quran_text.csv --version unknown --retrieved unknown
    {{cli}} ingest quran-simple --file data/raw/tanzil/quran-simple-min.sql --retrieved unknown
    {{cli}} ingest tafsir-muyassar --file data/raw/quranenc/arabic_moyassar.sqlite --version unknown --retrieved unknown
    {{cli}} ingest hadith --file data/raw/hadeethenc/ar.sqlite --version unknown --retrieved unknown

# Embed what is missing, then build the search index.
index:
    {{cli}} index

# Rebuild the search index from the embedding cache, with no API calls.
reindex:
    {{cli}} index --load

# Tiny calls to the chat model (JSON and tools) and the router.
probe:
    {{cli}} ask --probe

search query *flags:
    {{cli}} search "{{query}}" {{flags}}

ask question *flags:
    {{cli}} ask "{{question}}" {{flags}}

# Estimate first; add --run to send the questions.
eval-answers *flags:
    {{cli}} eval-answers {{flags}}

# LangGraph Studio: a local server, opened in your browser (needs a LangSmith key in your env file).
studio:
    uv run langgraph dev

# Redraw the README's pictures: the animated flow, the demo screenshot and the architecture.
diagram:
    uv run docs/diagram.py
    uv run docs/diagram.py --demo docs/demo.png
    python docs/architecture.py

# Check the router on labelled cases. Estimate first; add --run to send.
eval-routes *flags:
    {{cli}} eval-routes {{flags}}

# Measure injection screening. Estimate first; add --run to send.
eval-guards *flags:
    {{cli}} eval-guards {{flags}}

# The REST API, on this machine only.
serve *flags:
    {{cli}} serve {{flags}}
