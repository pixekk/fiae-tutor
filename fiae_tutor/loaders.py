"""Schritt 1 der Pipeline: Dateien einlesen und in Text pro Seite umwandeln."""

import re
import shutil
import subprocess
import unicodedata
from collections import Counter
from pathlib import Path

import docx
import pypdfium2 as pdfium
import xlrd
from docx.table import Table

from .config import Settings
from .errors import TutorError
from .models import Document, Page
from .structure import is_task_heading

SUPPORTED_SUFFIXES = {".pdf", ".docx", ".xls", ".md", ".markdown", ".txt"}

# Weniger Zeichen als hier gelten als "Seite ohne Textlayer", also vermutlich gescannt.
MIN_CHARS_PER_PAGE = 30


def load_document(path: Path, name: str, file_hash: str, settings: Settings) -> Document:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return load_pdf(path, name, file_hash, settings)
    if suffix == ".docx":
        return Document(name, [Page(None, read_docx(path))], is_markdown=True)
    if suffix == ".xls":
        return Document(name, [Page(None, read_xls(path))], is_markdown=True)
    return Document(name, [Page(None, read_text(path))], is_markdown=suffix != ".txt")


def load_pdf(path: Path, name: str, file_hash: str, settings: Settings) -> Document:
    needs_ocr = has_scanned_pages(path)
    source = run_ocr(path, file_hash, settings) if needs_ocr else path
    return Document(name, remove_repeated_lines(read_pdf_pages(source)), used_ocr=needs_ocr)


def has_scanned_pages(path: Path) -> bool:
    """Eine Seite gilt als gescannt, wenn sie etwas anzeigt, aber kaum auslesbaren Text enthält.

    Echte Leerseiten haben gar keine Objekte und lösen deshalb keine OCR aus.
    """
    with pdfium.PdfDocument(path) as pdf:
        return any(
            len(page.get_textpage().get_text_range().strip()) < MIN_CHARS_PER_PAGE
            and next(page.get_objects(), None) is not None
            for page in pdf
        )


def read_pdf_pages(path: Path) -> list[Page]:
    with pdfium.PdfDocument(path) as pdf:
        return [
            Page(number, clean_text(page.get_textpage().get_text_range()))
            for number, page in enumerate(pdf, start=1)
        ]


def run_ocr(path: Path, file_hash: str, settings: Settings) -> Path:
    """Erzeugt eine durchsuchbare Kopie des PDFs. Das Original bleibt unverändert.

    Der Dateiname ist der Hash des Originals. Dieselbe Datei muss so nie zweimal durch die
    langsame OCR, auch nicht, wenn nur die Chunk-Größe geändert wurde.
    """
    target = settings.ocr_dir / f"{file_hash}_{settings.ocr_language.replace('+', '_')}.pdf"
    if target.exists():
        return target
    if shutil.which("ocrmypdf") is None:
        raise TutorError(
            "PDF hat Seiten ohne Text, aber ocrmypdf ist nicht installiert (im Docker-Image enthalten)"
        )

    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(".part.pdf")
    # --skip-text: Seiten, die schon einen Textlayer haben, werden unverändert übernommen.
    command = [
        "ocrmypdf", "--skip-text", "--rotate-pages", "--deskew", "--output-type", "pdf",
        "-l", settings.ocr_language, str(path), str(partial),
    ]  # fmt: skip
    result = subprocess.run(
        command, check=False, capture_output=True, text=True, encoding="utf-8", errors="replace"
    )
    if result.returncode != 0:
        partial.unlink(missing_ok=True)
        raise TutorError(f"OCR fehlgeschlagen: {result.stderr.strip()[-300:]}")
    partial.replace(target)
    return target


def read_docx(path: Path) -> str:
    """Wandelt DOCX in einfaches Markdown um, damit Überschriften als Grenzen erhalten bleiben.

    Seitenzahlen gibt es hier nicht: Word berechnet sie erst beim Anzeigen.
    """
    blocks = []
    for block in docx.Document(str(path)).iter_inner_content():
        if isinstance(block, Table):
            blocks.append(
                "\n".join(" | ".join(cell.text.strip() for cell in row.cells) for row in block.rows)
            )
            continue
        heading = re.fullmatch(r"Heading (\d)", block.style.name)
        blocks.append(f"{'#' * int(heading[1])} {block.text}" if heading else block.text)
    return clean_text("\n\n".join(blocks))


def read_xls(path: Path) -> str:
    with xlrd.open_workbook(path) as workbook:
        blocks = []
        for sheet in workbook.sheets():
            rows = [
                " | ".join(cell_text(cell, workbook.datemode) for cell in row).rstrip(" |")
                for row in sheet.get_rows()
            ]
            if any(rows):
                blocks.append("\n".join([f"## {sheet.name}", *filter(None, rows)]))
    return clean_text("\n\n".join(blocks))


def cell_text(cell: xlrd.sheet.Cell, datemode: int) -> str:
    if cell.ctype == xlrd.XL_CELL_NUMBER:
        return f"{cell.value:.12g}"
    if cell.ctype == xlrd.XL_CELL_DATE:
        return xlrd.xldate_as_datetime(cell.value, datemode).strftime("%d.%m.%Y")
    if cell.ctype == xlrd.XL_CELL_ERROR:
        return xlrd.error_text_from_code[cell.value]
    return " ".join(str(cell.value).split())


def read_text(path: Path) -> str:
    raw = path.read_bytes()
    try:
        return clean_text(raw.decode("utf-8-sig"))
    except UnicodeDecodeError:
        return clean_text(raw.decode("cp1252", errors="replace"))


def clean_text(text: str) -> str:
    text = unicodedata.normalize("NFC", text).replace("\r\n", "\n").replace("\r", "\n")
    # PDFium markiert Trennstriche am Zeilenende mit Sonderzeichen: "Daten￾bank" -> "Datenbank".
    text = re.sub(r"[￾\x02­]\n?", "", text)
    # Normale Silbentrennung zusammenfügen. Nur vor Kleinbuchstaben, sonst ginge "SQL-\nAbfrage" kaputt.
    text = re.sub(r"(?<=[a-zäöüß])-\n(?=(?!und\b|oder\b|bzw\b)[a-zäöüß])", "", text)
    text = text.replace("\x00", "")
    text = re.sub(r"[ \t ]+\n", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text)


def remove_repeated_lines(pages: list[Page]) -> list[Page]:
    """Entfernt Kopf- und Fußzeilen, die sich auf den meisten Seiten wiederholen.

    Sonst stünde in jedem Chunk derselbe Text und würde die Ähnlichkeitssuche verwässern.
    Ziffern werden vereinheitlicht, damit "Seite 1" und "Seite 2" als gleich gelten.
    """
    if len(pages) < 4:
        return pages

    def normalize(line: str) -> str:
        return re.sub(r"\d+", "#", line.strip())

    def edge_lines(page: Page) -> dict[int, str]:
        lines = page.text.splitlines()
        filled = [position for position, line in enumerate(lines) if line.strip()]
        edges = filled[:2] + filled[-2:]
        return {
            position: normalize(lines[position]) for position in edges if not is_task_heading(lines[position])
        }

    counts = Counter(line for page in pages for line in set(edge_lines(page).values()))
    repeated = {line for line, count in counts.items() if count >= 0.6 * len(pages)}

    cleaned = []
    for page in pages:
        dropped = {position for position, line in edge_lines(page).items() if line in repeated}
        kept = [line for position, line in enumerate(page.text.splitlines()) if position not in dropped]
        cleaned.append(Page(page.number, "\n".join(kept)))
    return cleaned
