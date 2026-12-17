"""Alle Stellschrauben an einer Stelle. Werte kommen aus Umgebungsvariablen oder der .env."""

from pathlib import Path
from typing import Literal, get_args

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

RetrievalMode = Literal["dense", "bm25", "hybrid"]
Beruf = Literal["fiae", "fisi", "fitse", "ik", "sk"]
BERUFE: tuple[str, ...] = get_args(Beruf)


ABOUT_TEXT = """Ich bin ein Lerntool für Auszubildende in den Fachinformatiker-Berufen. Ich beantworte Fragen \
auf Basis alter IHK-Prüfungen und Unterrichtsmaterialien und nenne dazu die Quellen.

- **Fragen:** Stell eine Fachfrage und öffne die Quellen, um nachzulesen.
- **Prüfungsmodus:** Zieh eine Aufgabe, beantworte sie und lass deine Antwort einschätzen.
- **Filter:** Grenze die Suche nach Beruf, Prüfungsteil oder Jahr ein.

Ich antworte nur aus den Unterlagen und kann mich irren. Prüfe Wichtiges in den Quellen nach."""


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    ollama_url: str = "http://localhost:11434"
    llm_model: str = "gemma4:12b"
    embed_model: str = "bge-m3"
    llm_num_ctx: int = 8192
    llm_temperature: float = 0.2
    llm_think: bool = False

    qdrant_url: str = "http://localhost:6333"
    qdrant_collection: str = "unterlagen"

    data_dir: Path = Path("data")
    storage_dir: Path = Path("storage")

    chunk_size: int = Field(1500, ge=300)
    chunk_overlap: int = Field(200, ge=0)

    top_k: int = Field(6, ge=1)
    candidates: int = Field(24, ge=1)
    retrieval_mode: RetrievalMode = "hybrid"
    rerank: bool = False
    min_score: float = 0.3

    ocr_language: str = "deu"

    # Antwort auf Fragen wie "Was kannst du?"
    about_text: str = ABOUT_TEXT

    admin_email: str = ""
    rate_limit_per_minute: int = Field(10, ge=1)
    max_waiting_requests: int = Field(8, ge=0)
    cf_access_team_domain: str = ""
    cf_access_aud: str = ""

    @model_validator(mode="after")
    def check_overlap(self) -> "Settings":
        if self.chunk_overlap * 2 > self.chunk_size:
            raise ValueError("CHUNK_OVERLAP darf höchstens halb so groß sein wie CHUNK_SIZE")
        return self

    @model_validator(mode="after")
    def check_access(self) -> "Settings":
        if bool(self.cf_access_team_domain) != bool(self.cf_access_aud):
            raise ValueError("CF_ACCESS_TEAM_DOMAIN und CF_ACCESS_AUD müssen zusammen gesetzt sein")
        return self

    @property
    def state_file(self) -> Path:
        return self.storage_dir / "index_state.json"

    @property
    def ocr_dir(self) -> Path:
        return self.storage_dir / "ocr"
