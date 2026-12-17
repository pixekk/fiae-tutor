"""Stichwortsuche mit BM25, selbst gebaut.

BM25 ergänzt die Vektorsuche: Embeddings finden sinngemäß Passendes, BM25 findet exakte Begriffe
wie "RAID 5", "IPv6" oder "3NF", die in einem Embedding leicht untergehen.
"""

import math
import re
import threading
from collections import Counter, defaultdict
from functools import lru_cache

import snowballstemmer

STOPWORDS = set(
    "aber alle als also am an auch auf aus bei bin bis bitte da damit dann das dass dem den der des die dies diese "
    "dieser dieses doch du durch ein eine einem einen einer eines er es für gibt habt hast hat haben ich ihr im in ist ja "
    "kann können man mein mir mit nach nicht noch nur ob oder sein sich sie sind so über um und uns unter vom von "
    "vor war warum was welche welcher welches wenn wer werden wie wieso wir wird wo zu zum zur zwischen".split()
)

TERM_QUESTION_WORDS = 3

stemmer = snowballstemmer.stemmer("german")
stemmer_lock = threading.Lock()


@lru_cache(maxsize=200_000)
def stem(word: str) -> str:
    """Der Stemmer ist langsam und nicht für mehrere Threads gedacht. Dieselben Wörter kommen aber ständig vor."""
    with stemmer_lock:
        return stemmer.stemWord(word)


def tokenize(text: str) -> list[str]:
    """Kleinschreiben, Füllwörter entfernen, auf den Wortstamm kürzen ("Datenbanken" -> "datenbank")."""
    words = re.findall(r"\w+(?:[+#]+)?", text.lower())
    return [stem(word) for word in words if word not in STOPWORDS]


def is_term_question(text: str) -> bool:
    return 0 < len(tokenize(text)) <= TERM_QUESTION_WORDS


class BM25:
    """Bewertet Dokumente nach drei Ideen:

    - Seltene Wörter zählen mehr als häufige (IDF).
    - Mehrfaches Vorkommen hilft, aber mit abnehmendem Nutzen (K1).
    - Lange Dokumente bekommen keinen Bonus nur wegen ihrer Länge (B).
    """

    K1 = 1.5
    B = 0.75

    def __init__(self, texts: list[str]):
        self.postings: dict[str, dict[int, int]] = defaultdict(dict)
        self.lengths = []
        for index, text in enumerate(texts):
            counts = Counter(tokenize(text))
            self.lengths.append(counts.total())
            for token, count in counts.items():
                self.postings[token][index] = count
        self.average_length = sum(self.lengths) / len(self.lengths) if any(self.lengths) else 1

    def search(self, query: str) -> list[tuple[int, float]]:
        """Liefert (Dokumentnummer, Punktzahl), beste zuerst. Ohne gemeinsames Wort kein Treffer."""
        scores: dict[int, float] = defaultdict(float)
        for token in set(tokenize(query)):
            documents = self.postings.get(token, {})
            idf = math.log(1 + (len(self.lengths) - len(documents) + 0.5) / (len(documents) + 0.5))
            for index, count in documents.items():
                length_factor = 1 - self.B + self.B * self.lengths[index] / self.average_length
                scores[index] += idf * count * (self.K1 + 1) / (count + self.K1 * length_factor)
        return sorted(scores.items(), key=lambda item: (-item[1], item[0]))
