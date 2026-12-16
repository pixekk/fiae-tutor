"""Muster, an denen die Gliederung einer Unterlage erkannt wird."""

import re
from dataclasses import dataclass

TASK = re.compile(
    r"(?P<prefix>(?:(?:muster)?lösung(?:en)?|lösungshinweise?)\s*(?:zu|zur|:|-|–)?\s*)?"
    r"(?:(?P<before>\d{1,2})\.\s*(?:aufgabe|handlungsschritt)|(?:aufgabe|handlungsschritt)\s+(?P<after>\d{1,2}))"
    r"(?P<rest>\s*[:.(–-].{0,90}|\s+(?-i:[A-ZÄÖÜ0-9]).{0,60})?",
    re.IGNORECASE,
)
SOLUTION = re.compile(
    r"(?:musterlösung(?:en)?|lösungen|lösungshinweise?|lösungsvorschl(?:ag|äge))(?:\s.{0,40})?:?",
    re.IGNORECASE,
)
SOLUTION_HEADING = re.compile(r"lösung\b.{0,40}", re.IGNORECASE)
NUMBERED_HEADING = re.compile(r"(\d{1,2}(?:\.\d{1,2}){0,3})\.?\s+[A-ZÄÖÜ].{2,80}")
MARKDOWN_HEADING = re.compile(r"(#{1,6})\s+(.+)")
SUBTASK = re.compile(r"\s*(?:[a-z]{1,2}\)|\d{1,2}\.\d{1,2}\s)")


@dataclass
class TaskHeading:
    number: int
    is_solution: bool
    is_continuation: bool


def parse_task_heading(line: str) -> TaskHeading | None:
    """Erkennt "1. Aufgabe (25 Punkte)", "Aufgabe 3: ..." oder "2. Handlungsschritt".

    Ein Satz wie "Aufgabe 3 baut auf Aufgabe 2 auf." ist keine Überschrift: Nach der Nummer muss
    ein Trennzeichen oder ein großgeschriebener Titel folgen, und ohne Doppelpunkt darf am Ende
    kein Satzzeichen stehen.
    """
    text = line.strip().strip("*").strip()
    match = TASK.fullmatch(text)
    if not match:
        return None
    rest = (match["rest"] or "").strip()
    if not rest.startswith(":") and re.search(r"[a-zäöüß][.,;?!]$", text):
        return None
    return TaskHeading(
        number=int(match["before"] or match["after"]),
        is_solution=bool(match["prefix"]) or "lösung" in rest.lower(),
        is_continuation="fortsetzung" in text.lower(),
    )


def is_task_heading(line: str) -> bool:
    return parse_task_heading(line) is not None


def is_numbered_heading(line: str) -> bool:
    text = line.strip()
    return bool(NUMBERED_HEADING.fullmatch(text)) and text[-1] not in ".,;:!?"


def is_subtask(line: str) -> bool:
    return bool(SUBTASK.match(line))
