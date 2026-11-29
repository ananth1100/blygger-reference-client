# blygger/core/transclude.py
"""Publish-time transclusion resolution and HTML baking (spec 10).

Directive forms (own line):
    ![[<id>]]                              own-origin
    ![[<origin>/<id>]]                     cross-origin (origin ends with '/')
    ![[<id>#"quoted span"]]                partial (text-quote selector)
    ![[<origin>/<id>#"quoted span"]]       cross-origin + partial
"""
import re
from .errors import PublishError
from .markdown import render
from .model import Transclusion

_LINE = re.compile(r"^\s*!\[\[(.+?)\]\]\s*$")
_ID = re.compile(r"^[0-9a-z]{26}$")
_RESERVED = re.compile(r"@v\d+$")


def parse_directive(inner: str):
    """Parse the text between ![[ and ]] into (origin, id, selector).

    Returns None if `inner` is not a well-formed directive body.
    """
    selector = None
    ref = inner.strip()
    if '#"' in ref:
        ref, rest = ref.split('#"', 1)
        if '"' not in rest:
            return None
        selector = rest.rsplit('"', 1)[0]
        ref = ref.strip()
    if _RESERVED.search(ref):
        raise PublishError("reserved version-qualified transclusion ![[id@vN]]")
    if "/" in ref:
        cut = ref.rfind("/")
        origin, tid = ref[:cut + 1], ref[cut + 1:]
    else:
        origin, tid = None, ref
    if not _ID.match(tid):
        return None
    return (origin, tid, selector)


def _attr_escape(s: str) -> str:
    return s.replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;")


def bake(md: str, resolver):
    """Return (content_html, [Transclusion]) resolving directives in order.

    `resolver(id, origin=None, selector=None)` returns (version, html); it may
    raise PublishError for an unresolvable own-origin target.
    """
    lines = md.split("\n")
    out_blocks = []
    transclusions = []
    buffer = []

    def flush():
        if buffer:
            chunk = "\n".join(buffer).strip("\n")
            if chunk.strip():
                out_blocks.append(render(chunk))
            buffer.clear()

    for line in lines:
        m = _LINE.match(line)
        parsed = parse_directive(m.group(1)) if m else None
        if parsed is None:
            buffer.append(line)
            continue
        origin, tid, selector = parsed
        flush()
        version, html = resolver(tid, origin=origin, selector=selector)
        attrs = [f'data-blyg-id="{tid}"', f'data-blyg-version="{version}"']
        if origin is not None:
            attrs.insert(0, f'data-blyg-origin="{origin}"')
        if selector is not None:
            attrs.append(f'data-blyg-selector="{_attr_escape(selector)}"')
        out_blocks.append(
            f'<blockquote class="blyg-transclusion" {" ".join(attrs)}>{html}</blockquote>'
        )
        transclusions.append(
            Transclusion(id=tid, version=version, origin=origin, selector=selector)
        )
    flush()
    return "\n".join(out_blocks), transclusions
