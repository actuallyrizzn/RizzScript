"""Errors that are written to be shown to the user as they are."""

from __future__ import annotations


class UserFacingError(Exception):
    """A failure whose message says what happened and what to do next.

    ``needs_settings`` tells the UI to offer the Settings dialog as the fix.
    """

    def __init__(self, message: str, *, needs_settings: bool = False) -> None:
        super().__init__(message)
        self.needs_settings = needs_settings


class Cancelled(Exception):
    """The user cancelled the operation. Not a failure."""
