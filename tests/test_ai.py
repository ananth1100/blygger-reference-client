import io
import json
import unittest
from blygger.ai.provider import AIProvider, FakeProvider
from blygger.ai import claude


class TestProviderABC(unittest.TestCase):
    def test_cannot_instantiate_abstract(self):
        with self.assertRaises(TypeError):
            AIProvider()

    def test_fake_provider_is_deterministic(self):
        p = FakeProvider("canned draft")
        self.assertEqual(p.draft("anything"), "canned draft")
        self.assertEqual(p.calls, ["anything"])


class TestClaudeProvider(unittest.TestCase):
    def _fake_urlopen(self, captured):
        def _open(req, timeout=None):
            captured["url"] = req.full_url
            captured["headers"] = {k.lower(): v for k, v in req.header_items()}
            captured["body"] = json.loads(req.data.decode())
            payload = {"content": [{"type": "text", "text": "drafted content"}]}
            return io.BytesIO(json.dumps(payload).encode())
        return _open

    def test_draft_posts_correct_request(self):
        captured = {}
        p = claude.ClaudeProvider(api_key="sk-test", urlopen=self._fake_urlopen(captured))
        out = p.draft("write a haiku", system="be terse")
        self.assertEqual(out, "drafted content")
        self.assertEqual(captured["url"], "https://api.anthropic.com/v1/messages")
        self.assertEqual(captured["headers"]["x-api-key"], "sk-test")
        self.assertEqual(captured["headers"]["anthropic-version"], "2023-06-01")
        body = captured["body"]
        self.assertEqual(body["model"], "claude-opus-4-8")
        self.assertEqual(body["system"], "be terse")
        self.assertEqual(body["messages"], [{"role": "user", "content": "write a haiku"}])
        # forbidden params must never be sent (they 400 on opus 4.8)
        self.assertNotIn("temperature", body)
        self.assertNotIn("top_p", body)

    def test_requires_api_key(self):
        with self.assertRaises(ValueError):
            claude.ClaudeProvider(api_key=None, env={})


if __name__ == "__main__":
    unittest.main()
