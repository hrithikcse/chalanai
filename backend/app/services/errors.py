"""Domain errors with user-friendly messages."""


class ExtractionError(Exception):
    """Raised when a single file cannot be processed. The message is shown to the user."""

    def __init__(self, message: str, code: str = "bad_file") -> None:
        super().__init__(message)
        self.code = code


class MalformedResponseError(Exception):
    """Raised when the AI model returns empty or non-conforming JSON (retried once)."""
