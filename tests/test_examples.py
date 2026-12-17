"""Wünsche nach Beispielen und Diagrammen. Alle Texte sind frei erfunden."""

import re

import pytest
from conftest import add_files, ask, live

from fiae_tutor.checking import UNSUPPORTED, check_answer, split_parts
from fiae_tutor.models import Filters
from fiae_tutor.prompts import ANSWER_SYSTEM, NO_ANSWER, NO_IMAGES, NO_SOLUTION, OWN_EXAMPLE
from fiae_tutor.retrieval import wants_solution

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
UML_NOTES = """# Klassendiagramm

Ein Klassendiagramm zeigt Klassen mit Attributen und Methoden sowie ihre Beziehungen.
Eine Assoziation zeigt, dass sich zwei Klassen kennen. Bei der Vererbung übernimmt eine Klasse die Merkmale einer anderen.
Bei der Komposition kann ein Teil nicht ohne das Ganze bestehen.
"""
LAYER_NOTES = """# Schichten der Igel-App

Die Igel-App besteht aus drei Schichten. Die Oberfläche ruft die Logikschicht auf.
Die Logikschicht ruft die Datenschicht auf.
"""
JOIN_QUESTION = "Was ist ein INNER JOIN? Zeig mir ein Beispiel"
JOIN_COMPARISON = "Worin unterscheiden sich INNER, LEFT und FULL JOIN? Gib je ein Beispiel."
SOLUTION_FILE = "ap2/2031-sommer/loesungen.txt"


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

    assert "".join(tutor.rag.ask("Was ist ein INNER JOIN?").tokens) == fake_ollama.reply
    assert "Code aus den Unterlagen" not in fake_ollama.chats[-1]["messages"][-1]["content"]


def last_prompt(tutor, fake_ollama, question: str, history=None) -> str:
    "".join(tutor.rag.ask(question, history).tokens)
    return fake_ollama.chats[-1]["messages"][-1]["content"]


CODE_WISHES = (
    "Gebe mir ein Beispiel für eine Java-Klasse mit Konstruktor, ein paar Klassenvariablen und Funktionen als Code",
    "Zeige mir ein JOIN-Beispiel",
    "Zeige Pseudocode für Bubblesort",
)
SORT_NOTES = """# Bubblesort

Aufgabe: Erstellen Sie ein Programmfragment in Pseudocode, das sieben Igel nach Gewicht sortiert.
"""
JAVA_NOTES = """# Java-Klassen

Aufgabe: Bestimmen Sie die Kopfzeile der Klasse Igelhaus in Java. Der Konstruktor bekommt die Anzahl der Plätze.
"""


@pytest.mark.parametrize("question", CODE_WISHES)
def test_example_wishes_always_allow_an_own_example(tutor, fake_ollama, question):
    add_files(tutor, {"notiz.md": JOIN_NOTES, "sort.md": SORT_NOTES, "java.md": JAVA_NOTES})
    assert f'"**{OWN_EXAMPLE}:**"' in last_prompt(tutor, fake_ollama, question)


def test_model_decides_about_other_wordings(tutor, fake_ollama):
    add_files(tutor, {"java.md": JAVA_NOTES})
    question = "Wie sieht der Konstruktor vom Igelhaus aus?"
    assert "Der Nutzer will ein Beispiel" not in last_prompt(tutor, fake_ollama, question)
    fake_ollama.wants_example = True
    assert "Der Nutzer will ein Beispiel" in last_prompt(tutor, fake_ollama, question)


DIAGRAM_ANSWER = (
    "Die Klasse steht im Skript [4].\n\n```mermaid\nclassDiagram\n  class Igel\n  werte[1]\n```\n[4]"
)


def test_follow_up_changes_the_last_answer(tutor, fake_ollama):
    add_files(tutor, {"klassen.md": CLASS_NOTES, "java.md": JAVA_NOTES})
    history = [
        {"role": "user", "content": "Zeige die Klasse Igel als Klassendiagramm"},
        {"role": "assistant", "content": DIAGRAM_ANSWER},
    ]
    fake_ollama.topic = "Klassendiagramm Attribute Tier Igel"
    fake_ollama.changes_answer = True
    answer = tutor.rag.ask("Füll das Diagramm mit Demodaten", history)
    assert "".join(answer.tokens) == fake_ollama.reply
    assert answer.query == fake_ollama.topic
    assert answer.sources[0].file == "klassen.md"
    prompt = fake_ollama.chats[-1]["messages"][-1]
    material = prompt["content"].split("<vorlage>")[1].split("</vorlage>")[0]
    assert "class Igel" in material and "werte[1]" in material and "[4]" not in material
    assert "Der Nutzer will das Diagramm gefüllt sehen" in prompt["content"]

    fake_ollama.topic = "Kuchenrezept"
    tutor.settings.min_score = 0.9
    assert tutor.rag.ask("Füll das Diagramm mit Demodaten", history).sources[0].file == "klassen.md"


def test_new_question_after_an_answer_is_not_a_change(tutor, fake_ollama):
    add_files(tutor, {"klassen.md": CLASS_NOTES})
    history = [{"role": "user", "content": "Igel"}, {"role": "assistant", "content": DIAGRAM_ANSWER}]
    fake_ollama.topic = "Was ist die Klasse Tier?"
    assert "<vorlage>" not in last_prompt(tutor, fake_ollama, "Und das Tier?", history)


PSEUDOCODE_SOLUTION = """1. Aufgabe (10 Punkte)
Pseudocode: FÜR jeden Igel WENN gewicht größer max DANN max = gewicht ENDE WENN ENDE FÜR

2. Aufgabe (10 Punkte)
Normalisierung: Tabelle Igel mit GartenNr als Fremdschlüssel, Tabelle Garten mit Ort.
"""
GA1_SOLUTION = "GA1/2014 Sommer/Loesungen.txt"


def many_tasks(topic: str) -> dict[str, str]:
    return {
        f"ap2/{year}-sommer/aufgaben.txt": f"1. Aufgabe (10 Punkte)\n{topic} {topic}: Zählen Sie {year} Igel.\n"
        for year in range(2015, 2027)
    }


@pytest.mark.parametrize(
    ("question", "topic"),
    [
        ("Hast du in den Lösungen Pseudocode-Beispiele?", "Pseudocode"),
        ("Hast du in den Lösugen Pseudocode-Beispiele?", "Pseudocode"),
        ("Zeige mir eine Musterlösung zu Normalisierung", "Normalisierung"),
        ("Gibt es einen Lösungsvorschlag zur Normalisierung?", "Normalisierung"),
    ],
)
def test_asking_for_solutions_uses_solution_pages(tutor, fake_ollama, question, topic):
    add_files(tutor, many_tasks(topic) | {GA1_SOLUTION: PSEUDOCODE_SOLUTION})
    answer = tutor.rag.ask(question)
    assert "".join(answer.tokens) == fake_ollama.reply
    solutions = [chunk for chunk in answer.sources if chunk.meta.kind == "loesung"]
    assert any(chunk.file == GA1_SOLUTION and topic in chunk.text for chunk in solutions)
    assert (
        f"Lösungsseiten durchsucht: {len(solutions)} gefunden"
        in fake_ollama.chats[-1]["messages"][-1]["content"]
    )


def test_half_of_the_sources_are_solutions(tutor, settings):
    settings.top_k = 8
    solutions = {
        f"ap2/{year}-winter/loesungen.txt": f"1. Aufgabe (10 Punkte)\nPseudocode: anzahl ist {year}.\n"
        for year in range(2015, 2027)
    }
    add_files(tutor, many_tasks("Pseudocode") | solutions)
    kinds = [chunk.meta.kind for chunk in tutor.rag.ask("Zeige Lösungen mit Pseudocode").sources]
    assert len(kinds) == 8
    assert kinds.count("loesung") >= 4


def test_model_learns_that_no_solution_was_found(tutor, fake_ollama):
    add_files(tutor, many_tasks("Pseudocode"))
    prompt = last_prompt(tutor, fake_ollama, "Wie ist die Lösung zum Pseudocode?")
    assert "Lösungsseiten durchsucht: 0 gefunden" in prompt and NO_SOLUTION in prompt
    assert NO_SOLUTION not in last_prompt(tutor, fake_ollama, "Zeige Pseudocode zum Zählen")


@pytest.mark.parametrize(
    ("word", "expected"),
    [
        ("Musterlösungen", True),
        ("Loesung", True),
        ("Lösng", True),
        ("Muterlösung", True),
        ("Namensauflösung", False),
        ("Löschung", False),
    ],
)
def test_solution_words_and_typos(word, expected):
    assert wants_solution(f"Erkläre die {word}") is expected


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
    assert NO_ANSWER not in ANSWER_SYSTEM


def test_example_wishes_never_offer_the_no_answer_sentence(tutor, fake_ollama):
    add_files(tutor, {"notiz.md": JOIN_NOTES})
    assert NO_ANSWER in last_prompt(tutor, fake_ollama, "Was ist ein INNER JOIN?")
    for question in (JOIN_QUESTION, "Zeige den INNER JOIN als Bild"):
        assert NO_ANSWER not in last_prompt(tutor, fake_ollama, question)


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
    assert NO_SOLUTION not in answer
    assert "Igel INNER JOIN Garten" in " ".join(answer.split()) or not with_solution
    assert "SELECT" in answer


@live
@pytest.mark.parametrize("thorough", [False, True])
@pytest.mark.parametrize("question", CODE_WISHES)
def test_live_example_wishes_get_code(live_tutor, question, thorough):
    add_files(live_tutor, {"notiz.md": JOIN_NOTES, "sort.md": SORT_NOTES, "java.md": JAVA_NOTES})
    answer = ask(live_tutor, question, thorough)
    assert OWN_EXAMPLE in answer
    assert "```" in answer.split(OWN_EXAMPLE)[1]
    assert "```java" in answer or "Java" not in question
    assert NO_SOLUTION not in answer and NO_ANSWER not in answer


@live
@pytest.mark.parametrize("thorough", [False, True])
def test_live_class_diagram_basics_and_demo_data(live_tutor, thorough):
    add_files(live_tutor, {"uml.md": UML_NOTES, "java.md": JAVA_NOTES})
    question = "Zeige die Grundlagen eines Klassendiagramms als Diagramm"
    answer = ask(live_tutor, question, thorough)
    assert answer.count("classDiagram") == 1 and OWN_EXAMPLE in answer
    assert not re.search(
        r"class (?:Klasse\w?|Beziehung|Assoziation|Vererbung|Komposition|Attribut|Methode)\b", answer
    )

    history = [{"role": "user", "content": question}, {"role": "assistant", "content": answer}]
    *_, filled = live_tutor.rag.run("Füll das Diagramm mit Demodaten", history, thorough=thorough)
    text = "".join(filled.tokens)
    print(text)
    assert OWN_EXAMPLE in text
    diagram = text.split("```mermaid")[1].split("```")[0]
    names = re.findall(r"class (\w+)", diagram)
    assert re.search(r"^\s*-\s*\w+", diagram, re.MULTILINE)
    assert any(re.search(rf"\+\s*{name}\(", diagram) for name in names)
    assert len(re.findall(r"^\s*\+\s*\w+\(", diagram, re.MULTILINE)) >= 2
    assert "keine Lösung" not in text and NO_ANSWER not in text


@live
@pytest.mark.parametrize("thorough", [False, True])
def test_live_solution_questions(live_tutor, thorough):
    add_files(live_tutor, many_tasks("Pseudocode") | {GA1_SOLUTION: PSEUDOCODE_SOLUTION})
    answer = ask(live_tutor, "Hast du in den Lösungen Pseudocode-Beispiele?", thorough)
    assert answer.startswith("Ja")
    assert "ENDE WENN" in answer
    assert NO_SOLUTION not in answer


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
