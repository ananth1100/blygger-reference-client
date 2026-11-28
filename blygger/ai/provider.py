# blygger/ai/provider.py
"""Pluggable AI provider interface for advisory authoring assistance.

AI is strictly advisory: `draft()` returns suggested content_md for a human to
review. Nothing here publishes. Provenance (Generated) is recorded by the
publish layer only if a human chooses to publish AI-assisted content.
"""
from abc import ABC, abstractmethod


class AIProvider(ABC):
    """A text-drafting backend. Implementations: ClaudeProvider (and future others)."""

    #: stable identifier recorded as Generated.model when AI content is published
    model = "unknown"

    @abstractmethod
    def draft(self, prompt: str, *, system=None, max_tokens: int = 1024) -> str:
        """Return suggested markdown for `prompt`. Advisory only — never publishes."""
        raise NotImplementedError


class FakeProvider(AIProvider):
    """Deterministic provider for tests and offline demos — no network."""

    model = "fake-provider"

    def __init__(self, canned: str = "draft"):
        self.canned = canned
        self.calls = []

    def draft(self, prompt: str, *, system=None, max_tokens: int = 1024) -> str:
        self.calls.append(prompt)
        return self.canned
