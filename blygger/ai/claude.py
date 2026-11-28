# blygger/ai/claude.py
"""Anthropic Claude provider via stdlib urllib (zero-dependency constraint).

The project forbids runtime dependencies, so this calls the Messages API over
raw HTTP instead of the `anthropic` SDK. Default model is claude-opus-4-8. Note:
temperature / top_p / top_k / budget_tokens are intentionally never sent — they
return 400 on Opus 4.8.
"""
import json
import os
import urllib.request

from .provider import AIProvider

_ENDPOINT = "https://api.anthropic.com/v1/messages"
_API_VERSION = "2023-06-01"
_DEFAULT_MODEL = "claude-opus-4-8"


class ClaudeProvider(AIProvider):
    def __init__(self, api_key=None, *, model=_DEFAULT_MODEL, env=None,
                 urlopen=urllib.request.urlopen):
        env = os.environ if env is None else env
        self.api_key = api_key or env.get("ANTHROPIC_API_KEY")
        if not self.api_key:
            raise ValueError("no API key: pass api_key= or set ANTHROPIC_API_KEY")
        self.model = model
        self._urlopen = urlopen

    def draft(self, prompt: str, *, system=None, max_tokens: int = 1024) -> str:
        body = {
            "model": self.model,
            "max_tokens": max_tokens,
            "messages": [{"role": "user", "content": prompt}],
        }
        if system is not None:
            body["system"] = system
        req = urllib.request.Request(
            _ENDPOINT, data=json.dumps(body).encode(), method="POST",
            headers={
                "x-api-key": self.api_key,
                "anthropic-version": _API_VERSION,
                "content-type": "application/json",
            },
        )
        with self._urlopen(req, timeout=60) as resp:
            doc = json.loads(resp.read().decode())
        return "".join(
            block.get("text", "")
            for block in doc.get("content", [])
            if block.get("type") == "text"
        )
