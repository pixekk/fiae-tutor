"""Prüft die Antwort des Modells, bevor sie den Server verlässt.

Ein Bild oder Link auf eine fremde Adresse könnte Daten in der URL hinausschmuggeln. Das Frontend stellt
deshalb beides gar nicht erst dar, und hier werden solche Adressen zusätzlich aus dem Text entfernt.
"""

import re
from collections.abc import Iterator

from .intent import REFUSAL
from .prompts import ANSWER_RULES, GRADE_SYSTEM

# Ziel mit Schema (https:, data:), ohne Schema (//host) oder mit Zeichen-Tricks (&#104;ttps:, \/\/host).
EXTERNAL_TARGET = r"\(\s*<?(?:[a-z][a-z0-9+.-]*:(?=\S)|//|&[#a-z]|\\)[^)]*\)?"
MARKDOWN_LINK = re.compile(r"!?\[([^\[\]]*)\]" + EXTERNAL_TARGET, re.IGNORECASE)
LINK_REMAINDER = re.compile(r"\]" + EXTERNAL_TARGET, re.IGNORECASE)
# Adressen in Anführungszeichen oder nach "=" bleiben stehen: Das sind Codebeispiele.
BARE_URL = re.compile(r"""(?<!["'`=])<?https?://[^\s>)\]]+>?""", re.IGNORECASE)
REMOVED = "(Link entfernt)"

# Diese Textenden könnten mit dem nächsten Token noch zu einem Link werden. Sie warten so lange.
UNFINISHED = re.compile(r"!?\[[^\[\]]{0,300}\]?$|!?(?:\[[^\[\]]{0,300})?\]\([^)]{0,500}$|\S+$")

# So viele Zeichen einer Regel müssen wörtlich auftauchen, damit es als Preisgabe gilt.
LEAK_LENGTH = 40


def collapse(text: str) -> str:
    return " ".join(text.lower().split())


def protected_fragments() -> list[str]:
    lines = [collapse(line).removeprefix("- ") for line in (ANSWER_RULES + "\n" + GRADE_SYSTEM).splitlines()]
    return [line[:LEAK_LENGTH] for line in lines if len(line) >= LEAK_LENGTH]


PROTECTED = protected_fragments()


def remove_links(text: str) -> str:
    text = MARKDOWN_LINK.sub(r"\1", text)
    text = LINK_REMAINDER.sub("]", text)
    return BARE_URL.sub(REMOVED, text)


def guard_text(text: str) -> str:
    return REFUSAL if leaks_rules(text) else remove_links(text)


def guard_stream(tokens: Iterator[str]) -> Iterator[str]:
    """Reicht die Antwort fast ohne Verzögerung weiter, aber ohne fremde Links und ohne eigene Regeln."""
    waiting = ""
    sent = ""
    for token in tokens:
        waiting += token
        unfinished = UNFINISHED.search(waiting)
        end = unfinished.start() if unfinished else len(waiting)
        ready, waiting = remove_links(waiting[:end]), waiting[end:]
        if not ready:
            continue
        sent += ready
        if leaks_rules(sent):
            yield f"\n\n{REFUSAL}"
            return
        yield ready
    rest = remove_links(waiting)
    if leaks_rules(sent + rest):
        yield f"\n\n{REFUSAL}"
    elif rest:
        yield rest


def drop_sentence(tokens: Iterator[str], sentence: str) -> Iterator[str]:
    """Lässt einen festen Satz weg, auch wenn er über mehrere Tokens verteilt ankommt."""
    waiting = ""
    for token in tokens:
        waiting = (waiting + token).replace(sentence, "")
        held = next(size for size in range(len(sentence), -1, -1) if waiting.endswith(sentence[:size]))
        ready, waiting = waiting[: len(waiting) - held], waiting[len(waiting) - held :]
        if ready:
            yield ready
    if waiting:
        yield waiting


def leaks_rules(text: str) -> bool:
    collapsed = collapse(text)
    return any(fragment in collapsed for fragment in PROTECTED)
