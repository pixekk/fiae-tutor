import traceback


def describe_safely(error: Exception) -> str:
    """Fehlerart und Codestellen fürs Log, ohne Meldungstext. Der kann Fragen oder Dokumentinhalte enthalten."""
    return f"{type(error).__name__}\n{''.join(traceback.format_tb(error.__traceback__))}"


class RequestCancelled(Exception):
    """Der Browser hat die Verbindung getrennt. Das Ergebnis will niemand mehr."""


class TutorError(Exception):
    """Erwartbarer Fehler mit verständlicher Meldung für CLI und Web-UI.

    code ist maschinenlesbar, das Frontend unterscheidet damit zum Beispiel "Modell offline".
    detail enthält interne Angaben wie Adressen und erscheint nur im CLI, nie in der API.
    retry_after sagt, nach wie vielen Sekunden sich ein neuer Versuch lohnt.
    """

    def __init__(self, message: str, code: str = "error", detail: str = "", retry_after: int | None = None):
        super().__init__(message)
        self.message = message
        self.code = code
        self.detail = detail
        self.retry_after = retry_after
