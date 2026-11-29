import json, tempfile, unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from blygger.publish.store import Store
from blygger.publish.studio import Studio
from blygger.publish.emit import emit
from blygger.core.serialize import parse_item
from blygger.ai.provider import FakeProvider


class Clock:
    def __init__(self):
        self.t = datetime(2026, 1, 1, tzinfo=timezone.utc)
    def __call__(self):
        self.t += timedelta(minutes=1)
        return self.t


def _studio(ai=None):
    store = Store(Path(tempfile.mkdtemp()))
    store.set_manifest_meta({"title": "T", "site": "https://me.example/blyg/"})
    return store, Studio(store, origin="https://me.example/blyg/", clock=Clock(), ai=ai)


class TestAiDraft(unittest.TestCase):
    def test_ai_draft_is_advisory_only(self):
        ai = FakeProvider("## Suggested title\n\nbody")
        store, studio = _studio(ai=ai)
        suggestion = studio.ai_draft("write about turbofans")
        self.assertEqual(suggestion, "## Suggested title\n\nbody")
        # advisory: nothing was published
        self.assertEqual(store.all_item_ids(), [])
        self.assertEqual(ai.calls, ["write about turbofans"])

    def test_ai_draft_without_provider_raises(self):
        _, studio = _studio(ai=None)
        with self.assertRaises(Exception):
            studio.ai_draft("x")


class TestGeneratedProvenance(unittest.TestCase):
    def test_publish_records_and_emits_generated(self):
        ai = FakeProvider("drafted body")
        store, studio = _studio(ai=ai)
        draft = studio.ai_draft("prompt")
        # a human reviews `draft`, then chooses to publish it
        iid = studio.publish_fragment(draft, generated={"sources": [], "model": ai.model})
        out = Path(tempfile.mkdtemp())
        emit(store, out, origin="https://me.example/blyg/", generator="g",
             updated="2026-01-01T12:00:00Z")
        item = parse_item(json.loads((out / "items" / f"{iid}.json").read_text()))
        self.assertIsNotNone(item.generated)
        self.assertEqual(item.generated["model"], "fake-provider")
        self.assertIn("at", item.generated)  # stamped at publish time

    def test_normal_publish_has_no_generated(self):
        store, studio = _studio()
        iid = studio.publish_fragment("hand-written")
        out = Path(tempfile.mkdtemp())
        emit(store, out, origin="https://me.example/blyg/", generator="g",
             updated="2026-01-01T12:00:00Z")
        item = parse_item(json.loads((out / "items" / f"{iid}.json").read_text()))
        self.assertIsNone(item.generated)


if __name__ == "__main__":
    unittest.main()
