"""Hash-Index: merkt sich, welche Dateien in welchem Zustand schon verarbeitet sind."""

import hashlib
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .config import Settings

# Erhöhen, wenn sich Parsing oder Chunking so ändert, dass alles neu indiziert werden muss.
PIPELINE_VERSION = 2


@dataclass
class FileState:
    hash: str
    chunks: int
    pages: int
    ocr: bool


@dataclass
class IndexState:
    config: dict = field(default_factory=dict)
    files: dict[str, FileState] = field(default_factory=dict)

    @classmethod
    def load(cls, path: Path) -> "IndexState":
        if not path.exists():
            return cls()
        raw = json.loads(path.read_text(encoding="utf-8"))
        return cls(raw["config"], {name: FileState(**entry) for name, entry in raw["files"].items()})

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        # Erst daneben schreiben, dann umbenennen: Ein Abbruch hinterlässt nie eine halbe Datei.
        partial = path.with_suffix(".part")
        partial.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8")
        partial.replace(path)


def index_config(settings: Settings) -> dict:
    """Einstellungen, die bestimmen, wie der Index aussieht. Ändern sie sich, ist er ungültig."""
    return {
        "pipeline": PIPELINE_VERSION,
        "embed_model": settings.embed_model,
        "chunk_size": settings.chunk_size,
        "chunk_overlap": settings.chunk_overlap,
    }


def hash_file(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()
