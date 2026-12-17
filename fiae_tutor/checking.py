"""Modus „Gründlich“: prüft einen Antwortentwurf Aussage für Aussage gegen die Quellen."""

import re
from dataclasses import dataclass

from pydantic import BaseModel, ValidationError

from .assignments import has_uncertain_assignments
from .errors import TutorError
from .knowledge import StandardTopic
from .models import Chunk
from .ollama import Ollama
from .prompts import GENERAL_KNOWLEDGE, MISSING_PART, NO_IMAGES, OWN_EXAMPLE, check_messages

UNSUPPORTED = "*(nicht in den Unterlagen)*"
NO_CLAIM = re.compile(
    r"(?:ja|nein)[.!]?$|die (?:quellen|unterlagen) (?:enthalten|nennen|erwähnen|zeigen) (?:\w+ )?(?:keine?|nichts)\b",
    re.IGNORECASE,
)
FENCE = "```"
DIAGRAM = re.compile(
    r"\s*```\s*(?:mermaid\b|(?:(?:text|txt|ascii|plaintext)\s*)?\n(?=[\s\S]*(?:\+-{2,}|--+>|<--+|[┌└│├]))[\s\S]*)"
)
HEADING = re.compile(r"\s*#{1,6}\s")
CITATION = re.compile(r"\[(\d{1,2})\]")
TABLE_DIVIDER = re.compile(r"\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)*\|?\s*")
LABEL = re.compile(r"\s*(?:#{1,6}\s.*|.*:\**|(?:[-*+]|\d+\.)?\s*\*\*[^*]+\*\*)\s*(?:\[\d{1,2}\]\s*)*")
SENTENCE_END = re.compile(
    r"(?<!\b[A-Za-zÄÖÜäöü])(?<!\d)(?<!\bbzw)(?<!\bvgl)(?<!\bggf)(?<!\binkl)(?<!\bAbs)(?<!\bNr)"
    r"[.!?](?:\s*\[\d{1,2}\])*\s+(?=[A-ZÄÖÜ„\"`*])"
)


class Verdict(BaseModel):
    number: int
    supported: bool


class Verdicts(BaseModel):
    verdicts: list[Verdict]


@dataclass(frozen=True)
class Part:
    text: str
    is_statement: bool
    is_own: bool = False


@dataclass(frozen=True)
class CheckResult:
    supported: int
    total: int
    is_uncertain: bool = False


def check_answer(
    answer: str, sources: list[Chunk], ollama: Ollama, topics: list[StandardTopic] | None = None
) -> tuple[str, CheckResult]:
    parts = split_parts(answer)
    from_sources = "".join(part.text for part in parts if not part.is_own and FENCE not in part.text)
    is_uncertain = has_uncertain_assignments(from_sources, sources, topics or [])
    statements = [part.text.strip() for part in parts if part.is_statement]
    if not statements:
        return answer, CheckResult(0, 0, is_uncertain)
    reply = ollama.complete(check_messages(statements, sources), Verdicts.model_json_schema())
    try:
        verdicts = Verdicts.model_validate_json(reply).verdicts
    except ValidationError:
        raise TutorError(
            "Die Prüfung der Antwort hat nicht geklappt. Versuche es noch einmal.", code="model_error"
        ) from None
    rejected = {verdict.number for verdict in verdicts if not verdict.supported}
    supported = {verdict.number for verdict in verdicts if verdict.supported} - rejected

    checked = []
    number = supported_count = 0
    for part in parts:
        if not part.is_statement:
            checked.append(part.text)
            continue
        number += 1
        is_supported = number in supported and has_valid_citations(part.text, len(sources))
        supported_count += is_supported
        checked.append(part.text if is_supported else mark(part.text))
    return "".join(checked), CheckResult(supported_count, number, is_uncertain)


def has_valid_citations(text: str, source_count: int) -> bool:
    if FENCE in text:
        return True
    return all(1 <= int(number) <= source_count for number in CITATION.findall(text))


def mark(text: str) -> str:
    content = text.rstrip()
    space = text[len(content) :]
    if content.endswith(FENCE):
        return f"{content}\n\n{UNSUPPORTED}{space or '\n'}"
    if content.lstrip().startswith("|") and content.endswith("|"):
        return f"{content[:-1].rstrip()} {UNSUPPORTED} |{space}"
    return f"{content} {UNSUPPORTED}{space}"


def split_parts(answer: str) -> list[Part]:
    return skip_own_content(split_lines(answer))


def skip_own_content(parts: list[Part]) -> list[Part]:
    """Eigene Beispiele und Allgemeinwissen sind gekennzeichnet. Geprüft wird darin nur, was sich auf eine Quelle beruft."""
    checked = []
    is_own = False
    for part in parts:
        if any(label.lower() in part.text.lower() for label in (OWN_EXAMPLE, GENERAL_KNOWLEDGE)):
            is_own = True
        elif HEADING.match(part.text):
            is_own = False
        is_exempt = is_own and (FENCE in part.text or not CITATION.search(part.text))
        checked.append(Part(part.text, part.is_statement and not is_exempt, is_exempt))
    return checked


def split_lines(answer: str) -> list[Part]:
    parts = []
    code = ""
    lines = answer.splitlines(keepends=True)
    for line, following in zip(lines, [*lines[1:], ""], strict=False):
        is_fence = line.strip().startswith(FENCE)
        if code:
            code += line
            if is_fence:
                parts.append(Part(code, is_statement=not DIAGRAM.match(code)))
                code = ""
        elif is_fence:
            code = line
        elif is_table_row(line):
            is_head = bool(TABLE_DIVIDER.fullmatch(line) or TABLE_DIVIDER.fullmatch(following))
            parts.append(Part(line, is_statement=not is_head))
        else:
            parts += split_sentences(line)
    if code:
        parts.append(Part(code, is_statement=not DIAGRAM.match(code)))
    return parts


def is_table_row(line: str) -> bool:
    return line.strip().startswith("|")


def split_sentences(line: str) -> list[Part]:
    if LABEL.fullmatch(line):
        return [Part(line, is_statement=False)]
    ends = [match.end() for match in SENTENCE_END.finditer(line)]
    sentences = [line[start:end] for start, end in zip([0, *ends], [*ends, len(line)], strict=True)]
    return [Part(sentence, is_claim(sentence)) for sentence in sentences if sentence]


def is_claim(sentence: str) -> bool:
    text = sentence.strip()
    if text in (NO_IMAGES, MISSING_PART) or NO_CLAIM.match(text):
        return False
    return bool(re.search(r"[^\W\d_]", text))
