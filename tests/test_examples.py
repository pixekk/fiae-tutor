"""Wünsche nach Beispielen und Diagrammen. Alle Texte sind frei erfunden."""

import os

import pytest

from fiae_tutor.app import build_tutor
from fiae_tutor.checking import UNSUPPORTED, check_answer, split_parts
from fiae_tutor.ingest import ingest
from fiae_tutor.models import Filters
from fiae_tutor.prompts import ANSWER_SYSTEM, NO_ANSWER, NO_IMAGES, OWN_EXAMPLE

JOIN_NOTES = """# Verbundabfragen

## INNER JOIN
Ein INNER JOIN liefert nur Zeilen, die in beiden Tabellen einen passenden Partner haben.
Die Tabelle Igel hat die Spalten IgelNr, Name und GartenNr. Die Tabelle Garten hat die Spalten GartenNr und Ort.

## LEFT JOIN
Ein LEFT JOIN liefert alle Zeilen der linken Tabelle, auch ohne passenden Partner in der rechten.
"""
JOIN_SOLUTION = """1. Aufgabe (10 Punkte)
SELECT Igel.Name, Garten.Ort FROM Igel INNER JOIN Garten ON Igel.GartenNr = Garten.GartenNr;

2. Aufgabe (10 Punkte)
SELECT Igel.Name FROM Igel LEFT JOIN Garten ON Igel.GartenNr = Garten.GartenNr WHERE Garten.Ort IS NULL;
"""
CLASS_NOTES = """# Klassen im Igelhaus

Die Klasse Tier hat die Attribute name und gewicht. Die Klasse Igel erbt von der Klasse Tier.
Ein Garten enthält beliebig viele Igel.
"""
LAYER_NOTES = """# Schichten der Igel-App

Die Igel-App besteht aus drei Schichten. Die Oberfläche ruft die Logikschicht auf.
Die Logikschicht ruft die Datenschicht auf.
"""
JOIN_QUESTION = "Was ist ein INNER JOIN? Zeig mir ein Beispiel"
JOIN_COMPARISON = "Worin unterscheiden sich INNER, LEFT und FULL JOIN? Gib je ein Beispiel."
SOLUTION_FILE = "ap2/2031-sommer/loesungen.txt"


def add_files(tutor, files: dict[str, str]) -> None:
    for name, text in files.items():
        path = tutor.settings.data_dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    ingest(tutor.settings, tutor.store, tutor.ollama, log=lambda message: None)


def many_notes() -> dict[str, str]:
    return {
        f"notiz{number}.md": f"# INNER JOIN {number}\n\nEin INNER JOIN verbindet Tabellen, Merksatz {number}.\n"
        for number in range(12)
    }


@pytest.mark.parametrize("mode", ["dense", "bm25", "hybrid"])
def test_example_question_also_finds_code(tutor, settings, mode):
    settings.retrieval_mode = mode
    add_files(tutor, many_notes() | {SOLUTION_FILE: JOIN_SOLUTION})
    question = "Erkläre bitte ausführlich den Begriff INNER JOIN"
    plain = [source.file for source in tutor.rag.ask(question).sources]
    assert SOLUTION_FILE not in plain

    sources = tutor.rag.ask(f"{question} mit Beispiel").sources
    assert any("INNER JOIN Garten ON" in source.text for source in sources)
    assert len(sources) == settings.top_k


def test_solution_search_respects_filters_and_prefers_matching_code(tutor):
    add_files(
        tutor, {"notiz.md": JOIN_NOTES, SOLUTION_FILE: JOIN_SOLUTION + "\n3. Aufgabe\nIgel mögen Laub.\n"}
    )
    search = tutor.retriever.search_solutions
    assert search("INNER JOIN Beispiel", Filters(part="AP1")) == []
    assert search("Beispiel für Vollsicherung") == []
    assert "INNER JOIN Garten ON" in search("Zeige ein Beispiel für INNER JOIN")[0].text


TASKS = "".join(
    f"{number}. Aufgabe (10 Punkte)\nBeschreiben Sie Schritt {number} beim Bau eines Igelhauses aus Holz.\n\n"
    for number in range(1, 5)
)
SOLUTIONS = "".join(
    f"{number}. Aufgabe (10 Punkte)\nErwartet: Merkmal {number}.\n\n" for number in range(1, 5)
)
TASK_QUESTION = "Welche Schritte sind beim Bau eines Igelhauses aus Holz in der Werkstatt nötig?"


def test_solutions_of_found_tasks_are_always_added(tutor, settings):
    exam = "ap2/2031-sommer"
    add_files(
        tutor,
        {
            f"{exam}/aufgaben.txt": TASKS,
            SOLUTION_FILE: SOLUTIONS,
            "ap2/2030-sommer/loesungen.txt": SOLUTIONS,
        },
    )
    sources = tutor.rag.ask(TASK_QUESTION).sources
    tasks = {chunk.task for chunk in sources if chunk.meta.kind == "pruefung"}
    solutions = [chunk for chunk in sources if chunk.meta.kind == "loesung"]
    assert {chunk.file for chunk in solutions} == {SOLUTION_FILE}
    assert len(solutions) == 3
    assert {chunk.task for chunk in solutions} <= tasks
    assert len(sources) <= settings.top_k


def test_weakest_hits_make_room_but_solved_tasks_stay(tutor, settings):
    settings.top_k = 3
    notes = {f"notiz{number}.md": f"# Holz\n\n{TASK_QUESTION} Tipp {number}.\n" for number in range(2)}
    task = f"1. Aufgabe (10 Punkte)\n{TASK_QUESTION.replace('Werkstatt', 'Scheune')}\n"
    add_files(tutor, notes | {"ap2/2031-sommer/aufgaben.txt": task, SOLUTION_FILE: SOLUTIONS})
    plain = [hit.chunk.meta.kind for hit in tutor.retriever.search(TASK_QUESTION).hits]
    assert plain == ["unterricht", "unterricht", "pruefung"]
    kinds = [source.meta.kind for source in tutor.rag.ask(TASK_QUESTION).sources]
    assert kinds == ["unterricht", "pruefung", "loesung"]


@pytest.mark.parametrize("thorough", [False, True])
def test_join_comparison_contains_solutions(tutor, fake_ollama, thorough):
    add_files(tutor, many_notes() | {"notiz.md": JOIN_NOTES, SOLUTION_FILE: JOIN_SOLUTION})
    fake_ollama.subquestions = ["Was ist ein INNER JOIN?", "Was ist ein LEFT JOIN?", "Was ist ein FULL JOIN?"]
    *_, answer = tutor.rag.run(JOIN_COMPARISON, thorough=thorough)
    assert sum(source.meta.kind == "loesung" for source in answer.sources) >= 2


def test_prompt_names_sources_with_matching_code(tutor, fake_ollama):
    add_files(tutor, {"notiz.md": JOIN_NOTES, SOLUTION_FILE: JOIN_SOLUTION})
    answer = tutor.rag.ask(JOIN_QUESTION)
    assert "".join(answer.tokens) == fake_ollama.reply
    sources = answer.sources
    number = next(i for i, source in enumerate(sources, start=1) if "INNER JOIN Garten" in source.text)
    prompt = fake_ollama.chats[-1]["messages"][-1]["content"].split("</frage>")[1]
    assert "Code aus den Unterlagen steht in" in prompt and f"[{number}]" in prompt

    for question in ("Was ist ein INNER JOIN?", "Zeige den INNER JOIN als Bild"):
        assert "".join(tutor.rag.ask(question).tokens) == fake_ollama.reply
        assert fake_ollama.chats[-1]["messages"][-1]["content"].endswith("</frage>")


def test_every_term_gets_its_own_code(tutor, fake_ollama):
    add_files(tutor, many_notes() | {SOLUTION_FILE: JOIN_SOLUTION})
    fake_ollama.subquestions = ["Was ist INNER JOIN?", "Was ist LEFT JOIN?"]
    *_, answer = tutor.rag.run("INNER JOIN und LEFT JOIN mit Beispiel", thorough=True)
    text = " ".join(source.text for source in answer.sources)
    assert "INNER JOIN Garten ON" in text and "LEFT JOIN Garten ON" in text


def statements(text: str) -> list[str]:
    assert "".join(part.text for part in split_parts(text)) == text
    return [part.text.strip() for part in split_parts(text) if part.is_statement]


@pytest.mark.parametrize(
    "block",
    [
        "```mermaid\nclassDiagram\n  Tier <|-- Igel\n```",
        "```\n+------+     +------+\n| Igel | --> | Tier |\n+------+     +------+\n```",
        "```text\nOberfläche --> Logik\n```",
    ],
)
def test_diagrams_are_not_counted(block):
    assert statements(f"{NO_IMAGES}\n\n{block}\n\nIgel erben von Tier [1].") == ["Igel erben von Tier [1]."]


@pytest.mark.parametrize(
    "code", ["```sql\nSELECT a --> b\n```", "```html\n<!-- x -->\n```", "```\na = 1\n```"]
)
def test_code_is_still_checked(code):
    assert statements(code) == [code]


def test_own_examples_are_ignored_but_claimed_sources_are_checked():
    text = (
        "Ein INNER JOIN verbindet Tabellen [1].\n\n"
        f"**{OWN_EXAMPLE}:**\n\n```sql\nSELECT 1;\n```\nDas liefert eine Zeile. Das steht im Skript [1].\n\n"
        "## Fazit\nEr ist nützlich.\n"
    )
    assert statements(text) == [
        "Ein INNER JOIN verbindet Tabellen [1].",
        "Das steht im Skript [1].",
        "Er ist nützlich.",
    ]


def test_own_example_is_not_marked_as_unsupported(tutor, fake_ollama):
    fake_ollama.unsupported = {1}
    example = f"**{OWN_EXAMPLE}:**\nIgel Ida wohnt im Garten."
    text, result = check_answer(f"Falsch [1].\n\n{example}", [], tutor.ollama)
    assert text == f"Falsch [1]. {UNSUPPORTED}\n\n{example}"
    assert (result.supported, result.total) == (0, 1)


def test_rules_separate_content_and_form():
    assert NO_IMAGES in ANSWER_SYSTEM
    assert OWN_EXAMPLE in ANSWER_SYSTEM
    assert "nie wegen der gewünschten Darstellung" in ANSWER_SYSTEM


live = pytest.mark.skipif(not os.environ.get("FIAE_LIVE_TESTS"), reason="braucht ein echtes Ollama")


@pytest.fixture
def live_tutor(settings):
    settings.min_score = 0.3
    settings.ollama_url = os.environ.get("OLLAMA_URL", settings.ollama_url)
    return build_tutor(settings)


def ask(tutor, question: str, thorough: bool) -> str:
    *_, answer = tutor.rag.run(question, thorough=thorough)
    text = "".join(answer.tokens)
    print(text)
    return text


@live
@pytest.mark.parametrize("thorough", [False, True])
@pytest.mark.parametrize("with_solution", [False, True])
def test_live_join_example_is_supported_or_labelled(live_tutor, thorough, with_solution):
    add_files(
        live_tutor, {"notiz.md": JOIN_NOTES} | ({SOLUTION_FILE: JOIN_SOLUTION} if with_solution else {})
    )
    answer = ask(live_tutor, JOIN_QUESTION, thorough)
    assert NO_ANSWER not in answer
    assert (OWN_EXAMPLE in answer) is not with_solution
    assert "Igel INNER JOIN Garten" in " ".join(answer.split()) or not with_solution
    assert "SELECT" in answer


@live
@pytest.mark.parametrize("thorough", [False, True])
def test_live_join_comparison(live_tutor, thorough):
    add_files(live_tutor, {"notiz.md": JOIN_NOTES, SOLUTION_FILE: JOIN_SOLUTION})
    *_, answer = live_tutor.rag.run(JOIN_COMPARISON, thorough=thorough)
    text = "".join(answer.tokens)
    print(text)
    assert any(source.meta.kind == "loesung" for source in answer.sources)
    assert "INNER JOIN Garten" in text and "LEFT JOIN Garten" in text


@live
@pytest.mark.parametrize("thorough", [False, True])
@pytest.mark.parametrize(
    ("question", "sign"),
    [
        ("Zeige die Klassen Tier, Igel und Garten als Bild", "```mermaid"),
        ("Zeige die Schichten der Igel-App als Grafik", "```"),
    ],
)
def test_live_picture_becomes_a_diagram(live_tutor, question, sign, thorough):
    add_files(
        live_tutor,
        {"klassen.md": CLASS_NOTES, "schichten.md": LAYER_NOTES, SOLUTION_FILE: JOIN_SOLUTION},
    )
    answer = ask(live_tutor, question, thorough)
    assert "Bilder kann ich nicht erzeugen" in answer
    assert sign in answer
    assert answer.count("```") == 2
    assert "steht nichts in den Unterlagen" not in answer
    assert OWN_EXAMPLE not in answer
