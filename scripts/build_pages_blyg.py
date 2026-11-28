#!/usr/bin/env python3
"""Build the live Blygger blyg(s) hosted on GitHub Pages.

Emits two self-contained, mutually-resolvable static blygs into <out>/:
  <out>/blyg/        the primary blyg (L1 content + L2 stub/fork/transclusion/AI)
  <out>/neighbour/   a small blyg the primary references across origins

Both bake their real GitHub Pages origins, so the cross-origin stub, fork, and
transclusion resolve against live URLs — not placeholders. Pure stdlib; no
network and no API key required (AI content uses the deterministic FakeProvider).

Usage:  python3 scripts/build_pages_blyg.py <out_dir> [--base URL]
"""
import argparse
import sys
from pathlib import Path

# allow running from a checkout without installing the package
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from blygger.publish.store import Store
from blygger.publish.studio import Studio
from blygger.publish.emit import emit
from blygger.transport.fs import FsTransport
from blygger.ai.provider import FakeProvider

GENERATOR = "blygger-ref/0.3"
UPDATED = "2026-11-28T00:00:00Z"


def _landing_html(title, origin, items):
    rows = "\n".join(
        f'      <li><code>{iid}</code> — {label}</li>' for iid, label in items)
    return f"""<!doctype html>
<meta charset="utf-8">
<title>{title}</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="blyg" href="blyg.json">
<style>
  body {{ font: 16px/1.6 system-ui, sans-serif; max-width: 42rem; margin: 3rem auto;
         padding: 0 1rem; color: #1a1a1a; }}
  code {{ background: #f2f2f2; padding: .1em .3em; border-radius: 3px; font-size: .9em; }}
  a {{ color: #0b5; }} h1 {{ margin-bottom: .2rem; }}
  .sub {{ color: #666; margin-top: 0; }}
  ul {{ padding-left: 1.2rem; }}
</style>
<h1>{title}</h1>
<p class="sub">A <a href="https://blygger.org/">Blygger</a> v0.3 blyg, served statically from GitHub Pages.</p>
<p>This URL is the blyg's <strong>origin</strong>. Any Blygger reader can subscribe to it:</p>
<ul>
  <li>Manifest: <a href="blyg.json">blyg.json</a></li>
  <li>Feed: <a href="feed.xml">feed.xml</a></li>
  <li>Archive index: <a href="items/index.json">items/index.json</a></li>
</ul>
<p>Published items:</p>
<ul>
{rows}
</ul>
<p>Read it in a browser client:
  <a href="../?src={origin}">open in the Blygger web reader</a>.</p>
"""


def build_neighbour(out: Path, base: str):
    origin = f"{base}/neighbour/"
    store = Store(out / ".store-neighbour")
    store.set_manifest_meta({"title": "The Neighbour", "site": origin,
                             "author": {"name": "Grace Hopper"}})
    studio = Studio(store, origin=origin)
    n1 = studio.publish_fragment(
        "A fragment from across the way, worth quoting and branching from.")
    site = out / "neighbour"
    emit(store, site, origin=origin, generator=GENERATOR, updated=UPDATED)
    (site / "index.html").write_text(
        _landing_html("The Neighbour", origin, [(n1, "the quotable fragment")]), "utf-8")
    return origin, (out / "neighbour"), n1


def build_primary(out: Path, base: str, nbr_origin: str, nbr_dir: Path, nbr_id: str):
    origin = f"{base}/blyg/"
    store = Store(out / ".store-blyg")
    store.set_manifest_meta({"title": "A Blygger Reference Blyg", "site": origin,
                             "author": {"name": "Ananth Sridhar"}})
    # transport resolves the neighbour origin so cross-origin transclusion bakes live
    studio = Studio(store, origin=origin, transport=FsTransport(nbr_origin, nbr_dir),
                    ai=FakeProvider(
                        "## A machine-assisted note\n\n"
                        "This fragment was *drafted* with AI assistance and kept by a "
                        "human. Its provenance is recorded in the item's `generated` field."))
    items = []

    intro = studio.publish_fragment(
        "Welcome. This blyg is emitted by the pure-stdlib Python Blygger client "
        "and hosted statically on GitHub Pages.")
    items.append((intro, "intro fragment"))

    quotable = studio.publish_fragment(
        "A local fragment that a thread below transcludes.")
    items.append((quotable, "a locally-transcluded fragment"))

    pinned = studio.publish_fragment("A fragment pinned at v1 for permanent citation.")
    studio.pin(pinned, 1)
    items.append((pinned, "pinned v1"))

    thread = studio.publish_thread(
        f"A thread weaves commentary around transcluded material.\n\n"
        f"![[{quotable}]]\n\nAnd it can reach across origins, too:\n\n"
        f"![[{nbr_origin}{nbr_id}]]\n\n— both baked into the emitted HTML.")
    items.append((thread, "thread w/ local + cross-origin transclusion"))

    stub = studio.publish_stub({"origin": nbr_origin, "id": nbr_id},
                               note="a stub pointing at the neighbour")
    items.append((stub, "stub_of the neighbour"))

    fork = studio.publish_fork({"origin": nbr_origin, "id": nbr_id},
                               "My own take, forked from the neighbour's fragment.")
    items.append((fork, "forked_from the neighbour"))

    draft = studio.ai_draft("write a short machine-assisted note")
    ai_item = studio.publish_fragment(draft, generated={"model": studio.ai.model, "sources": []})
    items.append((ai_item, "AI-assisted, Generated provenance"))

    site = out / "blyg"
    emit(store, site, origin=origin, generator=GENERATOR, updated=UPDATED)
    (site / "index.html").write_text(
        _landing_html("A Blygger Reference Blyg", origin, items), "utf-8")
    return origin, site


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--base",
                    default="https://ananthsridhar281.github.io/blygger-reference-client")
    args = ap.parse_args(argv)
    base = args.base.rstrip("/")
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    nbr_origin, nbr_dir, nbr_id = build_neighbour(out, base)
    primary_origin, _ = build_primary(out, base, nbr_origin, nbr_dir, nbr_id)

    # drop the private stores so they aren't published
    import shutil
    for d in out.glob(".store-*"):
        shutil.rmtree(d, ignore_errors=True)

    print(f"built neighbour blyg at {nbr_origin}")
    print(f"built primary  blyg at {primary_origin}")
    print(f"output: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
