"""Small transport contract shared by the two commands."""

from __future__ import annotations

import argparse
from collections.abc import Callable
from typing import Protocol


class RequestError(Exception):
    """A safe diagnostic and optional upstream HTTP status. Never means 'no match'."""

    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


class Client(Protocol):
    @property
    def base_url(self) -> str: ...

    def request(self, method: str, path: str, *, json: dict | None, timeout: float) -> dict: ...


Connect = Callable[[argparse.Namespace, argparse.ArgumentParser], Client]


def text(value: object) -> str:
    """Format third-party metadata for terminals without escape sequences."""
    return " ".join("".join(c for c in str(value or "") if c.isprintable() or c.isspace()).split())
