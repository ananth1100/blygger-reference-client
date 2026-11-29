import json, tempfile, unittest
from pathlib import Path
from blygger.transport.base import Response
from blygger.webmention import discover, send, receive


REMOTE = "https://remote.example/blyg/"
ME = "https://me.example/blyg/"
RID = "0123456789abcdefghjkmnpqrs"
MY_ID = "abcdefghjkmnpqrstvwxyz0123"


class FakeTransport:
    """Serves a canned {url: Response} map."""
    def __init__(self, routes):
        self.routes = routes
    def get(self, url, *, etag=None, last_modified=None):
        if url in self.routes:
            return self.routes[url]
        return Response(status=404, body=b"", final_url=url)


def _resp(body, status=200, headers=None):
    if isinstance(body, (dict, list)):
        body = json.dumps(body).encode()
    elif isinstance(body, str):
        body = body.encode()
    return Response(status=status, body=body, final_url="x", headers=headers or {})


class TestDiscover(unittest.TestCase):
    def test_link_header(self):
        t = FakeTransport({REMOTE + "items/" + RID + ".json":
                           _resp("{}", headers={"Link": '<https://remote.example/wm>; rel="webmention"'})})
        ep = discover.find_endpoint(t, REMOTE + "items/" + RID + ".json")
        self.assertEqual(ep, "https://remote.example/wm")

    def test_html_link_tag(self):
        html = '<html><head><link rel="webmention" href="/wm"></head></html>'
        t = FakeTransport({REMOTE + "page": _resp(html)})
        ep = discover.find_endpoint(t, REMOTE + "page")
        self.assertEqual(ep, "https://remote.example/wm")

    def test_blyg_manifest_endpoint(self):
        t = FakeTransport({REMOTE + "blyg.json":
                           _resp({"blyg": "0.3", "webmention": "wm/"})})
        ep = discover.find_blyg_endpoint(t, REMOTE)
        self.assertEqual(ep, REMOTE + "wm/")

    def test_none_when_absent(self):
        t = FakeTransport({REMOTE + "x": _resp("<html></html>")})
        self.assertIsNone(discover.find_endpoint(t, REMOTE + "x"))


class TestOutboundTargets(unittest.TestCase):
    def test_enumerates_stub_fork_and_transclusions(self):
        doc = {
            "stub_of": {"origin": REMOTE, "id": RID},
            "transclusions": [{"id": "z" * 26, "version": 1, "origin": REMOTE}],
        }
        targets = send.outbound_targets(doc)
        self.assertIn((REMOTE, REMOTE + "items/" + RID + ".json"), targets)
        self.assertIn((REMOTE, REMOTE + "items/" + "z" * 26 + ".json"), targets)

    def test_ignores_own_origin_transclusions(self):
        doc = {"transclusions": [{"id": "z" * 26, "version": 1}]}  # no origin = local
        self.assertEqual(send.outbound_targets(doc), [])


class TestSend(unittest.TestCase):
    def test_posts_to_discovered_endpoint(self):
        target_url = REMOTE + "items/" + RID + ".json"
        t = FakeTransport({REMOTE + "blyg.json":
                           _resp({"blyg": "0.3", "webmention": "wm/"})})
        doc = {"stub_of": {"origin": REMOTE, "id": RID}}
        calls = []
        def fake_post(endpoint, source, target):
            calls.append((endpoint, source, target))
            return 202
        results = send.send(t, ME + "items/" + MY_ID + ".json", doc, post=fake_post)
        self.assertEqual(calls, [(REMOTE + "wm/", ME + "items/" + MY_ID + ".json", target_url)])
        self.assertTrue(results[0]["ok"])
        self.assertEqual(results[0]["status"], 202)


class TestReceiveVerify(unittest.TestCase):
    def test_verified_when_source_references_target(self):
        source_url = ME + "items/" + MY_ID + ".json"
        target_url = REMOTE + "items/" + RID + ".json"
        source_doc = {"stub_of": {"origin": REMOTE, "id": RID}}
        t = FakeTransport({source_url: _resp(source_doc)})
        rec = receive.verify(t, source_url, target_url)
        self.assertTrue(rec["verified"])

    def test_rejected_when_no_reference(self):
        source_url = ME + "items/" + MY_ID + ".json"
        target_url = REMOTE + "items/" + RID + ".json"
        t = FakeTransport({source_url: _resp({"content_md": "unrelated"})})
        rec = receive.verify(t, source_url, target_url)
        self.assertFalse(rec["verified"])

    def test_rejected_when_source_unfetchable(self):
        t = FakeTransport({})
        rec = receive.verify(t, ME + "x.json", REMOTE + "y.json")
        self.assertFalse(rec["verified"])


class TestReceiveEndpoint(unittest.TestCase):
    """The live web server CAN receive webmentions (a static host cannot)."""

    def setUp(self):
        import tempfile, threading, functools
        from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
        from pathlib import Path
        from blygger.web.server import WebConfig, make_server

        self._threads = []
        # receiver (the web server under test)
        d = Path(tempfile.mkdtemp())
        self.store_dir = d / "store"
        self.config = WebConfig(store_dir=self.store_dir, site_dir=d / "site",
                                origin="https://me.example/blyg/", archive_dir=d / "arch")
        self.server = make_server(self.config, port=0)
        self.port = self.server.server_address[1]
        t = threading.Thread(target=self.server.serve_forever, daemon=True)
        t.start(); self._threads.append(t)

        # a separate host serving the "source" documents
        self.srcroot = Path(tempfile.mkdtemp())
        (self.srcroot / "items").mkdir(parents=True)
        h = functools.partial(SimpleHTTPRequestHandler, directory=str(self.srcroot))
        self.srcsrv = ThreadingHTTPServer(("127.0.0.1", 0), h)
        self.srcport = self.srcsrv.server_address[1]
        t2 = threading.Thread(target=self.srcsrv.serve_forever, daemon=True)
        t2.start(); self._threads.append(t2)

    def tearDown(self):
        self.server.shutdown(); self.server.server_close()
        self.srcsrv.shutdown(); self.srcsrv.server_close()

    def _write_source(self, name, doc):
        (self.srcroot / "items" / name).write_text(json.dumps(doc), "utf-8")
        return f"http://127.0.0.1:{self.srcport}/items/{name}"

    def _post_wm(self, source, target):
        import urllib.request, urllib.parse, urllib.error
        body = urllib.parse.urlencode({"source": source, "target": target}).encode()
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}/webmention",
                                     data=body, method="POST")
        try:
            with urllib.request.urlopen(req) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code

    def test_accepts_verified_mention(self):
        from blygger.webmention import mentions
        target = "https://me.example/blyg/items/" + MY_ID + ".json"
        source = self._write_source("s.json", {"stub_of": {"origin": "https://me.example/blyg/",
                                                            "id": MY_ID}})
        self.assertEqual(self._post_wm(source, target), 202)
        recs = mentions.load(self.store_dir)
        self.assertEqual(len(recs), 1)
        self.assertTrue(recs[0]["verified"])

    def test_rejects_unreferenced_mention(self):
        target = "https://me.example/blyg/items/" + MY_ID + ".json"
        source = self._write_source("u.json", {"content_md": "unrelated"})
        self.assertEqual(self._post_wm(source, target), 400)

    def test_missing_params_rejected(self):
        self.assertEqual(self._post_wm("", ""), 400)


if __name__ == "__main__":
    unittest.main()
