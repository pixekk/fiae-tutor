import pytest

from fiae_tutor.chunking import chunk_document, join_chunks
from fiae_tutor.metadata import detect_metadata
from fiae_tutor.models import Document, DocumentMeta, Page
from fiae_tutor.structure import parse_task_heading


def make_chunks(*pages: str, markdown: bool = False, size: int = 600, overlap: int = 100):
    document = Document(
        "test", [Page(n, text) for n, text in enumerate(pages, start=1)], is_markdown=markdown
    )
    return chunk_document(document, DocumentMeta(), size, overlap)


@pytest.mark.parametrize(
    ("line", "number"),
    [
        ("1. Aufgabe (25 Punkte)", 1),
        ("2. Handlungsschritt (20 Punkte)", 2),
        ("Aufgabe 3: Was ist ein Router?", 3),
        ("Aufgabe 4", 4),
        ("**Aufgabe 5 Datenbanken**", 5),
        ("Aufgabe 3 baut auf Aufgabe 2 auf.", None),
        ("Aufgabe 2 wird dabei vorausgesetzt und", None),
        ("In Aufgabe 2 geht es um Netzwerke", None),
    ],
)
def test_task_headings(line, number):
    heading = parse_task_heading(line)
    assert (heading.number if heading else None) == number


def test_tasks_never_share_a_chunk():
    chunks = make_chunks("1. Aufgabe\nKurzer Text.\n2. Aufgabe\nAnderer Text.")
    assert [(chunk.task, "Anderer" in chunk.text) for chunk in chunks] == [(1, False), (2, True)]


def test_continued_task_keeps_both_pages():
    chunks = make_chunks("1. Aufgabe\nErster Teil.", "1. Aufgabe (Fortsetzung)\nZweiter Teil.")
    assert len(chunks) == 1
    assert (chunks[0].page, chunks[0].page_end) == (1, 2)


def test_long_section_is_split_with_overlap_and_can_be_joined():
    lines = [f"Satz Nummer {number} steht in einer eigenen Zeile." for number in range(60)]
    text = "1. Aufgabe\n" + "\n".join(lines)
    chunks = make_chunks(text)
    assert len(chunks) > 3
    assert all(len(chunk.text) <= 600 for chunk in chunks)
    assert all(chunk.overlap > 0 for chunk in chunks[1:])
    assert chunks[1].text[: chunks[1].overlap].strip() in chunks[0].text
    assert join_chunks(chunks) == text


def test_single_long_paragraph_is_split():
    chunks = make_chunks("Dieser Absatz steht komplett in einer Zeile und hat viele Sätze. " * 40)
    assert len(chunks) > 3
    assert all(len(chunk.text) <= 600 for chunk in chunks)


def test_text_without_spaces_is_split():
    chunks = make_chunks("x" * 5000, size=300, overlap=150)
    assert all(len(chunk.text) <= 300 for chunk in chunks)


def test_solution_section_in_same_document():
    chunks = make_chunks(
        "1. Aufgabe\nFrage eins.\n2. Aufgabe\nFrage zwei.\nLösungen\n1. Aufgabe\nAntwort eins."
    )
    assert [(chunk.task, chunk.meta.kind) for chunk in chunks if "eins" in chunk.text] == [
        (1, "unterricht"),
        (1, "loesung"),
    ]


def test_alternating_tasks_and_solutions():
    text = "## Aufgabe 1\nFrage eins.\n### Lösung\nAntwort eins.\n## Aufgabe 2\nFrage zwei.\n### Lösung\nAntwort zwei."
    assert [(chunk.task, chunk.meta.kind) for chunk in make_chunks(text, markdown=True)] == [
        (1, "unterricht"),
        (1, "loesung"),
        (2, "unterricht"),
        (2, "loesung"),
    ]


def test_markdown_heading_path_and_code_comments():
    text = (
        "# Python\n\n## Schleifen\n"
        + "Eine Schleife wiederholt Anweisungen. " * 8
        + "\n```\n# kein Titel\n```\n"
    )
    chunks = make_chunks(text, markdown=True)
    assert len(chunks) == 1
    assert chunks[0].title == "Python > Schleifen"
    assert "# kein Titel" in chunks[0].text


@pytest.mark.parametrize(
    ("file", "expected"),
    [
        ("AP1/2022 Herbst/Aufgaben.pdf", DocumentMeta("pruefung", "AP1", 2022, "Herbst")),
        ("AP2_W21_Lösung.pdf", DocumentMeta("loesung", "AP2", 2021, "Winter")),
        ("AP2-2020-Sommer-WiSo.pdf", DocumentMeta("pruefung", "AP2", 2020, "Sommer", "wiso")),
        ("Prüfung 2019.pdf", DocumentMeta("pruefung", None, 2019)),
        ("Netzwerke/Subnetting.docx", DocumentMeta("unterricht")),
        ("AP1/2023 Herbst/Aufgaben.pdf", DocumentMeta("pruefung", "AP1", 2023, "Herbst")),
        ("AP1/2023 Frühjahr/Lösungen.pdf", DocumentMeta("loesung", "AP1", 2023, "Frühjahr")),
        ("AP1/2023 Fru\u0308hjahr/Aufgaben.pdf", DocumentMeta("pruefung", "AP1", 2023, "Frühjahr")),
        ("ap1/2023-fruehjahr/aufgaben.pdf", DocumentMeta("pruefung", "AP1", 2023, "Frühjahr")),
        ("ap1/2023-fruehjahr/loesungen.pdf", DocumentMeta("loesung", "AP1", 2023, "Frühjahr")),
        ("ap2/2024-herbst/aufgaben.pdf", DocumentMeta("pruefung", "AP2", 2024, "Herbst")),
        ("ap2/2024-herbst/loesungen.pdf", DocumentMeta("loesung", "AP2", 2024, "Herbst")),
        ("ap2/2024-herbst/loesungen/teil-a.pdf", DocumentMeta("loesung", "AP2", 2024, "Herbst")),
        ("zwischenpruefung/2023-herbst/aufgaben.pdf", DocumentMeta("pruefung", "ZP", 2023, "Herbst")),
        ("zwischenpruefung/2023-herbst/loesung.pdf", DocumentMeta("loesung", "ZP", 2023, "Herbst")),
        ("Zwischenprüfung/2023 Herbst/Aufgaben.pdf", DocumentMeta("pruefung", "ZP", 2023, "Herbst")),
        ("abschlusspruefung-teil-1-2022-sommer.pdf", DocumentMeta("pruefung", "AP1", 2022, "Sommer")),
        ("abschlusspruefung-2019.pdf", DocumentMeta("pruefung", None, 2019)),
        (
            "ap2/2024-sommer/wirtschafts-und-sozialkunde.pdf",
            DocumentMeta("pruefung", "AP2", 2024, "Sommer", "wiso"),
        ),
        ("sql-uebung-grundlagen.pdf", DocumentMeta("unterricht")),
        (
            "fiae/ap1/2023-herbst/aufgaben.pdf",
            DocumentMeta("pruefung", "AP1", 2023, "Herbst", beruf="fiae"),
        ),
        (
            "fisi/ap2/2024-fruehjahr/loesungen.pdf",
            DocumentMeta("loesung", "AP2", 2024, "Frühjahr", beruf="fisi"),
        ),
        (
            "FITSE/zwischenpruefung/2023-herbst/aufgaben.pdf",
            DocumentMeta("pruefung", "ZP", 2023, "Herbst", beruf="fitse"),
        ),
        (
            "ik-ohne-fachqualifikation/ga1/2020-sommer/aufgaben.pdf",
            DocumentMeta("pruefung", "GA1", 2020, "Sommer", beruf="ik"),
        ),
        ("sk/ga2/2020-winter/aufgaben.pdf", DocumentMeta("pruefung", "GA2", 2020, "Winter", beruf="sk")),
        (
            "itse/ga1/2015-sommer/loesungen.pdf",
            DocumentMeta("loesung", "GA1", 2015, "Sommer", beruf="fitse"),
        ),
        ("statistik/risk-analyse.pdf", DocumentMeta("unterricht")),
    ],
)
def test_metadata_from_path(file, expected):
    assert detect_metadata(Document(file, [Page(1, "")])) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Abschlussprüfung Teil 1\nFrühjahr 2024", DocumentMeta("pruefung", "AP1", 2024, "Frühjahr")),
        ("Abschlusspruefung Teil 1\nFruehjahr 2024", DocumentMeta("pruefung", "AP1", 2024, "Frühjahr")),
        ("Zwischenprüfung\nHerbst 2023", DocumentMeta("pruefung", "ZP", 2023, "Herbst")),
    ],
)
def test_metadata_from_first_page(text, expected):
    assert detect_metadata(Document("scan.pdf", [Page(1, text)])) == expected


def test_beruf_is_shown_in_header_and_source():
    text = "2. Aufgabe\nErklären Sie den Unterschied zwischen Router und Switch."
    document = Document("fisi/ap1/2023-herbst/aufgaben.pdf", [Page(1, text)])
    chunk = chunk_document(document, detect_metadata(document), 600, 100)[0]
    assert chunk.embedding_text().startswith("FISI | AP1 | Herbst 2023 | 2. Aufgabe\n")
    assert chunk.source_label() == "fisi/ap1/2023-herbst/aufgaben.pdf, S. 1 (FISI)"


def test_path_wins_over_first_page():
    page = Page(1, "Abschlussprüfung Teil 2\nSommer 2020")
    document = Document("ap1/2023-fruehjahr/aufgaben.pdf", [page])
    assert detect_metadata(document) == DocumentMeta("pruefung", "AP1", 2023, "Frühjahr")
