# blygger/webmention/receive.py
"""Inbound webmention verification: confirm a source actually references a target.

Pure w.r.t. storage — fetches `source` through the injected transport and checks
whether it references `target`. Persisting the verified mention is the caller's job.
"""
import json


def _references(doc, target, raw):
    """True if the parsed item doc (or raw body) references `target`."""
    def ref_url(ref):
        if ref and ref.get("origin") and ref.get("id"):
            return f"{ref['origin']}items/{ref['id']}.json"
        return None

    for key in ("stub_of", "forked_from"):
        if ref_url(doc.get(key)) == target:
            return True, key
    for t in doc.get("transclusions") or []:
        if t.get("origin") and ref_url({"origin": t["origin"], "id": t["id"]}) == target:
            return True, "transclusion"
    if target in raw:                         # fallback: literal link in content
        return True, "link"
    return False, None


def verify(transport, source, target):
    """Fetch `source`, confirm it references `target`.

    Returns {source, target, verified, kind, error}.
    """
    rec = {"source": source, "target": target, "verified": False,
           "kind": None, "error": None}
    res = transport.get(source)
    if res.status != 200:
        rec["error"] = f"source returned {res.status}"
        return rec
    raw = (res.body or b"").decode("utf-8", "replace")
    try:
        doc = json.loads(raw)
    except Exception:
        doc = {}
    verified, kind = _references(doc, target, raw)
    rec["verified"], rec["kind"] = verified, kind
    if not verified:
        rec["error"] = "source does not reference target"
    return rec
