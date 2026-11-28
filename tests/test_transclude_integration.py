import tempfile, unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from blygger.publish.store import Store
from blygger.publish.studio import Studio
from blygger.publish.emit import emit
from blygger.transport.fs import FsTransport


class Clock:
    def __init__(self):
        self.t = datetime(2026, 1, 1, tzinfo=timezone.utc)
    def __call__(self):
        self.t += timedelta(minutes=1)
        return self.t


REMOTE = "https://remote.example/blyg/"


def _build_remote():
    """Emit a remote blyg containing one fragment; return (out_dir, item_id)."""
    store = Store(Path(tempfile.mkdtemp()))
    store.set_manifest_meta({"title": "R", "site": REMOTE, "author": {"name": "R"}})
    studio = Studio(store, origin=REMOTE, author={"name": "R"}, clock=Clock())
    rid = studio.publish_fragment("remote wisdom worth quoting")
    out = Path(tempfile.mkdtemp())
    emit(store, out, origin=REMOTE, generator="g", updated="2026-01-01T12:00:00Z")
    return out, rid


class TestCrossOriginTransclusion(unittest.TestCase):
    def test_bakes_remote_content_with_transport(self):
        remote_out, rid = _build_remote()
        transport = FsTransport(REMOTE, remote_out)

        store = Store(Path(tempfile.mkdtemp()))
        store.set_manifest_meta({"title": "L", "site": "https://me.example/blyg/"})
        studio = Studio(store, origin="https://me.example/blyg/",
                        clock=Clock(), transport=transport)
        tid = studio.publish_thread(f"Look:\n\n![[{REMOTE}{rid}]]\n\ndone")

        latest = store.get_item(tid)["versions"][-1]
        self.assertIn("remote wisdom worth quoting", latest["content_html"])
        self.assertIn(f'data-blyg-origin="{REMOTE}"', latest["content_html"])
        self.assertEqual(latest["transclusions"][0]["origin"], REMOTE)
        self.assertEqual(latest["transclusions"][0]["version"], 1)

    def test_partial_selector_across_origin(self):
        remote_out, rid = _build_remote()
        transport = FsTransport(REMOTE, remote_out)
        store = Store(Path(tempfile.mkdtemp()))
        store.set_manifest_meta({"title": "L", "site": "https://me.example/blyg/"})
        studio = Studio(store, origin="https://me.example/blyg/",
                        clock=Clock(), transport=transport)
        tid = studio.publish_thread(f'![[{REMOTE}{rid}#"worth quoting"]]')
        latest = store.get_item(tid)["versions"][-1]
        self.assertIn("worth quoting", latest["content_html"])
        self.assertEqual(latest["transclusions"][0]["selector"], "worth quoting")

    def test_degrades_to_placeholder_without_transport(self):
        store = Store(Path(tempfile.mkdtemp()))
        store.set_manifest_meta({"title": "L", "site": "https://me.example/blyg/"})
        studio = Studio(store, origin="https://me.example/blyg/", clock=Clock())
        rid = "0123456789abcdefghjkmnpqrs"
        tid = studio.publish_thread(f"![[{REMOTE}{rid}]]")
        latest = store.get_item(tid)["versions"][-1]
        self.assertIn("blyg-transclusion-link", latest["content_html"])
        self.assertIn(REMOTE, latest["content_html"])


if __name__ == "__main__":
    unittest.main()
