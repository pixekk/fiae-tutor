from datetime import date

import docx
import httpx
import pytest
import xlwt
from conftest import EXAM_PAGES, SOLUTION, write_pdf

from fiae_tutor import loaders
from fiae_tutor.app import build_tutor
from fiae_tutor.bm25 import BM25, is_term_question
from fiae_tutor.errors import TutorError
from fiae_tutor.evaluation import evaluate, hit_rate, load_questions, mean_reciprocal_rank
from fiae_tutor.ingest import ingest
from fiae_tutor.models import Filters, Page
from fiae_tutor.ollama import Ollama
from fiae_tutor.prompts import NO_ANSWER
from fiae_tutor.state import IndexState


def run_ingest(tutor, **options):
    return ingest(tutor.settings, tutor.store, tutor.ollama, log=lambda message: None, **options)


def test_ingest_is_incremental(tutor, material, fake_ollama):
    assert len(run_ingest(tutor).processed) == 3
    count = tutor.store.count()
    fake_ollama.embedded.clear()

    assert len(run_ingest(tutor).unchanged) == 3
    assert fake_ollama.embedded == []

    (material / "Datensicherung.md").write_text("Nur noch ein kurzer Satz.", encoding="utf-8")
    (material / "AP2/2021 Sommer/Loesungen.txt").unlink()
    report = run_ingest(tutor)
    assert report.processed == ["Datensicherung.md"]
    assert report.removed == ["AP2/2021 Sommer/Loesungen.txt"]
    assert tutor.store.count() == count - 2


def test_changed_settings_and_lost_volume_rebuild_the_index(tutor, material):
    run_ingest(tutor)
    tutor.store.reset()
    assert len(run_ingest(tutor).processed) == 3
    tutor.settings.chunk_size = 800
    assert len(run_ingest(tutor).processed) == 3


def test_broken_file_does_not_stop_the_run(tutor, material):
    (material / "defekt.pdf").write_bytes(b"kein PDF")
    report = run_ingest(tutor)
    assert list(report.failed) == ["defekt.pdf"]
    assert len(report.processed) == 3


def test_scanned_pdf_triggers_ocr_but_blank_page_does_not(tmp_path, settings, monkeypatch):
    text = "Diese Seite hat einen ganz normalen Textlayer mit genug Zeichen."
    write_pdf(tmp_path / "leer.pdf", text, "")
    write_pdf(tmp_path / "scan.pdf", text, "x")
    write_pdf(tmp_path / "ocr.pdf", text, "Dieser Text stammt aus der nachgestellten Texterkennung.")
    monkeypatch.setattr(loaders, "run_ocr", lambda *args: tmp_path / "ocr.pdf")

    assert not loaders.load_pdf(tmp_path / "leer.pdf", "leer.pdf", "hash", settings).used_ocr
    scanned = loaders.load_pdf(tmp_path / "scan.pdf", "scan.pdf", "hash", settings)
    assert scanned.used_ocr
    assert "Texterkennung" in scanned.pages[1].text


def test_docx_keeps_headings_and_tables(tmp_path):
    document = docx.Document()
    document.add_heading("Schichtenmodell", level=2)
    document.add_paragraph("Ein Modell mit sieben Schichten.")
    table = document.add_table(rows=1, cols=2)
    table.cell(0, 0).text, table.cell(0, 1).text = "Schicht", "Aufgabe"
    document.save(str(tmp_path / "test.docx"))
    text = loaders.read_docx(tmp_path / "test.docx")
    assert text == "## Schichtenmodell\n\nEin Modell mit sieben Schichten.\n\nSchicht | Aufgabe"


def test_xls_keeps_sheets_rows_and_readable_numbers(tmp_path, settings):
    workbook = xlwt.Workbook()
    sheet = workbook.add_sheet("Angebot")
    for row, values in enumerate([["Bezeichnung", "", "Preis"], [], ["Blumen-\nvase", "", 0.1 + 0.2]]):
        for column, value in enumerate(values):
            sheet.write(row, column, value)
    sheet.write(3, 0, 240)
    sheet.write(3, 1, date(2024, 5, 7), xlwt.easyxf(num_format_str="DD.MM.YYYY"))
    workbook.add_sheet("Leer")
    workbook.save(str(tmp_path / "ALT.XLS"))

    document = loaders.load_document(tmp_path / "ALT.XLS", "ALT.XLS", "hash", settings)
    assert document.pages[0].text == (
        "## Angebot\nBezeichnung |  | Preis\nBlumen- vase |  | 0.3\n240 | 07.05.2024"
    )


def test_repeated_headers_are_removed_but_content_stays():
    pages = [
        Page(n, f"Kopfzeile\n1. Aufgabe\nInhalt {n}\n100\nText {n} Ende\nmehr\nSeite {n}")
        for n in range(1, 6)
    ]
    cleaned = loaders.remove_repeated_lines(pages)
    assert "Kopfzeile" not in cleaned[0].text
    assert "Seite" not in cleaned[0].text
    assert "1. Aufgabe" in cleaned[0].text
    assert "100" in cleaned[0].text


def test_hyphenation_is_repaired():
    assert loaders.clean_text("Daten-\nbank und SQL-\nAbfrage") == "Datenbank und SQL-\nAbfrage"


def test_bm25_prefers_rare_terms():
    index = BM25(["Netz Netz Netz", "Netz mit IPv6", "ganz anderes Thema"])
    assert [number for number, _ in index.search("Netze mit IPv6")] == [1, 0]


@pytest.mark.parametrize("mode", ["dense", "bm25", "hybrid"])
def test_search_finds_the_right_source(tutor, material, mode):
    run_ingest(tutor)
    hits = tutor.retriever.search("Wie funktioniert eine Vollsicherung?", mode=mode).hits
    assert hits[0].chunk.file == "Datensicherung.md"


def test_filters_apply_to_both_searches(tutor, material):
    run_ingest(tutor)
    hits = tutor.retriever.search("Vollsicherung Router", Filters(part="AP2", year=2021)).hits
    assert hits
    assert {hit.chunk.meta.part for hit in hits} == {"AP2"}


def add_fisi_exam(settings):
    folder = settings.data_dir / "fisi" / "ap2" / "2021-sommer"
    folder.mkdir(parents=True)
    write_pdf(folder / "aufgaben.pdf", *EXAM_PAGES)


@pytest.mark.parametrize("mode", ["dense", "bm25", "hybrid"])
def test_all_berufe_are_searched_unless_filtered(tutor, material, settings, mode):
    add_fisi_exam(settings)
    run_ingest(tutor)

    def found(filters=None):
        hits = tutor.retriever.search("Router Switch Netzwerk", filters, mode=mode).hits
        return {hit.chunk.meta.beruf for hit in hits}

    assert found() == {None, "fisi"}
    assert found(Filters(beruf="fisi")) == {"fisi"}
    assert found(Filters(beruf="ik")) == set()


def test_quiz_never_uses_the_solution_of_another_beruf(tutor, material, settings):
    add_fisi_exam(settings)
    run_ingest(tutor)
    assert tutor.quiz.draw("Router Switch Netzwerk", Filters(beruf="fisi")).solution == []


def test_index_of_an_older_version_must_be_rebuilt(tutor, material, settings):
    run_ingest(tutor)
    state = IndexState.load(settings.state_file)
    state.config["pipeline"] = 1
    state.save(settings.state_file)
    with pytest.raises(TutorError, match="neu einlesen"):
        tutor.rag.ask("Frage")
    assert len(run_ingest(tutor).processed) == 3


def tags_by_task(tutor):
    return {
        chunk.task: chunk.meta.topics
        for chunk in tutor.store.all_chunks()
        if chunk.file.endswith("Aufgaben.pdf") and chunk.task
    }


def test_tasks_are_tagged_once_and_can_be_filtered(tutor, material, fake_ollama):
    fake_ollama.reply = '{"topics": ["netzwerk", "erfunden", "netzwerk", "hardware"]}'
    run_ingest(tutor)
    assert tags_by_task(tutor) == {1: ["netzwerk", "hardware"], 2: ["netzwerk", "hardware"]}
    notes = [chunk for chunk in tutor.store.all_chunks() if chunk.file == "Datensicherung.md"]
    assert all(chunk.meta.topics == [] for chunk in notes)
    assert "netzwerk" in fake_ollama.chats[0]["format"]["properties"]["topics"]["items"]["enum"]
    assert len(fake_ollama.chats) == 4

    run_ingest(tutor)
    assert len(fake_ollama.chats) == 4
    for mode in ("dense", "bm25", "hybrid"):
        hits = tutor.retriever.search("Vollsicherung Router", Filters(topic="netzwerk"), mode=mode).hits
        assert hits
        assert all("netzwerk" in hit.chunk.meta.topics for hit in hits)
        assert tutor.retriever.search("Router", Filters(topic="sql"), mode=mode).hits == []


@pytest.mark.parametrize("reply", ["kein JSON", "{}", '{"topics": null}'])
def test_unusable_tags_do_not_stop_the_ingest(tutor, material, fake_ollama, reply):
    fake_ollama.reply = reply
    report = run_ingest(tutor)
    assert len(report.processed) == 3
    assert len(report.untagged) == 2
    assert tags_by_task(tutor) == {1: [], 2: []}


def test_missing_language_model_does_not_stop_the_ingest(settings, material, fake_ollama):
    def without_language_model(request):
        if request.url.path == "/api/chat":
            return httpx.Response(404, json={"error": "model not found"})
        return fake_ollama.handle(request)

    tutor = build_tutor(settings, Ollama(settings, httpx.MockTransport(without_language_model)))
    report = run_ingest(tutor)
    assert len(report.processed) == 3
    assert len(report.untagged) == 2


def test_rerank_uses_model_order_and_ignores_invalid_numbers(tutor, material, fake_ollama):
    run_ingest(tutor)
    plain = tutor.retriever.search("Router Switch Netzwerk", rerank=False).hits
    fake_ollama.reply = '{"ranking": [2, 99, 2]}'
    ranked = tutor.retriever.search("Router Switch Netzwerk", rerank=True).hits
    assert [hit.chunk.id for hit in ranked[:2]] == [plain[1].chunk.id, plain[0].chunk.id]
    assert len(ranked) == len(plain)


def test_answer_has_sources_and_context(tutor, material, fake_ollama):
    run_ingest(tutor)
    answer = tutor.rag.ask("Was ist der Unterschied zwischen Router und Switch?")
    assert "".join(answer.tokens) == fake_ollama.reply
    prompt = fake_ollama.chats[-1]["messages"][-1]["content"]
    assert answer.sources[0].source_label() in prompt
    assert fake_ollama.chats[-1]["think"] is False
    assert any(source.page == 2 for source in answer.sources)


def test_unrelated_question_never_reaches_the_model(tutor, material, fake_ollama):
    run_ingest(tutor)
    fake_ollama.chats.clear()
    with pytest.raises(TutorError) as error:
        tutor.rag.ask("Kuchenrezept Schokolade")
    assert error.value.code == "no_sources"
    assert error.value.message == f"{NO_ANSWER} Formuliere die Frage konkreter."
    assert len(fake_ollama.chats) == 1
    assert "questions" in fake_ollama.chats[0]["format"]["properties"]


def test_follow_up_is_rewritten_before_searching(tutor, material, fake_ollama):
    run_ingest(tutor)
    fake_ollama.topic = "Wie viel Speicherplatz braucht eine Vollsicherung?"
    history = [
        {"role": "user", "content": "Was ist eine Vollsicherung?"},
        {"role": "assistant", "content": "..."},
    ]
    answer = tutor.rag.ask("Und wie viel Platz braucht das?", history)
    assert answer.query == fake_ollama.topic
    assert answer.sources[0].file == "Datensicherung.md"


HISTORY = [{"role": "user", "content": "Vollsicherung"}, {"role": "assistant", "content": "..."}]


def test_weak_rewrite_falls_back_to_the_original_question(tutor, material, fake_ollama, caplog):
    run_ingest(tutor)
    tutor.settings.min_score = 0.3
    fake_ollama.topic = "Kuchenrezept Schokolade"
    answer = tutor.rag.ask("Router Switch Netzwerk", HISTORY)
    assert answer.query == "Kuchenrezept Schokolade"
    assert any("Router" in source.text for source in answer.sources)
    assert "Suchfrage: Kosinus 0.000, BM25 0.00" in caplog.text
    assert "Originalfrage: Kosinus 0." in caplog.text
    assert "Kuchenrezept" not in caplog.text and "Router" not in caplog.text


def test_keyword_hits_prevent_an_early_refusal(tutor, material, fake_ollama):
    run_ingest(tutor)
    tutor.settings.min_score = 0.99
    answer = tutor.rag.ask("Vollsicherung")
    assert answer.sources[0].file == "Datensicherung.md"
    assert "".join(answer.tokens) == fake_ollama.reply


def test_dense_mode_still_refuses_weak_hits(tutor, material):
    run_ingest(tutor)
    tutor.settings.min_score = 0.99
    tutor.settings.retrieval_mode = "dense"
    with pytest.raises(TutorError, match=NO_ANSWER):
        tutor.rag.ask("Vollsicherung")


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("Pseudocode", True),
        ("Pseudocode als Codefeld", True),
        ("Pseudocode Beispiel Lösung", True),
        ("Was ist Pseudocode?", True),
        ("Welche Normalform erfüllt die Tabelle Pflanzen nach dem Umbau?", False),
        ("Und?", False),
        ("?", False),
    ],
)
def test_term_questions(question, expected):
    assert is_term_question(question) is expected


def add_pseudocode_files(settings):
    for year in range(2030, 2038):
        folder = settings.data_dir / "ap2" / f"{year}-sommer"
        folder.mkdir(parents=True)
        task = f"1. Aufgabe (10 Punkte)\nPseudocode Pseudocode Pseudocode: Zählen Sie {year} Igel.\n"
        (folder / "aufgaben.txt").write_text(task, encoding="utf-8")
    solution = "1. Aufgabe (10 Punkte)\nLösung in Pseudocode: Für jeden Igel erhöhe anzahl um eins, gib anzahl aus.\n"
    (folder / "loesungen.txt").write_text(solution, encoding="utf-8")


@pytest.mark.parametrize("mode", ["dense", "bm25", "hybrid"])
def test_term_question_also_searches_solution_files(tutor, settings, mode):
    add_pseudocode_files(settings)
    settings.retrieval_mode = mode
    run_ingest(tutor)
    plain = tutor.retriever.search("Pseudocode").hits
    assert {hit.chunk.meta.kind for hit in plain} == {"pruefung"}

    sources = tutor.rag.ask("Pseudocode").sources
    assert [source.file for source in sources if source.meta.kind == "loesung"] == [
        "ap2/2037-sommer/loesungen.txt"
    ]
    assert len(sources) == settings.top_k


def test_term_question_prefers_the_solution_of_a_found_task(tutor, settings):
    add_pseudocode_files(settings)
    for name, text in {
        "ap2/2037-sommer/loesungen.txt": "1. Aufgabe (10 Punkte)\nFür jeden Igel erhöhe anzahl um eins.\n",
        "ap1/2020-herbst/loesungen.txt": "".join(
            f"{number}. Aufgabe (10 Punkte)\nDer Router {number} verbindet Netze.\n" for number in range(1, 9)
        ),
    }.items():
        path = settings.data_dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    run_ingest(tutor)
    settings.top_k = 8
    files = [source.file for source in tutor.rag.ask("Pseudocode").sources]
    assert "ap2/2037-sommer/loesungen.txt" in files


def test_quiz_draws_whole_task_and_finds_solution(tutor, material, fake_ollama):
    run_ingest(tutor)
    task = tutor.quiz.draw("Router Switch Netzwerk")
    assert task.chunks[0].task == 2
    assert task.chunks[0].file.endswith("Aufgaben.pdf")
    assert task.solution[0].file.endswith("Loesungen.txt")
    assert tutor.quiz.get(task.id) == task

    fake_ollama.reply = '{"percent": 50, "correct": [], "missing": [], "hint": "Weiter so."}'
    assert tutor.quiz.grade(task, "Meine Antwort").percent == 50
    prompt = fake_ollama.chats[-1]["messages"][-1]["content"]
    assert "Der Router verbindet Netze" in prompt
    assert "Meine Antwort" in prompt


def test_quiz_finds_solution_in_new_folder_scheme(tutor, settings):
    for part in ("ap1", "zwischenpruefung"):
        folder = settings.data_dir / part / "2023-fruehjahr"
        folder.mkdir(parents=True)
        write_pdf(folder / "aufgaben.pdf", *EXAM_PAGES)
        (folder / "loesungen.txt").write_text(SOLUTION, encoding="utf-8")
    run_ingest(tutor)
    for part, folder in (("AP1", "ap1"), ("ZP", "zwischenpruefung")):
        task = tutor.quiz.draw("Router Switch Netzwerk", Filters(part=part, year=2023))
        assert task.chunks[0].file == f"{folder}/2023-fruehjahr/aufgaben.pdf"
        assert task.solution[0].file == f"{folder}/2023-fruehjahr/loesungen.txt"


def test_quiz_ignores_unrelated_tasks_and_repeats(tutor, material):
    run_ingest(tutor)
    drawn = {tutor.quiz.draw("Router Switch Netzwerk").chunks[0].task for _ in range(20)}
    assert drawn == {2}
    task = tutor.quiz.draw("Router Switch Netzwerk")
    with pytest.raises(TutorError, match="schon dran"):
        tutor.quiz.draw("Router Switch Netzwerk", seen=[task.id])


def test_quiz_without_matching_task(tutor, material):
    run_ingest(tutor)
    with pytest.raises(TutorError, match="keine Aufgabe"):
        tutor.quiz.draw("Kuchenrezept Schokolade")


def test_empty_index_and_changed_model_are_explained(tutor, material):
    with pytest.raises(TutorError, match="Index ist leer"):
        tutor.rag.ask("Frage")
    run_ingest(tutor)
    tutor.settings.embed_model = "anderes-modell"
    with pytest.raises(TutorError, match="neu einlesen"):
        tutor.rag.ask("Frage")


def test_ollama_errors_are_explained(settings):
    def offline(request):
        raise httpx.ConnectError("offline")

    with pytest.raises(TutorError, match="nicht erreichbar"):
        Ollama(settings, httpx.MockTransport(offline)).embed(["Text"])
    missing = Ollama(settings, httpx.MockTransport(lambda request: httpx.Response(404, json={"error": "x"})))
    with pytest.raises(TutorError, match="ollama pull gemma4:12b"):
        missing.complete([])


def test_unreachable_qdrant_is_explained(settings):
    settings.qdrant_url = "http://127.0.0.1:9"
    with pytest.raises(TutorError, match="Qdrant"):
        build_tutor(settings).store.count()


def test_evaluation(tutor, material, tmp_path):
    run_ingest(tutor)
    path = tmp_path / "eval.yaml"
    path.write_text(
        "questions:\n"
        "  - question: Router und Switch erklären\n"
        "    expected: [{file: '*/Aufgaben.pdf', page: 2}]\n"
        "  - question: Vollsicherung\n"
        "    expected: [{file: gibt-es-nicht.pdf}]\n",
        encoding="utf-8",
    )
    results = evaluate(tutor.retriever, load_questions(path), 5, "hybrid", rerank=False)
    assert results[0].rank
    assert results[1].rank is None
    assert hit_rate(results, 5) == 0.5
    assert mean_reciprocal_rank(results) == 1 / results[0].rank / 2
