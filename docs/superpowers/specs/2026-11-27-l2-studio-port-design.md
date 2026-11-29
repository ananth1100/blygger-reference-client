# Design: Studio-feature port for the Blygger Python client

**Date:** 2026-11-27
**Status:** Approved, in implementation
**Branch:** `feat/l2-studio-port`

## Context

[blygger-studio](https://github.com/blygger/blygger-studio) is the official reference
client for the Blygger protocol (v0.3): a Cloudflare Workers + D1 + R2 + React/TanStack
app implementing the full protocol including L2 features (webmention, cross-origin
transclusion), AI-assisted authoring, and static export.

This project (`~/blygger-reference-client`) is an independent conforming client in pure
stdlib Python (plus a native-JS browser webapp), originally scoped to **L1 single-origin
+ blogroll, purely static**. The reader already *tolerates* inbound L2, and the model
already *carries* the L2 fields (`Item.stub_of`, `Item.forked_from`, `Transclusion.origin`
/`selector`, `Generated`, `Manifest.webmention`) but never emits them.

This spec ports a selected set of studio's capabilities into the Python package and its
stdlib web UI, preserving the project's core constraints.

## Goals

Add four capabilities to the Python `blygger` package (core/CLI first, stdlib web UI
second; native-JS webapp untouched):

1. **Stubs & forks** — author `stub_of` and `forked_from` items as first-class published items.
2. **L2 transclusion emit** — author/emit cross-origin and partial transclusions.
3. **Webmention** — send on publish; receive + verify via the live web UI server.
4. **AI-assisted authoring** — pluggable `AIProvider` interface with a Claude implementation.

## Constraints (inherited, non-negotiable)

- **Zero new runtime dependencies** — stdlib only (`urllib` for all HTTP).
- **Round-trip oracle discipline** — every new authoring capability must survive
  publish → emit → serve → resolve → reconcile asserted-equal, over both FsTransport and
  localhost `http.server`.
- **L1 emit stays byte-for-byte pure** — L2 behavior is strictly opt-in (presence of a
  transport / configured endpoint). With no transport and no L2 items, emit output is
  unchanged.
- **All 99 existing Python tests stay green.**
- Interpreter is `python3` (3.14); tests via `python3 -m unittest discover -s tests`.

## Architecture

Additive, phased. Phases 1–2 extend existing modules in place; phases 3–4 add new
top-level packages. Each phase lands with its own tests + oracle coverage before the next
begins.

```
blygger/
  core/
    model.py          # (unchanged — already carries L2 fields)
    transclude.py     # Phase 2: extend bake() for cross-origin + partial
    rules.py          # (reuse watermark_check)
  publish/
    studio.py         # Phase 1: publish_stub/publish_fork; Phase 4: ai_draft hook
    emit.py           # Phase 1: emit stub_of/forked_from; Phase 2: optional transport
  read/
    resolve.py        # (reuse resolve ladder for remote transclusion)
  webmention/         # Phase 3 (NEW)
    discover.py       # endpoint discovery
    send.py           # outbound reference enumeration + POST
    receive.py        # pure source→target verification
  ai/                 # Phase 4 (NEW)
    provider.py       # AIProvider ABC
    claude.py         # ClaudeProvider (urllib → Anthropic Messages API)
  web/
    server.py         # Phase 3: POST /webmention handler
  cli.py              # new subcommands across phases
```

### Phase 1 — Stubs & Forks (authoring + emit)

New `Studio` methods:

- `publish_stub(target_ref) -> str` — a lightweight item whose
  `stub_of = {origin, id, version, content_hash}` references another blyg's item.
- `publish_fork(target_ref, content_md) -> str` — a new item copying/branching content,
  carrying `forked_from` provenance.

`target_ref` is an explicit dict so publish stays offline-capable. If an optional
transport is supplied, `Studio` snapshots the target's current `version`/`content_hash`
at authoring time (via `read/resolve`).

`emit._public_item_dict` begins emitting `stub_of`/`forked_from` keys (currently dropped
at L1). `serialize` already round-trips these fields on the reader side, so no read-side
change is needed.

### Phase 2 — L2 transclusion emit

Extend `core/transclude.bake(md, resolver)`:

- Syntax: local `![[id]]`, cross-origin `![[origin:id]]`, partial
  `![[id#"quoted span"]]` (text-quote selector per spec §on transclusion).
- `resolver` signature becomes `resolver(id, origin=None, selector=None)`.

`emit()` gains an **optional `transport=None`**:

- When present and an item has cross-origin transclusions, resolve the remote doc through
  the existing `read/resolve` ladder (≤6 fetches) + `core/rules.watermark_check`, bake the
  content with provenance into a `blyg-transclusion` blockquote, and record a
  `Transclusion(origin=…, selector=…)`.
- When absent, L1 emit stays byte-for-byte pure; L2 transclusions degrade gracefully to a
  placeholder link.

### Phase 3 — Webmention (send + receive)

New `blygger/webmention/` package:

- `discover.py` — resolve a target's webmention endpoint: `Link` header `rel=webmention`
  first, then `<link>`/`<a rel=webmention>` in the HTML body. Uses the transport.
- `send.py` — for a published item, enumerate outbound references (transclusion origins,
  `stub_of`/`forked_from` targets, and links), discover each endpoint, and POST
  `source`/`target` form-encoded via urllib. Returns per-target results (endpoint, status,
  error).
- `receive.py` — **pure verification**: given `source` + `target`, fetch source, confirm
  it actually references target (link / transclusion / stub / fork), and return a verified
  mention record. No I/O beyond the injected transport; storage is the caller's job.

Receiving requires a live endpoint, so `receive.verify` is wired into
`blygger/web/server.py` as `POST /webmention`, persisting verified mentions to the store.
Static hosting cannot receive — documented as a known limitation (the reason studio uses
Workers). `Manifest.webmention` is emitted when a receiver endpoint is configured.

CLI: `blygger webmention send <item>`; receiving runs under `blygger web` / `blygger serve`.

### Phase 4 — AI (pluggable provider)

New `blygger/ai/` package:

- `provider.py` — `AIProvider` ABC: `draft(prompt, *, system=None, max_tokens=1024) -> str`.
- `claude.py` — `ClaudeProvider`: urllib POST to the Anthropic Messages API, default model
  `claude-opus-4-8` (configurable), API key from `ANTHROPIC_API_KEY`. (Consult the
  `claude-api` skill during implementation for request shape, headers, and model ids.)

Wired into `Studio` as **strictly advisory**: `ai_draft(prompt) -> str` returns suggested
`content_md` for a human to review. It never auto-publishes. If AI-drafted content is
subsequently published, the item records `Generated` provenance (`model`/`at`/`sources`)
per spec. AI is off unless a provider is explicitly constructed and injected. OpenAI/Google
are interface-ready but not implemented this cycle.

CLI: `blygger ai draft "<prompt>"` (prints suggestion; does not publish).

## Testing

- Extend the round-trip conformance oracle: author a stub + fork + cross-origin
  transclusion, emit → serve → resolve → reconcile, assert equality — over both
  FsTransport and localhost `http.server`.
- Webmention: `send` (endpoint discovery + POST) and `receive.verify` tested over both
  transports, including the negative case (source does *not* reference target → rejected).
- AI: deterministic `FakeProvider` (no network); assert `Generated` provenance is recorded
  when a drafted item is published.
- All 99 existing tests must stay green; zero new runtime deps.

## Non-goals

- Native-JS webapp parity (webapp untouched this cycle).
- OpenAI / Google provider implementations (interface ready only).
- L0 RSS grandfathering.
- Cloudflare Workers / D1 / R2 (studio's serverless infra; not relevant to a static
  Python client).
