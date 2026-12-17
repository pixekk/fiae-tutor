"""Gesichertes Standardwissen zu wenigen Themen, bei denen eine falsche Zuordnung viel Schaden anrichtet.

Das Modell darf damit die Unterlagen ergänzen oder korrigieren, aber nur deutlich gekennzeichnet.
"""

import re
from dataclasses import dataclass

LIST_QUESTION = re.compile(r"schichten|modell|layers|ebenen|reihenfolge|aufbau", re.IGNORECASE)


@dataclass(frozen=True)
class Layer:
    number: int
    name: str
    english_name: str
    examples: str


@dataclass(frozen=True)
class StandardTopic:
    name: str
    pattern: re.Pattern
    facts: str = ""
    # Nur für Themen mit fester Nummerierung. Diese Listen schreibt nie das Modell, sondern format_layers.
    layers: tuple[Layer, ...] = ()


OSI = StandardTopic(
    "ISO/OSI-Modell",
    re.compile(r"\bosi\b", re.IGNORECASE),
    layers=(
        Layer(7, "Anwendungsschicht", "Application Layer", "HTTP, DNS"),
        Layer(6, "Darstellungsschicht", "Presentation Layer", "Zeichenkodierung UTF-8, Bildformat JPEG"),
        Layer(5, "Sitzungsschicht", "Session Layer", "NetBIOS, RPC"),
        Layer(4, "Transportschicht", "Transport Layer", "TCP, UDP"),
        Layer(3, "Vermittlungsschicht", "Network Layer", "IP, Router"),
        Layer(2, "Sicherungsschicht", "Data Link Layer", "Ethernet mit MAC-Adressen, Switch"),
        Layer(1, "Bitübertragungsschicht", "Physical Layer", "Netzwerkkabel, Hub"),
    ),
)
TCP_IP = StandardTopic(
    "TCP/IP-Modell",
    re.compile(r"\btcp/ip", re.IGNORECASE),
    layers=(
        Layer(4, "Anwendungsschicht", "Application Layer", "HTTP, DNS"),
        Layer(3, "Transportschicht", "Transport Layer", "TCP, UDP"),
        Layer(2, "Internetschicht", "Internet Layer", "IP, ICMP"),
        Layer(1, "Netzzugangsschicht", "Link Layer", "Ethernet, WLAN"),
    ),
)
NORMAL_FORMS = StandardTopic(
    "Normalformen",
    re.compile(r"normalform|normalisier|\b[123]\.?\s?nf\b", re.IGNORECASE),
    """1. Normalform (1NF): Jedes Feld enthält nur einen unteilbaren (atomaren) Wert.
2. Normalform (2NF): 1NF, und jedes Nichtschlüsselattribut hängt vom ganzen Primärschlüssel ab, nicht nur von einem Teil.
3. Normalform (3NF): 2NF, und kein Nichtschlüsselattribut hängt über ein anderes Nichtschlüsselattribut vom Schlüssel ab (keine transitive Abhängigkeit).
Denormalisierung: Redundanz wird bewusst wieder zugelassen, damit häufige Leseabfragen weniger JOINs brauchen. Der Preis sind mehr Speicher und die Gefahr widersprüchlicher Daten beim Ändern.
Einsatz: Normalisieren, wenn Daten oft geändert werden und widerspruchsfrei bleiben müssen. Denormalisieren, wenn vor allem gelesen und ausgewertet wird, zum Beispiel in Berichten oder einem Data Warehouse.""",
)
UML = StandardTopic(
    "UML-Klassendiagramm",
    re.compile(r"\buml\b|klassendiagramm", re.IGNORECASE),
    """Eine Klasse ist ein Kästchen mit Name, Attributen und Methoden. - heißt privat, + öffentlich, # geschützt.
Assoziation: Klassen kennen sich. Aggregation: Teil-Ganzes, das Teil kann allein bestehen. Komposition: Teil-Ganzes, das Teil besteht nicht ohne das Ganze. Vererbung: Die Unterklasse übernimmt Attribute und Methoden der Oberklasse.
Multiplizitäten wie 1, 0..1 oder * stehen an den Enden der Linien.""",
)
JOINS = StandardTopic(
    "SQL-JOINs",
    re.compile(r"\bjoins?\b", re.IGNORECASE),
    """INNER JOIN: nur Zeilen mit passendem Partner in beiden Tabellen.
LEFT JOIN: alle Zeilen der linken Tabelle, ohne Partner mit NULL rechts.
RIGHT JOIN: alle Zeilen der rechten Tabelle, ohne Partner mit NULL links.
FULL JOIN: alle Zeilen beider Tabellen, ohne Partner mit NULL auf der anderen Seite.""",
)
STANDARD_TOPICS = (OSI, TCP_IP, NORMAL_FORMS, UML, JOINS)


def find_topics(*texts: str) -> list[StandardTopic]:
    return [topic for topic in STANDARD_TOPICS if any(topic.pattern.search(text) for text in texts)]


def asks_for_layers(topic: StandardTopic, *texts: str) -> bool:
    return bool(topic.layers) and any(LIST_QUESTION.search(text) for text in texts)


def names_layers(topic: StandardTopic, text: str) -> int:
    return sum(layer.name.lower() in text.lower() for layer in topic.layers)


def format_layers(topic: StandardTopic) -> str:
    lines = [
        f"- **Schicht {layer.number}: {layer.name} ({layer.english_name})**, Beispiele: {layer.examples}"
        for layer in topic.layers
    ]
    return "\n".join([f"{topic.name} von oben nach unten:", "", *lines])
