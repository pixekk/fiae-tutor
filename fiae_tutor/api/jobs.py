"""Führt den Ingest im Hintergrund aus, damit die Anfrage sofort zurückkehrt."""

import logging
import threading
from datetime import UTC, datetime

from ..app import Tutor
from ..errors import TutorError, describe_safely
from ..ingest import ingest
from ..turns import FairQueue, QueuedOllama
from .schemas import IngestRun

logger = logging.getLogger(__name__)


class IngestJob:
    def __init__(self, tutor: Tutor, queue: FairQueue):
        self.tutor = tutor
        self.queue = queue
        self.run = IngestRun()
        self.lock = threading.Lock()

    def start(self, force: bool) -> None:
        with self.lock:
            if self.run.running:
                raise TutorError("Es läuft bereits ein Ingest.", code="ingest_running")
            self.run = IngestRun(running=True, started_at=datetime.now(UTC))
        threading.Thread(target=self.work, args=(self.run, force), daemon=True).start()

    def work(self, run: IngestRun, force: bool) -> None:
        def log(message: str) -> None:
            run.message = " ".join(message.split())

        try:
            ollama = QueuedOllama(self.tutor.ollama, self.queue, user="ingest")
            report = ingest(self.tutor.settings, self.tutor.store, ollama, force, log)
            run.processed = len(report.processed)
            run.unchanged = len(report.unchanged)
            run.removed = len(report.removed)
            run.failed = report.failed
        except TutorError as error:
            run.error = error.message
        except Exception as error:  # noqa: BLE001
            logger.error("Ingest abgebrochen: %s", describe_safely(error))
            run.error = "Unerwarteter Fehler. Details stehen im Log des Backends."
        run.finished_at = datetime.now(UTC)
        run.running = False
