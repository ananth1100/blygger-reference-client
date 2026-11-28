import unittest
from blygger.core.transclude import bake, parse_directive
from blygger.core.errors import PublishError

LOCAL = "7c9wk2mhq0v3xj8tn5rzfd41bg"
REMOTE_ORIGIN = "https://other.example/blyg/"
REMOTE_ID = "1vgtgz0gq5b2c9k7d3m8r4n6xy"


def resolver(id, origin=None, selector=None):
    if origin is None and id == LOCAL:
        return (3, "<p>local</p>")
    if origin == REMOTE_ORIGIN and id == REMOTE_ID:
        body = "<p>remote full</p>" if selector is None else f"<p>{selector}</p>"
        return (5, body)
    raise PublishError(f"unknown {origin}:{id}")


class TestParseDirective(unittest.TestCase):
    def test_local(self):
        self.assertEqual(parse_directive(LOCAL), (None, LOCAL, None))

    def test_cross_origin(self):
        self.assertEqual(parse_directive(REMOTE_ORIGIN + REMOTE_ID),
                         (REMOTE_ORIGIN, REMOTE_ID, None))

    def test_partial_selector(self):
        self.assertEqual(parse_directive(f'{LOCAL}#"a span"'),
                         (None, LOCAL, "a span"))

    def test_cross_origin_partial(self):
        self.assertEqual(
            parse_directive(f'{REMOTE_ORIGIN}{REMOTE_ID}#"pick me"'),
            (REMOTE_ORIGIN, REMOTE_ID, "pick me"))

    def test_malformed_returns_none(self):
        self.assertIsNone(parse_directive("not-an-id"))


class TestBakeL2(unittest.TestCase):
    def test_cross_origin_bakes_with_origin_attr(self):
        html, trans = bake(f"Intro\n\n![[{REMOTE_ORIGIN}{REMOTE_ID}]]\n\nEnd", resolver)
        self.assertIn(f'data-blyg-origin="{REMOTE_ORIGIN}"', html)
        self.assertIn(f'data-blyg-id="{REMOTE_ID}"', html)
        self.assertIn("<p>remote full</p>", html)
        self.assertEqual(trans[0].origin, REMOTE_ORIGIN)
        self.assertEqual(trans[0].version, 5)

    def test_partial_selector_baked(self):
        html, trans = bake(f'![[{REMOTE_ORIGIN}{REMOTE_ID}#"pick me"]]', resolver)
        self.assertIn("<p>pick me</p>", html)
        self.assertEqual(trans[0].selector, "pick me")

    def test_local_still_works(self):
        html, trans = bake(f"![[{LOCAL}]]", resolver)
        self.assertIn("<p>local</p>", html)
        self.assertIsNone(trans[0].origin)
        self.assertEqual(trans[0].version, 3)


if __name__ == "__main__":
    unittest.main()
