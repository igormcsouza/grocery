"""OAuth errors."""


class OAuthError(Exception):
    """RFC 6749 style error: `error` is the machine code, `description` is safe English text."""

    def __init__(self, error: str, description: str) -> None:
        super().__init__(error)
        self.error, self.description = error, description


class AlreadyConnected(OAuthError):
    """The household already has its one spending grant."""
