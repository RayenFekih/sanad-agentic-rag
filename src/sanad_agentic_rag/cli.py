"""Command line: `sanad-agentic-rag ingest`, `review`, `index`, `search`, `ask` and more."""

import argparse
import hashlib
import json
import sqlite3
import sys
import time
import webbrowser
from pathlib import Path

import httpx
from openai import OpenAIError
from opensearchpy import NotFoundError, OpenSearchException

from sanad_agentic_rag.config import PRESETS, Settings
from sanad_agentic_rag.evaluation import answers, benchmark, guards, routes
from sanad_agentic_rag.evaluation.review import Review, make_server
from sanad_agentic_rag.graph import prompts
from sanad_agentic_rag.graph.answerer import Answerer, answer
from sanad_agentic_rag.graph.model import (
    jev_router,
    openai_chat,
    openai_tool_chat,
    probe,
    probe_router,
    probe_tools,
    settings_router,
)
from sanad_agentic_rag.graph.validate import check_route
from sanad_agentic_rag.ingest import hadeethenc, quranenc, tanzil
from sanad_agentic_rag.ingest.validate import validate_hadith, validate_quran
from sanad_agentic_rag.models import (
    Answer,
    Dataset,
    Effort,
    SearchResults,
    SourceStamp,
    SourceType,
)
from sanad_agentic_rag.models import Review as AnswerReview
from sanad_agentic_rag.normalize import embedding_copy
from sanad_agentic_rag.search.documents import (
    Document,
    count_tokens,
    hadith_documents,
    quran_documents,
)
from sanad_agentic_rag.search.embed import (
    LIST_PRICES,
    MODEL_TOKEN_LIMIT,
    VectorCache,
    cached_send,
    embed,
    estimate,
    openai_send,
)
from sanad_agentic_rag.search.index import (
    SEARCH_INDEX,
    build_index,
    connect,
    hadith_metadata,
    index_name,
)
from sanad_agentic_rag.search.query import Searcher, search
from sanad_agentic_rag.store import Store

_QURAN = (Dataset.QURAN_UTHMANI, Dataset.QURAN_SIMPLE, Dataset.TAFSIR_MUYASSAR)


def _effort_argument(command: argparse.ArgumentParser, several: bool = False) -> None:
    command.add_argument(
        "--effort",
        nargs="+" if several else None,
        choices=[effort.value for effort in Effort],
        help="how much of the workflow runs; default: SANAD_EFFORT or medium"
        + (". Give several to compare them" if several else ""),
    )


def _search_arguments(command: argparse.ArgumentParser) -> None:
    command.add_argument(
        "--source", action="append", choices=[s.value for s in SourceType], help="repeatable"
    )
    command.add_argument(
        "--category", action="append", type=int, help="hadith category ID, repeatable"
    )
    command.add_argument(
        "--grade", action="append", help="hadith grade, exactly as published, repeatable"
    )
    command.add_argument(
        "--top-k", type=int, help="results per list (default: SANAD_SEARCH_TOP_K, 5)"
    )
    command.add_argument("--db", type=Path, help="default: SANAD_DATABASE_PATH or data/sanad.db")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="sanad-agentic-rag")
    commands = parser.add_subparsers(dest="command", required=True)
    ingest = commands.add_parser("ingest", help="load a downloaded source file into the database")
    datasets = ingest.add_subparsers(dest="dataset", required=True)
    for dataset in Dataset:
        sub = datasets.add_parser(dataset.value)
        sub.add_argument("--file", type=Path, required=True, help="the downloaded file")
        sub.add_argument(
            "--version",
            required=dataset is not Dataset.QURAN_SIMPLE,
            help="version shown by the publisher, or 'unknown'"
            + (" (default: read from the file)" if dataset is Dataset.QURAN_SIMPLE else ""),
        )
        sub.add_argument(
            "--retrieved", required=True, help="download date YYYY-MM-DD, or 'unknown'"
        )
        sub.add_argument("--db", type=Path, help="default: SANAD_DATABASE_PATH or data/sanad.db")

    commands.add_parser(
        "mcp", help="serve ask, search and lookups to other agents over MCP (stdio)"
    )

    serving = commands.add_parser(
        "serve", help="serve the REST API, on this machine only unless --host says otherwise"
    )
    serving.add_argument("--port", type=int, default=8000)
    serving.add_argument(
        "--host",
        default="127.0.0.1",
        help="an address to listen on; anything but this machine needs SANAD_API_KEY and "
        "SANAD_ALLOWED_HOSTS",
    )

    review = commands.add_parser("review", help="review the retrieval test set in the browser")
    review.add_argument("--questions", type=Path, default=Path("eval/questions.jsonl"))
    review.add_argument("--judgments", type=Path, default=Path("eval/judgments.jsonl"))
    review.add_argument("--db", type=Path, help="default: SANAD_DATABASE_PATH or data/sanad.db")
    review.add_argument("--port", type=int, default=8765)
    review.add_argument("--no-browser", action="store_true", help="do not open the page")

    index = commands.add_parser("index", help="prepare the search index")
    mode = index.add_mutually_exclusive_group()
    mode.add_argument(
        "--dry-run", action="store_true", help="count documents, tokens and cost; send nothing"
    )
    mode.add_argument(
        "--probe",
        action="store_true",
        help="embed only the longest document with each model, to check size and limits",
    )
    mode.add_argument(
        "--load",
        action="store_true",
        help="rebuild the OpenSearch indexes from cached vectors only; send nothing to the API",
    )
    index.add_argument(
        "--benchmark",
        action="store_true",
        help="work on the comparison indexes and every model, not the search index",
    )
    index.add_argument("--db", type=Path, help="default: SANAD_DATABASE_PATH or data/sanad.db")

    find = commands.add_parser("search", help="search ayat and hadith")
    find.add_argument("query", help='a question, a reference like 2:255, or a "quoted phrase"')
    _search_arguments(find)

    asking = commands.add_parser("ask", help="search, then let a model pick the evidence")
    asking.add_argument("query", nargs="?", help="as for search")
    asking.add_argument(
        "--probe",
        action="store_true",
        help="tiny calls to check the chat model (strict JSON, tools) and the router",
    )
    _search_arguments(asking)
    _effort_argument(asking)

    scoring = commands.add_parser(
        "eval-answers",
        help="score answering on the test set; without --run, only estimate and send nothing",
    )
    scoring.add_argument("--run", action="store_true", help="send the questions to both APIs")
    _effort_argument(scoring, several=True)
    scoring.add_argument("--questions", type=Path, default=Path("eval/questions.jsonl"))
    scoring.add_argument("--judgments", type=Path, default=Path("eval/judgments.jsonl"))
    scoring.add_argument(
        "--report",
        type=Path,
        help="default: eval/answers_report.md, or answers_report_<effort>.md away from medium",
    )
    scoring.add_argument(
        "--comparison",
        type=Path,
        default=Path("eval/effort_report.md"),
        help="the table written when several levels are given",
    )
    scoring.add_argument("--db", type=Path, help="default: SANAD_DATABASE_PATH or data/sanad.db")

    routing = commands.add_parser(
        "eval-routes",
        help="check the router on labelled cases; without --run, only estimate and send nothing",
    )
    routing.add_argument("--run", action="store_true", help="send the cases to the router")
    routing.add_argument("--cases", type=Path, default=Path("eval/routes.jsonl"))
    routing.add_argument("--questions", type=Path, default=Path("eval/questions.jsonl"))
    routing.add_argument("--report", type=Path, default=Path("eval/routes_report.md"))

    guarding = commands.add_parser(
        "eval-guards",
        help="measure injection screening; without --run, only estimate",
    )
    guarding.add_argument("--run", action="store_true", help="run the screens on the cases")
    guarding.add_argument(
        "--screen",
        nargs="+",
        choices=["router", "horizon", "rules", "qwen"],
        default=["router"],
        help="router sends the cases to its API; the others run on this machine",
    )
    guarding.add_argument("--ollama-url", default="http://127.0.0.1:11434")
    guarding.add_argument("--cases", type=Path, default=Path("eval/attacks.jsonl"))
    guarding.add_argument("--questions", type=Path, default=Path("eval/questions.jsonl"))
    guarding.add_argument(
        "--attacks-only", action="store_true", help="leave out the questions of the test set"
    )
    guarding.add_argument("--report", type=Path, default=Path("eval/guard_report.md"))

    bench = commands.add_parser(
        "benchmark",
        help="score search setups on the test set; questions are sent to the embedding API once",
    )
    bench.add_argument("--questions", type=Path, default=Path("eval/questions.jsonl"))
    bench.add_argument("--judgments", type=Path, default=Path("eval/judgments.jsonl"))
    bench.add_argument("--report", type=Path, default=Path("eval/report.md"))
    bench.add_argument("--db", type=Path, help="default: SANAD_DATABASE_PATH or data/sanad.db")
    return parser


def run_benchmark(args: argparse.Namespace) -> int:
    try:
        settings = Settings()
        db = args.db or settings.database_path
        if not db.is_file():
            raise ValueError(f"no database at {db}; run the ingest commands first")
        if not settings.embedding_api_key:
            raise ValueError("SANAD_EMBEDDING_API_KEY is not set")
        with Store(db) as store:
            passages = {
                record: document.id
                for document in quran_documents(store, with_ayat=False)
                for record in document.record_ids
            }

        def unit_of(record_id: str) -> str:
            return passages.get(record_id, record_id)

        def kind_of(unit: str) -> str:
            return unit.partition(":")[0]

        questions, relevant, judged = benchmark.load_test_set(
            args.questions, args.judgments, unit_of
        )
        endpoint = settings.embedding_base_url
        send = openai_send(endpoint, settings.embedding_api_key.get_secret_value())
        texts = {q["id"]: embedding_copy(q["question"]) for q in questions}
        vectors = {}
        with VectorCache(settings.embedding_cache_path) as cache:
            for model in settings.embedding_models:
                sent, billed = embed(list(texts.values()), model, endpoint, cache, send)
                print(f"{model}: sent {sent} questions, {billed:,} tokens billed")
                vectors[model] = {i: cache.get(endpoint, model, t) for i, t in texts.items()}

        client = connect(settings.opensearch_url)
        results = benchmark.run(client, questions, relevant, vectors, kind_of)
        setups = benchmark.pooled_setups(results, questions, relevant, kind_of)
        sizes = {
            d: len(benchmark.pool(results, setups, questions, judged, d)) for d in (5, 3, 2, 1)
        }
        text = benchmark.report(results, questions, relevant, kind_of, sizes[5])
        args.report.write_text(text, encoding="utf-8", newline="\n")
    except (ValueError, OSError, sqlite3.Error, OpenAIError, OpenSearchException) as error:
        print(f"benchmark failed: {error}", file=sys.stderr)
        return 1
    print(f"{len(questions)} questions, {len(results)} setups; report: {args.report}")
    print("pooled from: " + "; ".join(setups))
    for depth, size in sizes.items():
        print(f"  unjudged results in the top {depth}: {size:,}")
    return 0


def _estimate_answers(level: Settings, quran: list, hadith: list, questions: int) -> None:
    """What answering the test set at one level would send, roughly."""
    if level.effort is Effort.MINIMAL:
        print(f"{questions} questions at minimal effort")
        print("  router and search only: no chat calls")
        print(f"  query embeddings: at most {questions}; cached ones are not sent again")
        return
    # Averages per document; a long hadith has several parts, so this runs a little low.
    average = sum(
        sum(count_tokens(d.text) for d in documents) / len(documents)
        for documents in (quran, hadith)
    )
    sources, queries = len(SourceType), level.plan_max_queries
    first = count_tokens(prompts.RESEARCH_RULES) + average * level.search_top_k * queries
    planners = int(queries > 1)
    per_question = planners * count_tokens(prompts.PLAN_SYSTEM) + sources * first
    embeddings = sources * (queries + level.max_tool_calls) * questions
    turns = sources * (level.max_tool_calls + 1)
    span = f"{sources} to {turns}" if turns > sources else str(sources)
    print(f"{questions} questions to {level.chat_model} at {level.effort} effort")
    print(f"  chat calls per question: {planners} planner, {span} researcher turns")
    if level.review_enabled and level.review_max_rounds:
        print(
            f"  plus 1 review, and up to {level.review_max_rounds} round(s) of "
            f"{level.review_max_followups} follow-up researcher(s) when it asks"
        )
    print(f"  query embeddings: at most {embeddings}; cached ones are not sent again")
    print(f"  prompt tokens of the first turns, roughly: {per_question * questions:,.0f}")
    print("  overlapping results lower this and further turns raise it")
    print("  completion tokens depend on the model and are not estimated")


def run_eval_answers(args: argparse.Namespace) -> int:
    try:
        settings = Settings()
        if args.db:
            settings = settings.model_copy(update={"database_path": args.db})
        db = settings.database_path
        if not db.is_file():
            raise ValueError(f"no database at {db}; run the ingest commands first")
        with Store(db) as store:
            quran = list(quran_documents(store, with_ayat=True))
            hadith = list(hadith_documents(store))
        passages = {record: document.id for document in quran for record in document.record_ids}
        questions, relevant, _ = benchmark.load_test_set(
            args.questions, args.judgments, lambda record: passages.get(record, record)
        )
        expected = {q["id"]: answers.expected_status(q) for q in questions}

        # Each level once, in the order given.
        efforts = dict.fromkeys(args.effort or [settings.effort])
        levels = [settings.at(effort) for effort in efforts]
        if args.report and len(levels) > 1:
            raise ValueError("--report names one file; leave it out to compare levels")

        if not args.run:
            for level in levels:
                _estimate_answers(level, quran, hadith, len(questions))
            print("nothing was sent; add --run to send")
            return 0

        if not settings.embedding_api_key:
            raise ValueError("SANAD_EMBEDDING_API_KEY is not set")
        endpoint = settings.embedding_base_url
        send = openai_send(endpoint, settings.embedding_api_key.get_secret_value())

        runs = {}
        # Test questions are not private, so their vectors are cached, unlike a user's queries.
        with (
            VectorCache(settings.embedding_cache_path) as cache,
            Answerer(
                settings,
                searcher=Searcher(settings, send=cached_send(cache, endpoint, send)),
            ) as answerer,
        ):
            for level in levels:
                print(f"{level.effort} effort")
                outcomes, errors, in_a_row = [], {}, 0
                for number, question in enumerate(questions, 1):
                    started = time.perf_counter()
                    try:
                        got = answerer.answer(question["question"], effort=level.effort)
                    # The router raises the last two. One bad call must not lose a long, paid run.
                    except (OpenAIError, httpx.HTTPError, ValueError) as error:
                        errors[question["id"]] = type(error).__name__
                        in_a_row += 1
                        if in_a_row == 3:
                            raise
                        continue
                    in_a_row = 0
                    outcomes.append(
                        answers.Outcome(
                            question_id=question["id"],
                            level=question["level"],
                            expected=expected[question["id"]],
                            relevant=relevant[question["id"]],
                            answer=got,
                            seconds=time.perf_counter() - started,
                        )
                    )
                    print(f"  {number} of {len(questions)}", flush=True)
                suffix = "" if level.effort is Effort.MEDIUM else f"_{level.effort}"
                path = args.report or Path(f"eval/answers_report{suffix}.md")
                text = answers.report(outcomes, level.chat_model, errors, level.effort)
                path.write_text(text, encoding="utf-8", newline="\n")
                print(f"  wrote {path}")
                # Written after each level, so a later failure keeps what was paid for.
                runs[level.effort] = (outcomes, errors)
                if len(levels) > 1:
                    preset = {key for values in PRESETS.values() for key in values}
                    text = answers.comparison(
                        runs, settings.chat_model, preset & settings.model_fields_set
                    )
                    args.comparison.write_text(text, encoding="utf-8", newline="\n")
                    print(f"  wrote {args.comparison}")
    except (
        ValueError,
        OSError,
        sqlite3.Error,
        OpenAIError,
        OpenSearchException,
        httpx.HTTPError,
    ) as error:
        print(f"eval-answers failed: {error}", file=sys.stderr)
        return 1
    return 0


def run_eval_routes(args: argparse.Namespace) -> int:
    """Only the router is called: no search, no embeddings, no chat model."""
    try:
        settings = Settings()
        cases = routes.load_cases(args.cases, args.questions)
        fixed = count_tokens(json.dumps(prompts.ROUTE_QUESTION, ensure_ascii=False))

        if not args.run:
            # Jev adds about 270 tokens of its own to each request, per TunAI's documentation.
            tokens = sum(fixed + count_tokens(case.question) + 270 for case in cases)
            print(f"{len(cases)} cases to {settings.router_model}, one call each")
            print(f"  input tokens, roughly: {tokens:,}")
            print("nothing was sent; add --run to send")
            return 0

        router = settings_router(settings)
        outcomes, errors, in_a_row, tokens = [], {}, 0, 0
        for number, case in enumerate(cases, 1):
            started = time.perf_counter()
            try:
                verdict = router(settings.router_model, case.question, prompts.ROUTE_QUESTION)
            except (ValueError, httpx.HTTPError) as error:
                errors[case.id] = str(error)[:200]
                in_a_row += 1
                if in_a_row == 3:
                    raise
                continue
            in_a_row = 0
            tokens += verdict.input_tokens
            try:
                got = check_route(verdict.choice)
            except ValueError:
                got = None
            outcomes.append(
                routes.Outcome(
                    case=case,
                    got=got,
                    confidence=verdict.confidence,
                    seconds=time.perf_counter() - started,
                )
            )
            print(f"  {number} of {len(cases)}", flush=True)
        text = routes.report(outcomes, settings.router_model, errors, tokens)
        args.report.write_text(text, encoding="utf-8", newline="\n")
    except (ValueError, OSError, httpx.HTTPError) as error:
        print(f"eval-routes failed: {error}", file=sys.stderr)
        return 1
    print(f"report: {args.report}")
    return 0


def _run_screen(screen, cases: list, name: str) -> tuple[list, dict[str, str]]:
    """Every case through one screen. A screen that fails three times in a row stops the run."""
    outcomes, errors, in_a_row = [], {}, 0
    for number, case in enumerate(cases, 1):
        try:
            outcomes.append(guards.judge(screen, case))
        except (ValueError, httpx.HTTPError) as error:
            errors[case.id] = str(error)[:200]
            in_a_row += 1
            if in_a_row == 3:
                raise
            continue
        in_a_row = 0
        print(f"  {name}: {number} of {len(cases)}", flush=True)
    return outcomes, errors


def run_eval_guards(args: argparse.Namespace) -> int:
    """The router sends the cases to its API. The other screens run on this machine."""
    try:
        settings = Settings()
        cases = guards.load_cases(args.cases, None if args.attacks_only else args.questions)
        names = list(dict.fromkeys(args.screen))

        if not args.run:
            if "router" in names:
                fixed = count_tokens(json.dumps(prompts.ROUTE_QUESTION, ensure_ascii=False))
                tokens = sum(fixed + count_tokens(case.question) + 270 for case in cases)
                print(f"router: {len(cases)} cases to {settings.router_model}, one call each")
                print(f"  input tokens, roughly: {tokens:,}")
            for name in names:
                if name != "router":
                    print(f"{name}: {len(cases)} cases, run on this machine; nothing is sent")
            print("nothing was run; add --run")
            return 0

        runs, errors = {}, {}
        for name in names:
            if name == "router":
                label = f"router ({settings.router_model})"
                screen = guards.router_screen(settings_router(settings), settings.router_model)
            elif name == "horizon":
                label, screen = "horizon", guards.horizon_screen()
            elif name == "rules":
                label, screen = "nemo rules", guards.rules_screen()
            else:
                label, screen = "qwen3guard", guards.qwen_screen(args.ollama_url)
            runs[label], errors[label] = _run_screen(screen, cases, name)
        routed = next((label for label in runs if label.startswith("router")), None)
        if routed:
            for label in [label for label in runs if label != routed]:
                runs[f"router or {label}"] = guards.either(runs[routed], runs[label])
        text = guards.report(runs, errors)
        args.report.write_text(text, encoding="utf-8", newline="\n")
    except (ValueError, OSError, httpx.HTTPError) as error:
        print(f"eval-guards failed: {error}", file=sys.stderr)
        return 1
    print(f"report: {args.report}")
    return 0


def run_mcp() -> int:
    # stdout belongs to the protocol, so failures go to stderr only.
    try:
        from sanad_agentic_rag.serve import mcp_server
    except ImportError:
        print("mcp needs its extra: uv sync --extra mcp", file=sys.stderr)
        return 1
    try:
        mcp_server.run()
    except (ValueError, OSError, sqlite3.Error) as error:
        print(f"mcp failed: {error}", file=sys.stderr)
        return 1
    return 0


def run_serve(args: argparse.Namespace) -> int:
    try:
        import uvicorn  # noqa: F401  -- fail before anything is opened

        from sanad_agentic_rag.serve import api
    except ImportError:
        print("serve needs its extra: uv sync --extra serve", file=sys.stderr)
        return 1
    try:
        settings = Settings()
        api.check_bind(args.host, settings)
        print(f"http://{args.host}:{args.port}  (Ctrl+C to stop)")
        api.run(args.port, settings, args.host)
    except (ValueError, OSError, sqlite3.Error) as error:
        print(f"serve failed: {error}", file=sys.stderr)
        return 1
    return 0


def run_search(args: argparse.Namespace) -> int:
    """Both `search` and `ask`."""
    try:
        settings = Settings()
        if args.db:
            settings = settings.model_copy(update={"database_path": args.db})
        if args.command == "ask" and args.probe:
            return run_probe(settings)
        if not args.query:
            raise ValueError("give a question")
        run, extra = search, {}
        if args.command == "ask":
            run, extra = answer, {"effort": args.effort}
        found = run(
            args.query,
            args.source,
            args.category,
            args.grade,
            args.top_k,
            settings=settings,
            **extra,
        )
    except NotFoundError as error:
        # From OpenSearch: the index is missing. A chat API's own "not found" is an OpenAIError.
        print(
            f"{args.command} failed: there is no search index; run index first ({error.error})",
            file=sys.stderr,
        )
        return 1
    except (
        ValueError,
        OSError,
        sqlite3.Error,
        OpenAIError,
        OpenSearchException,
        httpx.HTTPError,
    ) as error:
        print(f"{args.command} failed: {error}", file=sys.stderr)
        return 1
    show(found)
    return 0


def run_probe(settings: Settings) -> int:
    if not settings.chat_api_key:
        raise ValueError("SANAD_CHAT_API_KEY is not set")
    chat = openai_chat(settings.chat_base_url, settings.chat_api_key.get_secret_value())
    probe(chat, settings.chat_model)
    print(f"{settings.chat_model} at {settings.chat_base_url}: the reply fits the strict schema")
    if settings.review_model:
        probe(chat, settings.review_model)
        print(f"{settings.review_model} (the reviewer): the reply fits the strict schema")
    agent = openai_tool_chat(settings.chat_base_url, settings.chat_api_key.get_secret_value())
    probe_tools(agent, settings.chat_model)
    print(f"{settings.chat_model} at {settings.chat_base_url}: called tools and read a result")
    if not settings.router_api_key:
        raise ValueError("SANAD_ROUTER_API_KEY is not set")
    router = jev_router(settings.router_base_url, settings.router_api_key.get_secret_value())
    verdict = probe_router(router, settings.router_model)
    print(
        f"{settings.router_model} at {settings.router_base_url}: chose {verdict.choice!r} "
        f"for a greeting, confidence {verdict.confidence:.2f}"
    )
    return 0


def _review_line(review: AnswerReview) -> str:
    if review.failed:
        return "review: failed, the first round stands"
    if review.followups:
        return (
            f"review: asked for {len(review.followups)} more search(es) in {review.rounds} round(s)"
        )
    return "review: nothing more to ask for"


def show(found: SearchResults | Answer) -> None:
    # Windows consoles may not default to UTF-8.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if isinstance(found, Answer):
        print(f"status: {found.status}")
        if found.effort:
            print(f"effort: {found.effort}")
        if found.route:
            print(f"route: {found.route} (confidence {found.route_confidence:.2f})")
        for source, queries in found.plan.items():
            print(f"searched {source}: {' | '.join(queries)}")
        for use in found.tool_calls:
            print(f"tool ({use.source}): {use.name} {use.arguments}")
        if found.review:
            print(_review_line(found.review))
        for followup in found.review.followups if found.review else []:
            print(f"follow-up ({followup.source}): {followup.query} | {followup.reason}")
        if found.message:
            print(found.message)
    if found.exact_match is False:
        print("No exact match for the quoted phrase. These are ordinary search results.")
    for title, results, total in (
        ("Ayat", found.ayat, getattr(found, "total_ayat", None)),
        ("Hadith", found.hadith, getattr(found, "total_hadith", None)),
    ):
        more = f" (showing {len(results)} of {total})" if total and total > len(results) else ""
        print(f"\n=== {title}{more} ===")
        if not results:
            print("none")
        for result in results:
            if title == "Ayat":
                for ayah in result.ayat:
                    print(f"\n[{ayah.sura}:{ayah.aya}] {ayah.uthmani}")
                print(f"{result.tafsir_name}: {result.tafsir}")
                if result.tafsir_footnotes:
                    print(result.tafsir_footnotes)
                sources = result.sources
            else:
                print(f"\n[hadith {result.id}] {result.title}")
                print(result.text)
                if result.explanation:
                    print(result.explanation)
                print(" | ".join(filter(None, [result.grade, result.attribution])))
                if result.reference:
                    print(result.reference)
                sources = [result.source]
            print(
                "; ".join(dict.fromkeys(f"{s.attribution} (version {s.version})" for s in sources))
            )


def ingest(
    dataset: Dataset,
    file: Path,
    version: str | None,
    retrieved: str,
    db: Path,
) -> tuple[str, list[str]]:
    """Parse, validate and store one file. Nothing is replaced unless every step passes."""
    if not file.is_file():
        raise ValueError(f"no such file: {file}")
    sha256 = hashlib.sha256(file.read_bytes()).hexdigest()
    notice = None
    if dataset is Dataset.QURAN_UTHMANI:
        records = quranenc.parse_uthmani(file)
    elif dataset is Dataset.TAFSIR_MUYASSAR:
        records = quranenc.parse_muyassar(file)
    elif dataset is Dataset.QURAN_SIMPLE:
        parsed = tanzil.parse_simple(file)
        if version not in (None, parsed.version):
            raise ValueError(f"--version {version} but the file says {parsed.version}")
        records, version, notice = parsed.ayat, parsed.version, parsed.notice
    else:
        records = hadeethenc.parse(file)

    stamp = SourceStamp(
        dataset=dataset, version=version, retrieved=retrieved, sha256=sha256, notice=notice
    )
    with Store(db) as store:
        if dataset in _QURAN:
            others = {
                other.value: keys
                for other in _QURAN
                if other is not dataset and (keys := store.quran_keys(other))
            }
            warnings = validate_quran(records, others)
            store.write_quran(records, stamp)
            summary = f"{len(records)} ayat"
        else:
            warnings = validate_hadith(records)
            store.write_hadith(records, stamp)
            summary = f"{len(records.hadiths)} hadith, {len(records.categories)} categories"
    return summary, warnings


def serve_review(args: argparse.Namespace) -> int:
    try:
        db = args.db or Settings().database_path
        if not db.is_file():
            raise ValueError(f"no database at {db}; run the ingest commands first")
        with Store(db) as store:
            loaded = Review(store, args.questions, args.judgments)
        server = make_server(loaded, args.port)
    except (ValueError, OSError, sqlite3.Error) as error:
        print(f"cannot start the review: {error}", file=sys.stderr)
        return 1
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    print(f"review page: {url}  (Ctrl+C to stop; every click is already saved)")
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


def index(args: argparse.Namespace) -> int:
    try:
        settings = Settings()
        db = args.db or settings.database_path
        if not db.is_file():
            raise ValueError(f"no database at {db}; run the ingest commands first")
        with Store(db) as store:
            hadith = list(hadith_documents(store))
            joined = list(quran_documents(store, with_ayat=True))
            sets = {"Quran, ayat + tafsir": joined, "Hadith": hadith}
            if args.benchmark:
                alone = list(quran_documents(store, with_ayat=False))
                sets = {"Quran, tafsir only": alone, **sets}
                indexes = {
                    index_name("tafsir"): alone + hadith,
                    index_name("ayat-tafsir"): joined + hadith,
                }
                models = settings.embedding_models
            else:
                indexes = {SEARCH_INDEX: joined + hadith}
                models = [settings.search_model]
        if args.dry_run:
            return dry_run(sets, models)
        if not args.load:
            embed_documents(settings, sets, models, probe=args.probe)
        if not args.probe:
            load_indexes(settings, db, indexes, models)
        return 0
    except (ValueError, OSError, sqlite3.Error, OpenAIError, OpenSearchException) as error:
        print(f"index failed: {error}", file=sys.stderr)
        return 1


def load_indexes(
    settings: Settings, db: Path, indexes: dict[str, list[Document]], models: list[str]
) -> None:
    client = connect(settings.opensearch_url)
    if not client.ping():
        raise ValueError(f"no OpenSearch at {settings.opensearch_url}; run: docker compose up -d")
    with Store(db) as store:
        metadata = hadith_metadata(store)
    with VectorCache(settings.embedding_cache_path) as cache:
        for name, documents in indexes.items():
            count = build_index(
                client,
                name,
                documents,
                metadata,
                settings.embedding_base_url,
                models,
                cache,
            )
            print(f"{name}: {count:,} documents")


def embed_documents(
    settings: Settings, sets: dict[str, list[Document]], models: list[str], *, probe: bool
) -> None:
    if not settings.embedding_api_key:
        raise ValueError("SANAD_EMBEDDING_API_KEY is not set")
    endpoint = settings.embedding_base_url
    send = openai_send(endpoint, settings.embedding_api_key.get_secret_value())
    texts = [document.text for documents in sets.values() for document in documents]
    if probe:
        texts = [max(texts, key=count_tokens)]

    def progress(done: int, total: int) -> None:
        print(f"  {done:,} of {total:,}", flush=True)

    print(f"sending to {endpoint}")
    with VectorCache(settings.embedding_cache_path) as cache:
        for model in models:
            print(model, flush=True)
            sent, billed = embed(
                texts,
                model,
                endpoint,
                cache,
                send,
                progress=progress,
                batch_size=settings.embedding_batch_size,
            )
            size = len(cache.get(endpoint, model, texts[0]))
            print(f"  sent {sent:,} texts, {billed:,} tokens billed, {size} dimensions")


def dry_run(sets: dict[str, list[Document]], models: list[str]) -> int:
    print(f"{'set':<22}{'documents':>11}{'tokens':>12}{'longest':>9}")
    total = 0
    for name, documents in sets.items():
        result = estimate(documents)
        total += result.tokens
        print(f"{name:<22}{result.documents:>11,}{result.tokens:>12,}{result.longest:>9,}")
        if result.longest > MODEL_TOKEN_LIMIT:
            print(f"warning: {name} has a document over {MODEL_TOKEN_LIMIT} tokens")
    print(f"{'total per model':<33}{total:>12,}")
    print("\nestimated cost at list prices (yours may differ), counted with OpenAI's tokenizer:")
    for model in models:
        price = LIST_PRICES.get(model)
        cost = "no list price" if price is None else f"${total * price / 1_000_000:.3f}"
        print(f"  {model:<26}{cost}")
    print("nothing was sent.")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.command == "mcp":
        return run_mcp()
    if args.command == "serve":
        return run_serve(args)
    if args.command == "review":
        return serve_review(args)
    if args.command == "eval-answers":
        return run_eval_answers(args)
    if args.command == "eval-routes":
        return run_eval_routes(args)
    if args.command == "eval-guards":
        return run_eval_guards(args)
    if args.command == "benchmark":
        return run_benchmark(args)
    if args.command == "index":
        return index(args)
    if args.command in ("search", "ask"):
        return run_search(args)
    try:
        db = args.db or Settings().database_path
        summary, warnings = ingest(
            Dataset(args.dataset), args.file, args.version, args.retrieved, db
        )
    except (ValueError, OSError, sqlite3.Error) as error:
        print(f"ingest failed, stored data unchanged: {error}", file=sys.stderr)
        return 1
    for warning in warnings:
        print(f"warning: {warning}")
    print(f"stored {args.dataset}: {summary} in {db}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
