"""Vergibt beim Ingest Themen-Tags pro Aufgabe. Das Modell darf nur aus einer festen Liste wählen."""

import json
from collections import defaultdict

from .chunking import join_chunks
from .models import Chunk
from .ollama import Ollama
from .prompts import topic_messages

TOPICS = {
    "sql": "SQL-Abfragen",
    "datenbank": "Datenmodellierung, ER-Modell, Normalisierung",
    "netzwerk": "Netzwerke, Protokolle, Adressierung",
    "hardware": "Rechner, Komponenten, Speicher, Energiebedarf",
    "administration": "Betriebssysteme, Server, Virtualisierung, Systembetrieb",
    "sicherheit": "IT-Sicherheit, Verschlüsselung, Datensicherung",
    "datenschutz": "Datenschutz, DSGVO",
    "oop": "Klassen, Vererbung, Objektorientierung",
    "algorithmen": "Pseudocode, Programmierlogik, Schreibtischtest",
    "uml": "UML-Diagramme",
    "web": "Webentwicklung, Schnittstellen, Datenformate",
    "testen": "Softwaretests, Qualitätssicherung",
    "planung": "Projektmanagement, Netzplan, Vorgehensmodelle",
    "wirtschaft": "Kalkulation, Angebotsvergleich, Wirtschaftlichkeit",
    "recht": "Verträge, Arbeitsrecht, Ausbildung, Sozialversicherung",
}
MAX_TOPICS = 3
TOPICS_SCHEMA = {
    "type": "object",
    "properties": {
        "topics": {
            "type": "array",
            "items": {"type": "string", "enum": list(TOPICS)},
            "maxItems": MAX_TOPICS,
        }
    },
    "required": ["topics"],
}


def tag_tasks(chunks: list[Chunk], ollama: Ollama) -> None:
    tasks: dict[int, list[Chunk]] = defaultdict(list)
    for chunk in chunks:
        if chunk.task is not None:
            tasks[chunk.section].append(chunk)
    topics = {section: choose_topics(join_chunks(task), ollama) for section, task in tasks.items()}
    for section, task in tasks.items():
        for chunk in task:
            chunk.meta.topics = topics[section]


def choose_topics(task: str, ollama: Ollama) -> list[str]:
    chosen = json.loads(ollama.complete(topic_messages(task, TOPICS), TOPICS_SCHEMA))["topics"]
    return [topic for topic in dict.fromkeys(chosen) if topic in TOPICS][:MAX_TOPICS]
