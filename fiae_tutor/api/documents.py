"""Liefert Originaldateien aus data/ aus. Alles außerhalb des Ordners gilt als nicht vorhanden."""

from pathlib import Path, PurePosixPath, PureWindowsPath

MEDIA_TYPES = {
    ".pdf": "application/pdf",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xls": "application/vnd.ms-excel",
}
HEADERS = {
    "X-Robots-Tag": "noindex",
    "X-Content-Type-Options": "nosniff",
    "Cache-Control": "private, no-cache",
    "Accept-Ranges": "none",
}


def find_document(data_dir: Path, name: str) -> Path | None:
    if PurePosixPath(name).is_absolute() or PureWindowsPath(name).anchor or "\0" in name:
        return None
    if any(part.startswith(".") for part in PureWindowsPath(name).parts):
        return None
    root = data_dir.resolve()
    path = (root / name).resolve()
    is_allowed = path.is_relative_to(root) and path.suffix.lower() in MEDIA_TYPES
    return path if is_allowed and path.is_file() else None
