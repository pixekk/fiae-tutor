"""Erkennt Beruf, Prüfungsteil, Jahr und Art einer Unterlage aus Dateipfad und erster Seite."""

import re
import unicodedata
from functools import lru_cache
from pathlib import PurePosixPath

from .config import BERUFE
from .models import Document, DocumentMeta

PARTS = [
    ("AP1", r"\bAP ?1\b|abschlusspruefung,? teil ?1\b"),
    ("AP2", r"\bAP ?2\b|abschlusspruefung,? teil ?2\b"),
    ("GA1", r"\bGA ?1\b|ganzheitliche aufgabe (?:1|I)\b"),
    ("GA2", r"\bGA ?2\b|ganzheitliche aufgabe (?:2|II)\b"),
    ("ZP", r"\bZP\b|zwischenpruefung"),
]
PAPERS = [
    ("wiso", r"\bwiso\b|wirtschafts-? und sozialkunde"),
    ("algorithmen", r"\balgorithmen\b"),
    ("planung", r"planen eines softwareprodukt"),
]
BERUF_ALIASES = {"itse": "fitse"}
SEASONS = [
    ("Frühjahr", r"fruehjahr"),
    ("Sommer", r"sommer"),
    ("Herbst", r"herbst"),
    ("Winter", r"winter"),
]
SHORT_SEASONS = {"F": "Frühjahr", "S": "Sommer", "H": "Herbst", "W": "Winter"}
UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "Ä": "Ae", "Ö": "Oe", "Ü": "Ue", "ß": "ss"})
TASK_FOLDERS = {"aufgabe", "aufgaben", "loesung", "loesungen"}
TASK_WORDS = TASK_FOLDERS | {"musterloesung", "musterloesungen", "loesungshinweise", "loesungsvorschlag"}


def spell_out_umlauts(text: str) -> str:
    # macOS zerlegt Umlaute in Dateinamen (u + Punkte), NFC setzt sie wieder zusammen.
    return unicodedata.normalize("NFC", text).translate(UMLAUTS)


def find_label(patterns: list[tuple[str, str]], text: str) -> str | None:
    return next((label for label, pattern in patterns if re.search(pattern, text, re.IGNORECASE)), None)


def find_year(text: str) -> int | None:
    match = re.search(r"\b(20[0-3]\d|199\d)\b", text)
    return int(match[1]) if match else None


def find_beruf(text: str) -> str | None:
    match = re.search(rf"\b({'|'.join([*BERUFE, *BERUF_ALIASES])})\b", text, re.IGNORECASE)
    if match is None:
        return None
    name = match[1].lower()
    return BERUF_ALIASES.get(name, name)


@lru_cache(maxsize=10_000)
def pair_key(file: str) -> tuple[str, ...]:
    """Gleich für Aufgaben- und Lösungsdatei einer Prüfung.

    ap1/2023/aufgaben.pdf und ap1/2023/loesungen.pdf ergeben dasselbe, ebenso uml-uebung.pdf und
    uml-uebung-loesung.pdf im selben Ordner oder ein Unterordner loesungen/.
    """
    path = PurePosixPath(spell_out_umlauts(file).lower())
    folders = [folder for folder in path.parent.parts if folder not in TASK_FOLDERS]
    words = [word for word in re.split(r"[-_. ]+", path.stem) if word and word not in TASK_WORDS]
    return (*folders, "/", *words)


def detect_metadata(document: Document) -> DocumentMeta:
    """Der Dateipfad hat Vorrang, die erste Seite füllt nur Lücken.

    Ordner zählen mit: "AP1/2023 Herbst/Aufgaben.pdf" liefert alle Angaben über die Ordnernamen.
    """
    path = PurePosixPath(spell_out_umlauts(document.file))
    path_text = re.sub(r"[_\-./]+", " ", str(path.with_suffix("")))
    first_page = spell_out_umlauts(document.pages[0].text[:1500])
    is_exam_page = re.search(r"(?:abschluss|zwischen)pruefung", first_page, re.IGNORECASE)

    part = find_label(PARTS, path_text)
    season = find_label(SEASONS, path_text)
    year = find_year(path_text)
    paper = find_label(PAPERS, path_text)

    short = re.search(r"\b([FSHW]) ?(\d{2})\b", path_text)
    if short and year is None:
        season, year = SHORT_SEASONS[short[1]], 2000 + int(short[2])

    if is_exam_page:
        part = part or find_label(PARTS, first_page)
        season = season or find_label(SEASONS, first_page)
        year = year or find_year(first_page)
        paper = paper or find_label(PAPERS, first_page)

    file_name = path.stem.lower()
    folder_names = {folder.lower() for folder in path.parent.parts}
    if "loesung" in file_name or folder_names & {"loesung", "loesungen"}:
        kind = "loesung"
    elif part or is_exam_page or re.search(r"pruefung", path_text, re.IGNORECASE):
        kind = "pruefung"
    else:
        kind = "unterricht"
    return DocumentMeta(kind, part, year, season, paper, find_beruf(path_text))
