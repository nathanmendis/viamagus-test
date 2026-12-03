"""Shared exception types."""
from __future__ import annotations


class Unanswerable(Exception):
    """Raised when a question cannot be answered from the provided data."""
