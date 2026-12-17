"""Prüft Zuordnungen wie „Schicht 7: Anwendungsschicht (Application Layer)“ ohne Sprachmodell.

Nummer, deutscher und englischer Name müssen in einer einzelnen Quelle beieinanderstehen. Bei Standardthemen
wird zusätzlich mit der festen Liste verglichen, denn auch eine Quelle kann vertauschte Zeilen enthalten.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass

from .knowledge import Layer, StandardTopic
from .models import Chunk

LEVEL = r"(?:schicht|layer|ebene|stufe|phase|level)"
NUMBERED = re.compile(
    rf"(?:[-+]\s+)?(?P<level>{LEVEL}\s+)?(?P<number>\d{{1,2}})\s*(?:[.:)–-]|(?=\())\s*"
    r"(?P<name>[^():|]*?)\s*(?:\((?P<other>[^()]+)\))?\s*(?:[:–,-].*)?",
    re.IGNORECASE,
)
NAME_FIRST = re.compile(
    rf"(?:[-+]\s+)?(?P<name>[^():|]+?)\s*\({LEVEL}\s+(?P<number>\d{{1,2}})\).*", re.IGNORECASE
)
SOURCE_ENTRY = re.compile(rf"\W*(?:{LEVEL}\s+)?(\d{{1,2}})\b\W*(.*)", re.IGNORECASE)
GENERIC = re.compile(rf"(?:s?{LEVEL}(?:en|n|s)?)$")
MARKUP = re.compile(r"[*_`#>]|\[\d{1,2}\]")
NUMBER = re.compile(r"(?<![\d.,])\d{1,2}(?![\d,])")
MAX_NAME_WORDS = 4
RECORD_LINES = 3


@dataclass(frozen=True)
class Assignment:
    number: int
    name: str
    other_name: str = ""
    # Bei „1. Planung“ kann die Nummer auch nur vom Modell gezählt sein.
    is_fixed_number: bool = True


def has_swapped_layers(sources: list[Chunk], topics: Sequence[StandardTopic]) -> bool:
    references = [topic.layers for topic in topics if topic.layers]
    return any(is_swapped(source, references) for source in sources)


def has_uncertain_assignments(text: str, sources: list[Chunk], topics: Sequence[StandardTopic] = ()) -> bool:
    assignments = find_assignments(text)
    records = [record for source in sources for record in split_records(source.text)]
    references = [topic.layers for topic in topics if topic.layers]
    return any(
        not is_supported(assignment, records) or contradicts(assignment, references)
        for assignment in assignments
    ) or has_swapped_layers(sources, topics)


def find_assignments(text: str) -> list[Assignment]:
    lines = [MARKUP.sub("", line).strip() for line in text.splitlines()]
    found = []
    has_english_column = False
    for line in lines:
        if line.startswith("|"):
            cells = [cell.strip() for cell in line.strip("|").split("|")]
            if any("engl" in cell.lower() for cell in cells):
                has_english_column = True
            found += from_cells(cells, has_english_column)
            continue
        match = NAME_FIRST.fullmatch(line) or NUMBERED.fullmatch(line)
        if not match:
            continue
        parts = match.groupdict()
        name, other = parts["name"], parts.get("other") or ""
        if not name:
            name, other = other, ""
        if name and is_name(name):
            is_fixed = match.re is NAME_FIRST or bool(parts["level"])
            found.append(Assignment(int(parts["number"]), name, other if is_name(other) else "", is_fixed))
    return found


def from_cells(cells: list[str], has_english_column: bool) -> list[Assignment]:
    number = re.fullmatch(rf"(?:{LEVEL}\s+)?(\d{{1,2}})\.?", cells[0], re.IGNORECASE)
    if not number or len(cells) < 2 or not is_name(cells[1]):
        return []
    name, _, other = cells[1].partition("(")
    if not other and has_english_column and len(cells) > 2:
        other = cells[2]
    return [Assignment(int(number[1]), name.strip(), other.rstrip(") "))]


def is_name(text: str) -> bool:
    return len(text.split()) <= MAX_NAME_WORDS and not text.endswith((".", "!", "?"))


def split_records(text: str) -> list[str]:
    """Jede Zeile mit Nummer bildet mit den nummernlosen Zeilen danach einen Eintrag, wie Zellen aus einem PDF."""
    lines = [line for line in text.splitlines() if line.strip()]
    records = []
    for start, line in enumerate(lines):
        record = [line]
        if NUMBER.search(line):
            for following in lines[start + 1 : start + RECORD_LINES]:
                if NUMBER.search(following):
                    break
                record.append(following)
        records.append(" ".join(record))
    return records


def is_supported(assignment: Assignment, records: list[str]) -> bool:
    if not assignment.is_fixed_number and not assignment.other_name:
        return True
    named = [
        record
        for record in records
        if contains(record, assignment.name) and contains(record, assignment.other_name)
    ]
    numbered = [record for record in named if NUMBER.search(record)]
    if any(assignment.number in numbers_in(record) for record in numbered):
        return True
    return bool(named) and not numbered and not assignment.is_fixed_number


def numbers_in(text: str) -> set[int]:
    return {int(number) for number in NUMBER.findall(text)}


def contains(record: str, name: str) -> bool:
    words = split_words(record)
    return all(any(word.startswith(core) for word in words) for core in split_words(name))


def split_words(text: str) -> list[str]:
    """Ohne Endungen wie „-schicht“, damit „Anwendung“ und „Anwendungsschicht“ zusammenpassen."""
    cores = (GENERIC.sub("", word) for word in re.findall(r"[^\W\d_]+", text.lower()))
    return [core for core in cores if core]


def contradicts(assignment: Assignment, references: list[tuple[Layer, ...]]) -> bool:
    layers = [layer for reference in references for layer in reference]
    known = [
        layer
        for layer in layers
        if split_words(assignment.name) in (split_words(layer.name), split_words(layer.english_name))
    ]
    other = split_words(assignment.other_name)
    is_layer_name = other in [split_words(layer.english_name) for layer in layers]
    return bool(known) and not any(
        layer.number == assignment.number and (not is_layer_name or other == split_words(layer.english_name))
        for layer in known
    )


def is_swapped(source: Chunk, references: list[tuple[Layer, ...]]) -> bool:
    """Mindestens zwei Zeilen der Quelle ordnen einen bekannten Namen einer anderen Nummer zu."""
    for layers in references:
        wrong = right = 0
        for line in source.text.splitlines():
            match = SOURCE_ENTRY.fullmatch(line.strip())
            if not match:
                continue
            start = " ".join(split_words(match[2])[:1])
            for layer in layers:
                if start == " ".join(split_words(layer.name)):
                    is_right = layer.number == int(match[1])
                    right += is_right
                    wrong += not is_right
        if wrong >= 2 and right + wrong >= 3:
            return True
    return False
