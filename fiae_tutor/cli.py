"""Kommandozeile: fiae ingest | ask | quiz | chunks | eval | scores | status | openapi | serve"""

import argparse
import sys
from collections.abc import Iterator
from pathlib import Path

from .app import Tutor, build_tutor
from .bm25 import is_term_question
from .config import BERUFE, Settings
from .errors import TutorError
from .evaluation import evaluate, hit_rate, load_questions, mean_reciprocal_rank
from .ingest import ingest, prepare_file
from .models import Filters
from .state import IndexState, hash_file
from .topics import TOPICS


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    args = build_parser().parse_args()
    try:
        sys.exit(args.run(args, Settings()))
    except TutorError as error:
        sys.exit(f"Fehler: {error}" + (f"\n{error.detail}" if error.detail else ""))
    except ValueError as error:
        sys.exit(f"Fehler: {error}")
    except (KeyboardInterrupt, EOFError):
        sys.exit("\nAbgebrochen.")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="fiae", description="Fragen an die Unterlagen stellen")
    commands = parser.add_subparsers(required=True, metavar="BEFEHL")

    filters = argparse.ArgumentParser(add_help=False)
    filters.add_argument(
        "--teil", help="nur dieser Prüfungsteil, z. B. AP1, AP2, WiSo oder ZP (Zwischenprüfung)"
    )
    filters.add_argument("--jahr", type=int, help="nur dieses Jahr, z. B. 2023")
    filters.add_argument("--beruf", choices=BERUFE, help="nur dieser Beruf (Standard: alle)")
    filters.add_argument("--thema", choices=TOPICS, help="nur Aufgaben mit diesem Themen-Tag")

    command = commands.add_parser("ingest", help="neue und geänderte Dateien aus data/ einlesen")
    command.add_argument("--force", action="store_true", help="alles neu einlesen")
    command.set_defaults(run=run_ingest)

    command = commands.add_parser("ask", parents=[filters], help="Frage stellen (ohne Frage: Dialog)")
    command.add_argument("question", nargs="?")
    command.add_argument("--context", action="store_true", help="gefundene Textstellen mit anzeigen")
    command.set_defaults(run=run_ask)

    command = commands.add_parser(
        "quiz", parents=[filters], help="Prüfungsaufgabe üben (ohne Stichwort: zufällig)"
    )
    command.add_argument("topic", nargs="?")
    command.set_defaults(run=run_quiz)

    command = commands.add_parser(
        "chunks", help="zeigen, wie eine Datei zerlegt wird (ohne Ollama und Qdrant)"
    )
    command.add_argument("file", type=Path)
    command.set_defaults(run=run_chunks)

    command = commands.add_parser("eval", help="Trefferquote des Retrievals messen")
    command.add_argument("--file", type=Path, help="Fragendatei (Standard: data/eval.yaml)")
    command.add_argument(
        "--mode", choices=["dense", "bm25", "hybrid"], action="append", help="mehrfach möglich"
    )
    command.add_argument("--k", type=int, help="Anzahl Treffer (Standard: TOP_K)")
    command.add_argument("--rerank", action="store_true", help="mit Reranking durch das Sprachmodell")
    command.set_defaults(run=run_eval)

    command = commands.add_parser(
        "scores", parents=[filters], help="Ähnlichkeit der besten Treffer zeigen, um MIN_SCORE zu wählen"
    )
    command.add_argument("questions", nargs="+")
    command.set_defaults(run=run_scores)

    command = commands.add_parser("status", help="Index und Verbindungen anzeigen")
    command.set_defaults(run=run_status)

    command = commands.add_parser("openapi", help="OpenAPI-Schema für die TypeScript-Typen schreiben")
    command.add_argument("file", type=Path)
    command.set_defaults(run=run_openapi)

    command = commands.add_parser("serve", help="REST-API starten")
    command.add_argument("--host", default="127.0.0.1")
    command.add_argument("--port", type=int, default=8000)
    command.set_defaults(run=run_serve)
    return parser


def run_ingest(args: argparse.Namespace, settings: Settings) -> int:
    tutor = build_tutor(settings)
    report = ingest(settings, tutor.store, tutor.ollama, args.force)
    print(
        f"\n{len(report.processed)} verarbeitet, {len(report.unchanged)} unverändert, "
        f"{len(report.removed)} entfernt, {len(report.failed)} fehlgeschlagen"
    )
    if report.untagged:
        print(f"{len(report.untagged)} ohne Themen-Tags, nachholen mit: fiae ingest --force")
    return 1 if report.failed else 0


def filters_from(args: argparse.Namespace) -> Filters:
    return Filters(part=args.teil, year=args.jahr, beruf=args.beruf, topic=args.thema)


def run_ask(args: argparse.Namespace, settings: Settings) -> None:
    tutor = build_tutor(settings)
    filters = filters_from(args)
    if args.question:
        print_answer(tutor, args.question, [], filters, args.context)
        return
    print("Stelle deine Fragen. Beenden mit Strg+C.")
    history = []
    while True:
        question = input("\n> ").strip()
        if question:
            try:
                answer = print_answer(tutor, question, history, filters, args.context)
            except TutorError as error:
                print(error)
                continue
            history += [{"role": "user", "content": question}, {"role": "assistant", "content": answer}]


def print_answer(tutor: Tutor, question: str, history: list, filters: Filters, show_context: bool) -> str:
    answer = tutor.rag.ask(question, history, filters)
    if show_context:
        for number, chunk in enumerate(answer.sources, start=1):
            print(f"--- [{number}] {chunk.source_label()} ---\n{chunk.text}\n")
    text = print_stream(answer.tokens)
    if answer.sources:
        print("\nQuellen:")
        for number, chunk in enumerate(answer.sources, start=1):
            print(f"  [{number}] {chunk.source_label()}")
    return text


def print_stream(tokens: Iterator[str]) -> str:
    parts = []
    for token in tokens:
        print(token, end="", flush=True)
        parts.append(token)
    print()
    return "".join(parts)


def run_quiz(args: argparse.Namespace, settings: Settings) -> None:
    tutor = build_tutor(settings)
    task = tutor.quiz.draw(args.topic, filters_from(args))
    print(f"{task.chunks[0].source_label()}\n\n{task.text}\n")
    print("Deine Antwort (mit einer Leerzeile abschließen):")
    lines = []
    while line := input():
        lines.append(line)
    if not lines:
        raise TutorError("Keine Antwort eingegeben.")
    basis = task.solution[0].source_label() if task.solution else "ohne Musterlösung, nur grob geprüft"
    grade = tutor.quiz.grade(task, "\n".join(lines))
    print(f"Einschätzung: {grade.percent} % (Grundlage: {basis}, keine offizielle Bewertung)")
    for title, remarks in (("Richtig", grade.correct), ("Fehlt oder falsch", grade.missing)):
        if remarks:
            print(f"\n{title}:")
            print("\n".join(f"- {remark}" for remark in remarks))
    print(f"\nTipp: {grade.hint}")


def run_chunks(args: argparse.Namespace, settings: Settings) -> None:
    path = args.file.resolve()
    if not path.is_file():
        raise TutorError(f"{path} nicht gefunden")
    data_dir = settings.data_dir.resolve()
    name = path.relative_to(data_dir).as_posix() if path.is_relative_to(data_dir) else path.name
    document, chunks = prepare_file(path, name, hash_file(path), settings)
    for chunk in chunks:
        details = f"Abschnitt {chunk.section}, {len(chunk.text)} Zeichen, davon {chunk.overlap} Überlappung"
        print(f"=== Chunk {chunk.index} | {chunk.source_label()} | {chunk.meta.kind} | {details} ===")
        print(f"{chunk.embedding_text()}\n")
    print(f"{len(chunks)} Chunks aus {len(document.pages)} Seiten")


def run_eval(args: argparse.Namespace, settings: Settings) -> None:
    questions = load_questions(args.file or settings.data_dir / "eval.yaml")
    tutor = build_tutor(settings)
    limit = args.k or settings.top_k
    for mode in args.mode or ["dense", "bm25", "hybrid"]:
        results = evaluate(tutor.retriever, questions, limit, mode, args.rerank)
        print(
            f"{mode:7} Hit@1 {hit_rate(results, 1):5.0%}   Hit@{limit} {hit_rate(results, limit):5.0%}   "
            f"MRR {mean_reciprocal_rank(results):.2f}"
        )
        for result in results:
            if result.rank is None:
                best = result.found[0].source_label() if result.found else "nichts"
                print(f"        nicht gefunden: {result.question.question} (Platz 1 war: {best})")


def run_scores(args: argparse.Namespace, settings: Settings) -> None:
    tutor = build_tutor(settings)
    print(f"MIN_SCORE {settings.min_score}\n")
    print("Kosinus    BM25  Frage")
    for question in args.questions:
        result = tutor.retriever.search(
            question, filters_from(args), mode="hybrid", with_solutions=is_term_question(question)
        )
        print(f"{result.best_similarity or 0:7.3f} {result.best_keyword_score or 0:7.2f}  {question}")
        for hit in result.hits:
            print(f"                   {hit.chunk.source_label()} ({hit.chunk.meta.kind})")


def run_status(args: argparse.Namespace, settings: Settings) -> None:
    state = IndexState.load(settings.state_file)
    print(f"Dateien im Index: {len(state.files)}")
    for name, entry in state.files.items():
        print(f"  {name}: {entry.chunks} Chunks, {entry.pages} Seiten{', OCR' if entry.ocr else ''}")
    tutor = build_tutor(settings)
    checks = {
        "Qdrant": lambda: f"{tutor.store.count()} Chunks",
        "Ollama": lambda: ", ".join(tutor.ollama.installed_models()) or "keine Modelle installiert",
    }
    for name, check in checks.items():
        try:
            print(f"{name}: {check()}")
        except TutorError as error:
            print(f"{name}: {error} {error.detail}")


def run_openapi(args: argparse.Namespace, settings: Settings) -> None:
    from .api import create_api, schema_json

    args.file.write_text(schema_json(create_api(build_tutor(settings))), encoding="utf-8", newline="\n")


def run_serve(args: argparse.Namespace, settings: Settings) -> None:
    import uvicorn

    from .api import create_api

    uvicorn.run(create_api(build_tutor(settings)), host=args.host, port=args.port)
