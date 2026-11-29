import tempfile, unittest
from datetime import datetime, timezone, timedelta
from pathlib import Path
from blygger.publish.store import Store
from blygger.publish.studio import Studio
from blygger.publish.emit import emit
from blygger.core.serialize import parse_item
from blygger.core.errors import PublishError


class Clock:
    def __init__(self):
        self.t = datetime(2026, 1, 1, tzinfo=timezone.utc)
    def __call__(self):
        self.t += timedelta(minutes=1)
        return self.t


def _studio():
    store = Store(Path(tempfile.mkdtemp()))
    store.set_manifest_meta({"title": "T", "site": "https://me.example/blyg/",
                             "author": {"name": "A"}})
    return store, Studio(store, origin="https://me.example/blyg/",
                         author={"name": "A"}, clock=Clock())


TARGET = {"origin": "https://other.example/blyg/",
          "id": "0123456789abcdefghjkmnpqrs", "version": 3,
          "content_hash": "f" * 64}


class TestStub(unittest.TestCase):
    def test_publish_stub_stores_provenance(self):
        store, studio = _studio()
        sid = studio.publish_stub(TARGET)
        rec = store.get_item(sid)
        self.assertEqual(rec["versions"][-1]["stub_of"], TARGET)

    def test_stub_requires_origin_and_id(self):
        _, studio = _studio()
        with self.assertRaises(PublishError):
            studio.publish_stub({"id": "x"})

    def test_stub_emits_stub_of_in_item_doc(self):
        store, studio = _studio()
        sid = studio.publish_stub(TARGET)
        out = Path(tempfile.mkdtemp())
        emit(store, out, origin="https://me.example/blyg/",
             generator="g", updated="2026-01-01T12:00:00Z")
        item = parse_item(__import__("json").loads(
            (out / "items" / f"{sid}.json").read_text()))
        self.assertEqual(item.stub_of, TARGET)


class TestFork(unittest.TestCase):
    def test_publish_fork_stores_provenance_and_content(self):
        store, studio = _studio()
        fid = studio.publish_fork(TARGET, "my take on this")
        rec = store.get_item(fid)
        self.assertEqual(rec["versions"][-1]["forked_from"], TARGET)
        self.assertEqual(rec["versions"][-1]["content_md"], "my take on this")

    def test_fork_emits_forked_from_in_item_doc(self):
        store, studio = _studio()
        fid = studio.publish_fork(TARGET, "my take")
        out = Path(tempfile.mkdtemp())
        emit(store, out, origin="https://me.example/blyg/",
             generator="g", updated="2026-01-01T12:00:00Z")
        item = parse_item(__import__("json").loads(
            (out / "items" / f"{fid}.json").read_text()))
        self.assertEqual(item.forked_from, TARGET)
        self.assertIn("my take", item.content_html)


class TestManifestWebmention(unittest.TestCase):
    def test_manifest_advertises_webmention_endpoint(self):
        store = Store(Path(tempfile.mkdtemp()))
        store.set_manifest_meta({"title": "T", "site": "https://me.example/blyg/",
                                 "webmention": "https://me.example/wm"})
        Studio(store, origin="https://me.example/blyg/", clock=Clock()) \
            .publish_fragment("x")
        out = Path(tempfile.mkdtemp())
        emit(store, out, origin="https://me.example/blyg/", generator="g",
             updated="2026-01-01T12:00:00Z")
        manifest = __import__("json").loads((out / "blyg.json").read_text())
        self.assertEqual(manifest["webmention"], "https://me.example/wm")

    def test_manifest_omits_webmention_when_unset(self):
        store = Store(Path(tempfile.mkdtemp()))
        store.set_manifest_meta({"title": "T", "site": "https://me.example/blyg/"})
        Studio(store, origin="https://me.example/blyg/", clock=Clock()) \
            .publish_fragment("x")
        out = Path(tempfile.mkdtemp())
        emit(store, out, origin="https://me.example/blyg/", generator="g",
             updated="2026-01-01T12:00:00Z")
        manifest = __import__("json").loads((out / "blyg.json").read_text())
        self.assertNotIn("webmention", manifest)


if __name__ == "__main__":
    unittest.main()
