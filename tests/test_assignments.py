"""Zuordnungen und Allgemeinwissen. Die Skripttexte sind frei erfunden, die OSI-Schichten sind Standardwissen."""

import re

import pytest
from conftest import add_files, ask, live

from fiae_tutor.assignments import Assignment, find_assignments, has_uncertain_assignments
from fiae_tutor.checking import CheckResult, check_answer
from fiae_tutor.knowledge import NORMAL_FORMS, OSI, find_topics, format_layers
from fiae_tutor.models import Chunk, DocumentMeta
from fiae_tutor.prompts import GENERAL_KNOWLEDGE, MISSING_PART, NO_ANSWER

OSI_TABLE = "\n".join(f"{layer.number} {layer.name} {layer.english_name}" for layer in OSI.layers)
SWAPPED_TABLE = OSI_TABLE.replace("6 Darstellungsschicht Presentation", "6 Sitzungsschicht Session").replace(
    "5 Sitzungsschicht Session", "5 Darstellungsschicht Presentation"
)
OSI_QUESTION = "Zeige mir die ISO/OSI-Schichten mit je 1–2 Beispielen"
NORMAL_FORM_NOTES = """# Normalisierung

Bei der Normalisierung werden Tabellen so aufgeteilt, dass keine Redundanz entsteht.
In der ersten Normalform enthält jedes Feld der Tabelle Igel nur einen atomaren Wert.
"""
COMPARISON = "Was ist der Unterschied zwischen Normalisierung und Denormalisierung und wann nimmt man welche?"


def source(text: str) -> Chunk:
    return Chunk("1", "netz.md", 0, 0, text, 0, None, None, "", None, DocumentMeta())


def is_uncertain(answer: str, *texts: str, topics=()) -> bool:
    return has_uncertain_assignments(answer, [source(text) for text in texts], topics)


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        (
            "- **Schicht 7: Anwendungsschicht (Application Layer)** [1]",
            Assignment(7, "Anwendungsschicht", "Application Layer"),
        ),
        ("### Schicht 4 – Transportschicht", Assignment(4, "Transportschicht")),
        ("- **Anwendungsschicht (Schicht 7)**: HTTP [1]", Assignment(7, "Anwendungsschicht")),
        ("| 3 | Vermittlungsschicht (Network) | IP |", Assignment(3, "Vermittlungsschicht", "Network")),
        ("1. Planung (Planning)", Assignment(1, "Planung", "Planning", is_fixed_number=False)),
    ],
)
def test_assignments_are_found(line, expected):
    assert find_assignments(line) == [expected]


@pytest.mark.parametrize(
    "line",
    [
        "Der Igel hat 4 Beine.",
        "1. Zuerst wird der Laubhaufen im Garten aufgeschichtet.",
        "- Ein Switch verbindet Geräte [1]",
    ],
)
def test_sentences_are_no_assignments(line):
    assert find_assignments(line) == []


@pytest.mark.parametrize(
    "text",
    [
        OSI_TABLE,
        OSI_TABLE.replace("schicht ", " | "),
        OSI_TABLE.replace(" ", "\n").replace("\nLayer", " Layer").replace("Data\nLink", "Data Link"),
    ],
)
def test_number_and_names_from_one_source_are_certain(text):
    answer = format_layers(OSI)
    assert not is_uncertain(answer, text, topics=[OSI])


def test_mixed_up_assignment_is_uncertain():
    right = "- Schicht 6: Darstellungsschicht (Presentation Layer)"
    assert not is_uncertain(right, OSI_TABLE)
    assert is_uncertain("- Schicht 6: Sitzungsschicht (Session Layer)", OSI_TABLE)
    assert is_uncertain("- Schicht 6: Darstellungsschicht (Session Layer)", OSI_TABLE)
    assert is_uncertain(right, "Schicht 6: Darstellungsschicht", "Der Presentation Layer ist englisch.")


def test_phases_of_invented_models_are_checked_too():
    phases = "Phase 1: Laub sammeln\nPhase 2: Höhle bauen\n"
    assert not is_uncertain("Phase 1: Laub sammeln\nPhase 2: Höhle bauen", phases)
    assert is_uncertain("Phase 1: Höhle bauen\nPhase 2: Laub sammeln", phases)


def test_swapped_rows_in_a_source_are_uncertain():
    assert is_uncertain("Das Modell hat 7 Schichten [1].", SWAPPED_TABLE, topics=[OSI])
    assert not is_uncertain("Das Modell hat 7 Schichten [1].", OSI_TABLE, topics=[OSI])


def test_swapped_table_makes_the_whole_answer_uncertain(tutor, fake_ollama):
    add_files(tutor, {"netz.md": f"# OSI-Modell\n\n{SWAPPED_TABLE}\n"})
    fake_ollama.reply = "- **Schicht 6: Sitzungsschicht (Session Layer)** [1]"
    *_, answer = tutor.rag.run(OSI_QUESTION, thorough=True)
    text = "".join(answer.tokens)
    assert answer.check.is_uncertain
    assert "Die Quellen sind hier uneinheitlich" in text and text.endswith(format_layers(OSI))


@pytest.mark.parametrize("thorough", [False, True])
def test_own_lists_of_the_model_are_replaced(tutor, fake_ollama, thorough):
    add_files(tutor, {"netz.md": f"# OSI-Modell\n\n{OSI_TABLE}\n"})
    names = "Sitzungsschicht, Transportschicht und Anwendungsschicht"
    fake_ollama.reply = (
        f"Es hat 7 Schichten [1]. Das sind {names} [1].\n\n**{GENERAL_KNOWLEDGE}:**\n1. {names}"
    )
    *_, answer = tutor.rag.run(OSI_QUESTION, thorough=thorough)
    text = "".join(answer.tokens)
    assert text.startswith(f"Es hat 7 Schichten [1].\n\n**{GENERAL_KNOWLEDGE}:**")
    assert names not in text


@pytest.mark.parametrize("thorough", [False, True])
def test_missing_examples_are_not_mentioned_above_the_list(tutor, fake_ollama, thorough):
    add_files(tutor, {"netz.md": f"# OSI-Modell\n\n{SWAPPED_TABLE}\n"})
    fake_ollama.reply = "Die Quellen nennen keine Beispiele [1]. Der Teil nach den Beispielen fehlt."
    *_, answer = tutor.rag.run(OSI_QUESTION, thorough=thorough)
    text = "".join(answer.tokens)
    assert text.strip().startswith(f"**{GENERAL_KNOWLEDGE}:**") and text.endswith(format_layers(OSI))
    if thorough:
        assert answer.check.is_uncertain


@pytest.mark.parametrize("text", ["Ja.", "Die Quellen enthalten keine Informationen zum ISO/OSI-Modell."])
def test_missing_information_does_not_count_as_found(tutor, text):
    assert check_answer(text, [], tutor.rag.ollama) == (text, CheckResult(0, 0))


def test_general_knowledge_is_not_checked(tutor):
    text = f"**{GENERAL_KNOWLEDGE}:**\n- Schicht 6: Darstellungsschicht (Presentation Layer): JPEG\nDas stimmt immer."
    assert check_answer(text, [], tutor.ollama)[1].total == 0
    assert not check_answer(text, [], tutor.ollama)[1].is_uncertain


def test_only_standard_topics_allow_general_knowledge(tutor, fake_ollama):
    add_files(
        tutor,
        {
            "netz.md": f"# OSI-Modell\n\n{OSI_TABLE}\n",
            "skript.md": NORMAL_FORM_NOTES,
            "igel.md": "# Igel\n\nIgel mögen Laub.\n",
        },
    )
    text = "".join(tutor.rag.ask(OSI_QUESTION).tokens)
    assert text.endswith(format_layers(OSI)) and f"**{GENERAL_KNOWLEDGE}:**" in text
    assert "uneinheitlich" not in text
    "".join(tutor.rag.ask("Wie funktioniert die Normalisierung?").tokens)
    assert NORMAL_FORMS.facts in fake_ollama.chats[-1]["messages"][-1]["content"]
    "".join(tutor.rag.ask("Was mögen Igel?").tokens)
    assert "Gesichertes Standardwissen" not in fake_ollama.chats[-1]["messages"][-1]["content"]
    assert find_topics(COMPARISON) == [NORMAL_FORMS]


def test_found_part_is_answered_and_missing_part_is_named(tutor, fake_ollama):
    add_files(tutor, {"skript.md": NORMAL_FORM_NOTES})
    fake_ollama.subquestions = ["Was ist Normalisierung?", "Was ist Denormalisierung?"]
    found = "Tabellen werden so aufgeteilt, dass keine Redundanz entsteht [1]."
    fake_ollama.reply = NO_ANSWER
    fake_ollama.part_replies = {"Was ist Normalisierung?": found}
    for thorough in (False, True):
        *_, answer = tutor.rag.run(COMPARISON, thorough=thorough)
        text = "".join(answer.tokens)
        assert found in text and MISSING_PART in text and NO_ANSWER not in text


@live
@pytest.mark.parametrize("thorough", [False, True])
@pytest.mark.parametrize("table", [OSI_TABLE, SWAPPED_TABLE, ""])
def test_live_osi_layers_are_right(live_tutor, table, thorough):
    notes = f"# OSI-Modell\n\nDas ISO/OSI-Modell hat 7 Schichten.\n\n{table}\n"
    add_files(live_tutor, {"netz.md": notes})
    *_, answer = live_tutor.rag.run(OSI_QUESTION, thorough=thorough)
    text = "".join(answer.tokens)
    print(text, answer.check)
    sources_part, _, known = text.partition(GENERAL_KNOWLEDGE)
    names = re.findall("|".join(layer.name for layer in OSI.layers), known)
    assert names == [layer.name for layer in OSI.layers]
    assert len(sources_part.split()) < 120
    assert "App" not in sources_part and "Beispiel" not in sources_part
    if thorough:
        assert answer.check.is_uncertain is (table == SWAPPED_TABLE)


@live
@pytest.mark.parametrize("thorough", [False, True])
def test_live_comparison_keeps_the_found_part(live_tutor, thorough):
    add_files(live_tutor, {"skript.md": NORMAL_FORM_NOTES})
    answer = ask(live_tutor, COMPARISON, thorough)
    assert "Redundanz" in answer and "[1]" in answer
    assert "Denormalisierung" in answer
    assert NO_ANSWER not in answer
