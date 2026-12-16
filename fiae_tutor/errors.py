import traceback


def describe_safely(error: Exception) -> str:
    """Fehlerart und Codestellen fürs Log, ohne Meldungstext. Der kann Fragen oder Dokumentinhalte enthalten."""
    return f"{type(error).__name__}\n{''.join(traceback.format_tb(error.__traceback__))}"


class TutorError(Exception):
    """Erwartbarer Fehler mit verständlicher Meldung für CLI und Web-UI.

    code ist maschinenlesbar, das Frontend unterscheidet damit zum Beispiel "Modell offline".
    detail enthält interne Angaben wie Adressen und erscheint nur im CLI, nie in der API.
    """

    def __init__(self, message: str, code: str = "error", detail: str = ""):
        super().__init__(message)
        self.message = message
        self.code = code
        self.detail = detail
