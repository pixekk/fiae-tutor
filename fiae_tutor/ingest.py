"""Verbindet Laden, Chunking, Embedding und Speichern zu einem inkrementellen Ingest."""

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import portalocker

from .chunking import chunk_document
from .config import Settings
from .errors import TutorError
from .loaders import SUPPORTED_SUFFIXES, load_document
from .metadata import detect_metadata
from .models import Chunk, Document
from .ollama import Ollama
from .state import FileState, IndexState, hash_file, index_config
from .store import VectorStore
from .topics import tag_tasks


@dataclass
class IngestReport:
    processed: list[str] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    failed: dict[str, str] = field(default_factory=dict)
    untagged: list[str] = field(default_factory=list)


def find_files(data_dir: Path) -> dict[str, Path]:
    if not data_dir.is_dir():
        raise TutorError(f"Ordner {data_dir} nicht gefunden. Lege dort deine Unterlagen ab.")
    files = {}
    for path in sorted(data_dir.rglob("*")):
        relative = path.relative_to(data_dir)
        # "~$..." sind Sperrdateien, die Word neben geöffneten Dokumenten anlegt.
        hidden = any(part.startswith((".", "~$")) for part in relative.parts)
        if path.is_file() and path.suffix.lower() in SUPPORTED_SUFFIXES and not hidden:
            files[relative.as_posix()] = path
    return files


def prepare_file(path: Path, name: str, file_hash: str, settings: Settings) -> tuple[Document, list[Chunk]]:
    """Alles, was ohne GPU geht: Datei lesen, Metadaten erkennen, zerlegen."""
    document = load_document(path, name, file_hash, settings)
    chunks = chunk_document(document, detect_metadata(document), settings.chunk_size, settings.chunk_overlap)
    return document, chunks


def ingest(
    settings: Settings,
    store: VectorStore,
    ollama: Ollama,
    force: bool = False,
    log: Callable[[str], None] = print,
) -> IngestReport:
    """Bringt den Index auf den Stand von data/. Nur ein Lauf gleichzeitig, egal ob CLI oder Web-UI."""
    settings.storage_dir.mkdir(parents=True, exist_ok=True)
    try:
        with portalocker.Lock(settings.storage_dir / "ingest.lock", timeout=0):
            return run_ingest(settings, store, ollama, force, log)
    except portalocker.LockException as error:
        raise TutorError("Es läuft bereits ein Ingest.", code="ingest_running") from error


def run_ingest(
    settings: Settings, store: VectorStore, ollama: Ollama, force: bool, log: Callable[[str], None]
) -> IngestReport:
    files = find_files(settings.data_dir)
    state = IndexState.load(settings.state_file)
    report = IngestReport()

    # Ein leerer Ordner ist fast immer ein falsch eingebundenes Volume und kein Löschwunsch.
    if state.files and not files:
        raise TutorError("data/ ist leer. Der bestehende Index bleibt zur Sicherheit erhalten.")

    # Vektoren verschiedener Modelle oder Chunk-Größen passen nicht zusammen. Dann hilft nur ein
    # Neuaufbau. Dasselbe gilt, wenn das Qdrant-Volume gelöscht wurde, der Hash-Index aber noch da ist.
    is_outdated = state.config != index_config(settings)
    is_lost = bool(state.files) and store.count() == 0
    if force or is_outdated or is_lost:
        # Erst prüfen, ob das Modell antwortet. Sonst wäre der alte Index weg und kein neuer da.
        ollama.embed(["Test"])
        store.reset()
        state = IndexState(index_config(settings))
        state.save(settings.state_file)

    for name in sorted(state.files.keys() - files.keys()):
        store.delete_file(name)
        del state.files[name]
        state.save(settings.state_file)
        report.removed.append(name)
        log(f"entfernt     {name}")

    for name, path in files.items():
        file_hash = hash_file(path)
        if name in state.files and state.files[name].hash == file_hash:
            report.unchanged.append(name)
            continue
        log(f"verarbeite   {name}")
        # Eine defekte Datei soll nicht den ganzen Lauf abbrechen.
        try:
            document, chunks = prepare_file(path, name, file_hash, settings)
            if not chunks:
                raise TutorError("kein Text gefunden")
        except Exception as error:  # noqa: BLE001
            report.failed[name] = str(error)
            log(f"FEHLER       {name}: {error}")
            continue

        try:
            tag_tasks(chunks, ollama)
        except Exception as error:  # noqa: BLE001
            report.untagged.append(name)
            log(f"ohne Themen  {name}: {error}")

        vectors = ollama.embed([chunk.embedding_text() for chunk in chunks])
        # Erst alte Chunks löschen: Die neue Version kann weniger Chunks haben als die alte.
        store.delete_file(name)
        store.add(chunks, vectors)
        # Der Hash wird zuletzt gespeichert. Nach einem Abbruch wird die Datei einfach wiederholt.
        state.files[name] = FileState(file_hash, len(chunks), len(document.pages), document.used_ocr)
        state.save(settings.state_file)
        report.processed.append(name)
        log(f"gespeichert  {name}: {len(chunks)} Chunks{' (OCR)' if document.used_ocr else ''}")
    return report
