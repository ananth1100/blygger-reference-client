# blygger/publish/studio.py
"""High-level publish operations on the private store (spec 5-10)."""
import json
from datetime import datetime, timezone
from ..core import ids, hashing, timefmt
from ..core.errors import PublishError
from ..core.transclude import bake
from ..core.markdown import render


def _now_utc():
    return datetime.now(timezone.utc)


def _select(content_md, selector):
    """Return rendered HTML for a text-quote selector, or raise if absent."""
    if selector not in content_md:
        raise PublishError(f"selector {selector!r} not found in target")
    return render(selector)


def _trans_dict(t):
    d = {"id": t.id, "version": t.version}
    if t.origin is not None:
        d["origin"] = t.origin
    if t.selector is not None:
        d["selector"] = t.selector
    return d


class Studio:
    def __init__(self, store, origin: str, author=None, clock=_now_utc, transport=None,
                 ai=None):
        self.store = store
        self.origin = origin
        self.author = author
        self.clock = clock
        self.transport = transport      # optional: enables cross-origin transclusion
        self.ai = ai                    # optional AIProvider: advisory drafting only

    # ---- resolver used by thread baking (own-origin + optional cross-origin) ----
    def _resolver(self, publishing_id):
        def resolve(target_id, origin=None, selector=None):
            if origin is not None and origin != self.origin:
                return self._resolve_remote(origin, target_id, selector)
            if target_id == publishing_id:
                raise PublishError("thread cannot transclude itself")
            rec = self.store.get_item(target_id)
            if rec is None or not rec["versions"]:
                raise PublishError(f"unknown transclusion target {target_id}")
            latest = rec["versions"][-1]
            if latest["kind"] == "withdrawn":
                raise PublishError(f"target {target_id} is withdrawn")
            if selector is not None:
                return latest["version"], _select(latest["content_md"], selector)
            return latest["version"], latest["content_html"]
        return resolve

    def _resolve_remote(self, origin, target_id, selector):
        """Fetch a cross-origin item doc; degrade to a placeholder without transport."""
        url = f"{origin}items/{target_id}.json"
        if self.transport is None:
            link = f'<a class="blyg-transclusion-link" href="{url}">{origin}{target_id}</a>'
            return 0, link
        res = self.transport.get(url)
        if res.status != 200:
            raise PublishError(f"cross-origin target {url} returned {res.status}")
        doc = json.loads(res.body.decode("utf-8"))
        if doc.get("kind") == "withdrawn":
            raise PublishError(f"cross-origin target {target_id} is withdrawn")
        version = doc.get("version", 0)
        if selector is not None:
            return version, _select(doc.get("content_md", ""), selector)
        return version, doc.get("content_html", "")

    def _append(self, item_id, kind, content_md, note, media=None, transclusions=None,
                stub_of=None, forked_from=None, generated=None):
        rec = self.store.get_item(item_id)
        next_version = (rec["versions"][-1]["version"] + 1) if rec["versions"] else 1
        at = timefmt.to_iso(self.clock())
        record = {
            "version": next_version, "at": at, "kind": kind, "note": note,
            "content_md": content_md,
            "content_html": "" if kind == "withdrawn" else self._render(item_id, kind, content_md),
            "content_hash": hashing.content_hash(content_md),
            "media": media or [],
        }
        if kind == "withdrawn":
            record["content_html"] = ""
        if kind == "thread":
            record["transclusions"] = transclusions or []
        if stub_of is not None:
            record["stub_of"] = stub_of
        if forked_from is not None:
            record["forked_from"] = forked_from
        if generated is not None:
            record["generated"] = generated
        self.store.add_version(item_id, record)
        return next_version

    @staticmethod
    def _check_ref(ref):
        if not isinstance(ref, dict) or not ref.get("origin") or not ref.get("id"):
            raise PublishError("target_ref needs at least origin and id")
        return dict(ref)

    def _render(self, item_id, kind, content_md):
        if kind == "thread":
            html, _ = bake(content_md, self._resolver(item_id))
            return html
        from ..core.markdown import render
        return render(content_md)

    # ---- AI assist (advisory only — never publishes) ----
    def ai_draft(self, prompt: str, *, system=None, max_tokens: int = 1024) -> str:
        if self.ai is None:
            raise PublishError("no AI provider configured on this Studio")
        return self.ai.draft(prompt, system=system, max_tokens=max_tokens)

    # ---- public operations ----
    def publish_fragment(self, content_md: str, media=None, generated=None) -> str:
        item_id = ids.new_id()
        self.store.create_item(item_id, "fragment", timefmt.to_iso(self.clock()))
        if generated is not None and "at" not in generated:
            generated = {**generated, "at": timefmt.to_iso(self.clock())}
        self._append(item_id, "fragment", content_md, note=None, media=media,
                     generated=generated)
        return item_id

    def publish_thread(self, content_md: str) -> str:
        item_id = ids.new_id()
        html, transclusions = bake(content_md, self._resolver(item_id))
        self.store.create_item(item_id, "thread", timefmt.to_iso(self.clock()))
        trans = [_trans_dict(t) for t in transclusions]
        rec = self.store.get_item(item_id)
        at = timefmt.to_iso(self.clock())
        self.store.add_version(item_id, {
            "version": 1, "at": at, "kind": "thread", "note": None,
            "content_md": content_md, "content_html": html,
            "content_hash": hashing.content_hash(content_md), "media": [],
            "transclusions": trans,
        })
        return item_id

    def publish_stub(self, target_ref: dict, note=None) -> str:
        """Publish a stub item that points at another blyg's item (L2 stub_of)."""
        ref = self._check_ref(target_ref)
        item_id = ids.new_id()
        self.store.create_item(item_id, "fragment", timefmt.to_iso(self.clock()))
        self._append(item_id, "fragment", "", note=note, stub_of=ref)
        return item_id

    def publish_fork(self, target_ref: dict, content_md: str, media=None) -> str:
        """Publish a fork: new content branched from another blyg's item (L2 forked_from)."""
        ref = self._check_ref(target_ref)
        item_id = ids.new_id()
        self.store.create_item(item_id, "fragment", timefmt.to_iso(self.clock()))
        self._append(item_id, "fragment", content_md, note=None, media=media,
                     forked_from=ref)
        return item_id

    def edit(self, item_id: str, content_md: str, note=None, media=None) -> int:
        rec = self.store.get_item(item_id)
        if rec is None:
            raise PublishError(f"unknown item {item_id}")
        kind = rec["authored_kind"]
        transclusions = None
        if kind == "thread":
            _, ts = bake(content_md, self._resolver(item_id))
            transclusions = [_trans_dict(t) for t in ts]
        return self._append(item_id, kind, content_md, note, media, transclusions)

    def withdraw(self, item_id: str, note=None) -> int:
        rec = self.store.get_item(item_id)
        if rec is None:
            raise PublishError(f"unknown item {item_id}")
        return self._append(item_id, "withdrawn", "", note, media=[],
                            transclusions=[] if rec["authored_kind"] == "thread" else None)

    def pin(self, item_id: str, version: int) -> None:
        rec = self.store.get_item(item_id)
        if rec is None or not any(v["version"] == version for v in rec["versions"]):
            raise PublishError(f"cannot pin unknown version {item_id} v{version}")
        if any(v["version"] == version and v["kind"] == "withdrawn" for v in rec["versions"]):
            raise PublishError("withdrawal endcaps MUST NOT be pinned")
        self.store.set_pinned(item_id, version)
