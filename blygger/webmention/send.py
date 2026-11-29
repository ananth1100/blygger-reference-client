# blygger/webmention/send.py
"""Enumerate an item's outbound cross-origin references and notify them."""
import urllib.parse
import urllib.request
from . import discover


def _item_url(origin, item_id):
    return f"{origin}items/{item_id}.json"


def outbound_targets(item_doc):
    """Return a deduped list of (origin, target_url) this item references off-origin."""
    targets = []
    seen = set()

    def add(ref):
        if not ref:
            return
        origin, iid = ref.get("origin"), ref.get("id")
        if not origin or not iid:
            return
        url = _item_url(origin, iid)
        if url not in seen:
            seen.add(url)
            targets.append((origin, url))

    add(item_doc.get("stub_of"))
    add(item_doc.get("forked_from"))
    for t in item_doc.get("transclusions") or []:
        if t.get("origin"):
            add({"origin": t["origin"], "id": t["id"]})
    return targets


def _default_post(endpoint, source, target):
    data = urllib.parse.urlencode({"source": source, "target": target}).encode()
    req = urllib.request.Request(endpoint, data=data, method="POST",
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status
    except urllib.error.HTTPError as e:
        return e.code


def send(transport, source_url, item_doc, post=_default_post):
    """For each outbound target, discover its endpoint and POST source/target.

    Returns a per-target list of result dicts: {target, endpoint, status, ok, error}.
    """
    results = []
    for origin, target_url in outbound_targets(item_doc):
        endpoint = discover.find_blyg_endpoint(transport, origin) \
            or discover.find_endpoint(transport, target_url)
        row = {"target": target_url, "endpoint": endpoint,
               "status": None, "ok": False, "error": None}
        if endpoint is None:
            row["error"] = "no endpoint"
            results.append(row)
            continue
        try:
            status = post(endpoint, source_url, target_url)
            row["status"] = status
            row["ok"] = bool(status) and 200 <= status < 300
        except Exception as e:                       # network failure: report, don't crash
            row["error"] = str(e)
        results.append(row)
    return results
