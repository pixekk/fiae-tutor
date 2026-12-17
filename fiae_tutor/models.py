"""Datenstrukturen, die durch die Pipeline wandern: Datei -> Document -> Chunk -> Hit."""

from dataclasses import asdict, dataclass, field


@dataclass
class Page:
    number: int | None
    text: str


@dataclass
class Document:
    file: str
    pages: list[Page]
    is_markdown: bool = False
    used_ocr: bool = False


@dataclass
class DocumentMeta:
    kind: str = "unterricht"
    part: str | None = None
    year: int | None = None
    season: str | None = None
    paper: str | None = None
    beruf: str | None = None
    topics: list[str] = field(default_factory=list)

    def label(self) -> str:
        season_year = " ".join(str(value) for value in (self.season, self.year) if value)
        kind = "Lösung" if self.kind == "loesung" else None
        return " | ".join(value for value in (self.beruf_label(), self.part, season_year, kind) if value)

    def beruf_label(self) -> str | None:
        return self.beruf.upper() if self.beruf else None


@dataclass
class Chunk:
    id: str
    file: str
    index: int
    section: int
    text: str
    overlap: int
    page: int | None
    page_end: int | None
    title: str
    task: int | None
    meta: DocumentMeta

    def embedding_text(self) -> str:
        """Text, der eingebettet wird: Inhalt plus kurze Kopfzeile.

        Ein Chunk aus der Mitte einer Aufgabe verrät allein oft nicht, worum es geht.
        Die Kopfzeile gibt dem Embedding und BM25 diesen Zusammenhang zurück.
        """
        header = " | ".join(value for value in (self.meta.label(), self.title) if value)
        return f"{header}\n{self.text}" if header else self.text

    def source_label(self) -> str:
        beruf = f" ({self.meta.beruf_label()})" if self.meta.beruf else ""
        if self.page is None:
            return f"{self.file}{beruf}"
        if self.page_end != self.page:
            return f"{self.file}, S. {self.page}–{self.page_end}{beruf}"
        return f"{self.file}, S. {self.page}{beruf}"

    def to_payload(self) -> dict:
        payload = asdict(self)
        return {**payload.pop("meta"), **payload}

    @classmethod
    def from_payload(cls, payload: dict) -> "Chunk":
        meta_fields = DocumentMeta.__dataclass_fields__
        meta = DocumentMeta(**{key: payload[key] for key in meta_fields})
        return cls(meta=meta, **{key: value for key, value in payload.items() if key not in meta_fields})


# WiSo ist in den Metadaten ein Heft (paper) innerhalb einer Prüfung. Auswählen lässt es sich wie ein Teil.
WISO_PART = "WiSo"


@dataclass
class Filters:
    part: str | None = None
    year: int | None = None
    kind: str | None = None
    beruf: str | None = None
    topic: str | None = None

    def active(self) -> dict:
        is_wiso = self.part is not None and self.part.lower() == WISO_PART.lower()
        conditions = {
            "part": None if is_wiso else self.part,
            "paper": "wiso" if is_wiso else None,
            "year": self.year,
            "kind": self.kind,
            "beruf": self.beruf,
            "topics": self.topic,
        }
        return {key: value for key, value in conditions.items() if value is not None}

    def matches(self, chunk: Chunk) -> bool:
        conditions = self.active()
        topic = conditions.pop("topics", None)
        return (topic is None or topic in chunk.meta.topics) and all(
            getattr(chunk.meta, key) == value for key, value in conditions.items()
        )


@dataclass
class Hit:
    chunk: Chunk
    score: float


@dataclass
class SearchResult:
    hits: list[Hit] = field(default_factory=list)
    best_similarity: float | None = None
    best_keyword_score: float | None = None
