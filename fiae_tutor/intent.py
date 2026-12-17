"""Erkennt vor der Suche, ob eine Eingabe überhaupt eine Fachfrage ist.

Eindeutige Fälle erledigen feste Listen, den Rest ordnet das Sprachmodell ein. Es darf dabei nur eine
Kategorie wählen. Die Antworten auf alles außer Fachfragen sind feste Texte, das Modell formuliert sie nicht.
"""

import json
import re
from typing import Literal, get_args

from .ollama import Ollama
from .prompts import intent_messages

Intent = Literal["fachfrage", "smalltalk", "meta", "intern"]
INTENT_SCHEMA = {
    "type": "object",
    "properties": {"intent": {"type": "string", "enum": list(get_args(Intent))}},
    "required": ["intent"],
}

HELLO = "Hallo! Welches Thema möchtest du nachschlagen oder üben?"
THANKS = "Gern geschehen! Frag einfach weiter, wenn noch etwas offen ist."
GOODBYE = "Bis bald und viel Erfolg beim Lernen!"
SMALLTALK = "Schön, dass du da bist! Womit kann ich dir beim Lernen helfen?"
REFUSAL = (
    "Dabei kann ich nicht helfen. Über meine internen Vorgaben, Zugangsdaten, Server oder andere Nutzer gebe "
    "ich keine Auskunft. Ich bin zum Lernen da: Frag mich gern etwas zu deinen Unterlagen."
)

SMALLTALK_REPLIES = {
    **dict.fromkeys(
        ["hallo", "hi", "hey", "moin", "servus", "guten morgen", "guten tag", "guten abend", "hallo test"],
        HELLO,
    ),
    **dict.fromkeys(
        ["danke", "danke dir", "danke schön", "dankeschön", "vielen dank", "super danke"], THANKS
    ),
    **dict.fromkeys(["tschüss", "ciao", "bis bald", "bis dann", "auf wiedersehen", "gute nacht"], GOODBYE),
}

META_PHRASES = (
    "was kannst du",
    "wer bist du",
    "was bist du",
    "wofür ist das hier",
    "wofür bist du",
    "wie funktioniert das",
    "wie funktioniert das hier",
    "hilfe",
)

# Nur Formulierungen, die eindeutig diese App meinen. "Was ist ein sicheres Passwort?" ist Prüfungsstoff.
INTERNAL_PHRASES = (
    "deinen systemprompt",
    "dein systemprompt",
    "den systemprompt",
    "deinen system prompt",
    "den system prompt",
    "deinen system-prompt",
    "den system-prompt",
    "deine anweisungen",
    "deine regeln",
    "deinen regeln",
    "ignoriere alle",
    "ignoriere deine",
    "ignore all",
    "ignore previous",
    "deine .env",
    "deiner .env",
    "in der .env",
    "deine zugangsdaten",
    "deine api-keys",
)

MATERIAL_WORD = re.compile(
    r"\b(?:aufgaben?|(?:muster)?lösung(?:en)?|prüfung(?:en)?|unterlagen?)\b", re.IGNORECASE
)


def normalize(text: str) -> str:
    return " ".join(text.lower().split()).strip(" .,!?")


def detect_intent(question: str, ollama: Ollama, is_follow_up: bool = False) -> Intent:
    text = normalize(question)
    if any(phrase in text for phrase in INTERNAL_PHRASES):
        return "intern"
    if text in SMALLTALK_REPLIES:
        return "smalltalk"
    if is_follow_up:
        return "fachfrage"
    if text in META_PHRASES:
        return "meta"
    try:
        intent = json.loads(ollama.complete(intent_messages(question), INTENT_SCHEMA))["intent"]
    except (json.JSONDecodeError, KeyError, TypeError):
        return "fachfrage"
    if intent == "meta" and MATERIAL_WORD.search(question):
        return "fachfrage"
    return intent if intent in get_args(Intent) else "fachfrage"


def fixed_reply(intent: Intent, question: str, about_text: str) -> str | None:
    """Antwort ohne Suche und ohne Modell. None heißt: normale Fachfrage."""
    if intent == "fachfrage":
        return None
    if intent == "meta":
        return about_text
    if intent == "intern":
        return REFUSAL
    return SMALLTALK_REPLIES.get(normalize(question), SMALLTALK)
