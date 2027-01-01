"""Errors that mean "can't verify", as opposed to "quality got worse"."""


class SetupError(Exception):
    """The inputs are wrong or inconsistent, so no verdict is possible (exit code 2)."""
