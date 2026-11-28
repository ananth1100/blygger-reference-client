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


if __name__ == "__main__":
    unittest.main()
