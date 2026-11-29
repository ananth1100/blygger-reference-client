# blygger/webmention/discover.py
"""Webmention endpoint discovery (W3C Webmention + blyg manifest native)."""
import json
import re
from urllib.parse import urljoin

_LINK_HEADER = re.compile(r'<([^>]+)>\s*;\s*rel="?[^"]*\bwebmention\b', re.I)
_HTML_TAG = re.compile(
    r'<(?:link|a)\b[^>]*\brel=["\']?[^"\'>]*\bwebmention\b[^>]*>', re.I)
_HREF = re.compile(r'href=["\']([^"\']+)["\']', re.I)


def find_endpoint(transport, url):
    """Discover a webmention endpoint for `url`: Link header first, then HTML body.

    Returns an absolute endpoint URL, or None.
    """
    res = transport.get(url)
    if res.status != 200:
        return None
    link = res.headers.get("Link") or res.headers.get("link")
    if link:
        m = _LINK_HEADER.search(link)
        if m:
            return urljoin(url, m.group(1).strip())
    body = res.body or b""
    if b"<link" in body.lower() or b"<a " in body.lower():
        tag = _HTML_TAG.search(body.decode("utf-8", "replace"))
        if tag:
            href = _HREF.search(tag.group(0))
            if href:
                return urljoin(url, href.group(1).strip())
    return None


def find_blyg_endpoint(transport, origin):
    """Read a blyg manifest's `webmention` field, resolved against the origin."""
    res = transport.get(origin + "blyg.json")
    if res.status != 200:
        return None
    try:
        manifest = json.loads(res.body.decode("utf-8"))
    except Exception:
        return None
    wm = manifest.get("webmention")
    if not wm:
        return None
    return urljoin(origin, wm)
