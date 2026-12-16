"""Schritt 2 der Pipeline: Text in Chunks zerlegen.

Warum überhaupt zerlegen? Ein Embedding fasst einen Text in EINEM Vektor zusammen. Bei einer ganzen
Prüfung verschwimmen darin alle Themen. Zu kleine Stücke verlieren dagegen ihren Zusammenhang.

Das Vorgehen hat drei Stufen:
1. Abschnitte bilden: Jede Aufgabe und jede Überschrift beginnt einen neuen Abschnitt.
2. Sehr kurze Abschnitte zusammenlegen, damit keine Mini-Chunks entstehen.
3. Zu lange Abschnitte an möglichst guten Stellen teilen, mit Überlappung.

Ein Chunk reicht nie über eine Aufgabengrenze hinaus.
"""

import re
import uuid
from dataclasses import dataclass, field

from .models import Chunk, Document, DocumentMeta
from .structure import (
    MARKDOWN_HEADING,
    SOLUTION,
    SOLUTION_HEADING,
    is_numbered_heading,
    is_subtask,
    parse_task_heading,
)

ID_NAMESPACE = uuid.UUID("6f1f7d0e-5a0c-4b57-9a39-5f0f8f1f2b11")


@dataclass
class Piece:
    """Kleinste Einheit, die nicht weiter geteilt wird: eine Zeile oder ein Satz."""

    text: str
    page: int | None


@dataclass
class Section:
    title: str = ""
    task: int | None = None
    is_solution: bool = False
    pieces: list[Piece] = field(default_factory=list)
    heading_lines: int = 0

    @property
    def length(self) -> int:
        return sum(len(piece.text) for piece in self.pieces)

    @property
    def is_heading_only(self) -> bool:
        return sum(bool(piece.text.strip()) for piece in self.pieces) <= self.heading_lines


def chunk_document(document: Document, meta: DocumentMeta, chunk_size: int, overlap: int) -> list[Chunk]:
    sections = merge_small_sections(split_sections(document), limit=chunk_size // 3)
    chunks: list[Chunk] = []
    for section_index, section in enumerate(sections):
        kind = "loesung" if section.is_solution else meta.kind
        for start, new_from, end in pack(section.pieces, chunk_size, overlap):
            raw = "".join(piece.text for piece in section.pieces[start:end])
            text = raw.strip()
            if not text:
                continue
            leading = len(raw) - len(raw.lstrip())
            overlap_length = sum(len(piece.text) for piece in section.pieces[start:new_from])
            chunks.append(
                Chunk(
                    # Feste ID aus Datei und Position: Erneutes Einlesen überschreibt statt zu verdoppeln.
                    id=str(uuid.uuid5(ID_NAMESPACE, f"{document.file}#{len(chunks)}")),
                    file=document.file,
                    index=len(chunks),
                    section=section_index,
                    text=text,
                    overlap=max(0, overlap_length - leading),
                    page=section.pieces[start].page,
                    page_end=section.pieces[end - 1].page,
                    title=section.title,
                    task=section.task,
                    meta=DocumentMeta(kind, meta.part, meta.year, meta.season, meta.paper),
                )
            )
    return chunks


def split_sections(document: Document) -> list[Section]:
    """Stufe 1: Läuft zeilenweise durch das Dokument und beginnt an jeder Grenze einen neuen Abschnitt."""
    sections = [Section()]
    headings: dict[int, str] = {}
    seen_tasks: set[int] = set()
    task_level = 0
    in_solutions = False
    in_code = False

    for page in document.pages:
        for line in page.text.splitlines():
            current = sections[-1]
            text = line.strip()
            if document.is_markdown and text.startswith("```"):
                in_code = not in_code

            # In Markdown-Codeblöcken ist "# ..." ein Kommentar und keine Überschrift.
            markdown = MARKDOWN_HEADING.fullmatch(text) if document.is_markdown and not in_code else None
            level = len(markdown[1]) if markdown else 0
            label = markdown[2] if markdown else text
            task = None if in_code else parse_task_heading(label)
            new_section = None

            if task and not (task.is_continuation and task.number == current.task):
                # Steht eine Aufgabe nach einer Lösungsüberschrift zum zweiten Mal im Dokument,
                # ist es ihre Lösung. Eine neue Nummer ist dagegen wieder eine Aufgabe.
                is_solution = task.is_solution or (in_solutions and task.number in seen_tasks)
                in_solutions = in_solutions and is_solution
                seen_tasks.add(task.number)
                task_level = level or 6
                new_section = Section(label, task.number, is_solution)
            elif not in_code and (
                SOLUTION.fullmatch(label) or (markdown and SOLUTION_HEADING.fullmatch(label))
            ):
                in_solutions = True
                new_section = Section(label, current.task, is_solution=True)
            elif markdown and (current.task is None or level <= task_level):
                headings = {key: value for key, value in headings.items() if key < level}
                headings[level] = label
                new_section = Section(" > ".join(headings.values()))
            elif not document.is_markdown and current.task is None and is_numbered_heading(text):
                new_section = Section(label)

            if new_section:
                new_section.heading_lines = 1
                sections.append(new_section)
            sections[-1].pieces.extend(split_line(line, page.number))
    return [section for section in sections if section.length]


def split_line(line: str, page: int | None) -> list[Piece]:
    """Teilt lange Zeilen in Sätze. In DOCX und TXT ist oft ein ganzer Absatz eine einzige Zeile."""
    if len(line) <= 200:
        return [Piece(line + "\n", page)]
    sentences = re.split(r"(?<=[.!?;:])\s+", line)
    parts = [part for sentence in sentences for part in re.findall(r".{1,200}(?:\s|$)|.{1,200}", sentence)]
    pieces = [Piece(part.rstrip() + " ", page) for part in parts]
    pieces[-1].text = pieces[-1].text.rstrip() + "\n"
    return pieces


def merge_small_sections(sections: list[Section], limit: int) -> list[Section]:
    """Stufe 2: Legt kurze Nachbarabschnitte zusammen. Aufgaben und Lösungen bleiben immer getrennt."""
    merged: list[Section] = []
    for section in sections:
        previous = merged[-1] if merged else None
        if previous and previous.task is None and not previous.is_solution:
            if previous.is_heading_only:
                section.pieces = previous.pieces + section.pieces
                section.heading_lines += previous.heading_lines
                merged[-1] = section
                continue
            if section.task is None and not section.is_solution and previous.length + section.length <= limit:
                previous.pieces += section.pieces
                continue
        merged.append(section)
    return merged


def pack(pieces: list[Piece], chunk_size: int, overlap: int) -> list[tuple[int, int, int]]:
    """Stufe 3: Füllt Chunks bis chunk_size und liefert je Chunk (Start, erstes neues Stück, Ende).

    Die Überlappung wiederholt das Ende des vorigen Chunks. Ein Gedanke, der genau auf der
    Schnittkante liegt, ist so in mindestens einem Chunk vollständig enthalten.
    """
    spans = []
    start = new_from = 0
    while new_from < len(pieces):
        end, length = start, 0
        while end < len(pieces) and length + len(pieces[end].text) <= chunk_size:
            length += len(pieces[end].text)
            end += 1
        if end < len(pieces):
            end = best_break(pieces, new_from, end, chunk_size)
        spans.append((start, new_from, end))

        start, length = end, 0
        while start > new_from + 1 and length + len(pieces[start - 1].text) <= overlap:
            start -= 1
            length += len(pieces[start].text)
        new_from = end
        if new_from < len(pieces) and length + len(pieces[new_from].text) > chunk_size:
            start = new_from
    return spans


def best_break(pieces: list[Piece], new_from: int, end: int, chunk_size: int) -> int:
    """Sucht rückwärts im letzten Drittel die beste Schnittstelle: Teilaufgabe, Absatz, Satzende."""
    candidates, length = [], 0
    for position in range(end, new_from, -1):
        candidates.append(position)
        length += len(pieces[position - 1].text)
        if length > chunk_size // 3:
            break
    checks = (
        lambda position: is_subtask(pieces[position].text),
        lambda position: not pieces[position - 1].text.strip(),
        lambda position: pieces[position - 1].text.rstrip().endswith((".", "!", "?", ":")),
    )
    for check in checks:
        for position in candidates:
            if check(position):
                return position
    return end


def join_chunks(chunks: list[Chunk]) -> str:
    """Setzt einen Abschnitt wieder zusammen, ohne die Überlappungen doppelt auszugeben."""
    return "\n".join(chunk.text[chunk.overlap :].strip("\n") for chunk in chunks)
