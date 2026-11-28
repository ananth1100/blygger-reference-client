# blygger/webmention/mentions.py
"""Persist verified inbound webmentions as a flat JSON list in the store dir."""
import json
from pathlib import Path


def _path(store_dir) -> Path:
    return Path(store_dir) / "mentions.json"


def record(store_dir, mention: dict) -> None:
    """Append a verified mention; de-dupe on (source, target)."""
    p = _path(store_dir)
    items = load(store_dir)
    key = (mention["source"], mention["target"])
    items = [m for m in items if (m["source"], m["target"]) != key]
    items.append(mention)
    p.write_text(json.dumps(items, indent=2, sort_keys=True), "utf-8")


def load(store_dir) -> list:
    p = _path(store_dir)
    if not p.is_file():
        return []
    try:
        return json.loads(p.read_text("utf-8"))
    except Exception:
        return []
