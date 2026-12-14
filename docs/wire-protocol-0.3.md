# DRIFT Wire Protocol 0.3 (MIT Specification)

This document is the self-contained MIT-licensed specification of the **DRIFT `0.3` wire protocol** for proof events, canonical digests, offline verification, and portable bridge/oracle conformance vectors. See [GUARANTEES.md](../GUARANTEES.md) for the threat model and epistemic boundaries.

---

## 1. Protocol & CLI Versions

- **Contract, profile, and area config schema:** `drift = "0.3"` (legacy `0.2` files are rejected with `DR-E002`).
- **Reference CLI release:** `0.16.2`.
- **Compatibility policy:** Any change to canonical JSON serialization or digest inputs bumps the schema/digest version. Released kernels read schema versions `N` and `N-1` starting from `0.3`.
- **Key JSON formats & schemas:**
  - `drift gate --json` — unversioned JSON gate verdict object (`passed`, `exit_code`, `contracts`, `proofs`, `errors`, etc.)
  - `drift.bridge-plan/2` — compiled bridge expectation plan
  - `drift.observation/1` — canonical lossless observation envelope (`schema`, `payload`, optional `outcome` defaulting to `"returned"`, `presence`, `frame`, `touched_symbols`, `init_only_symbols`)
  - `drift.bridge-session/1` — bridge supervisor session receipt (`channel`, `runner_exit`, `oracle_failures`, `incomplete_shards`, `verdict_swallowed`, `events`)
  - `drift.bridge-certification/1` — bridge certification summary report
  - `drift.diagnostics/1` — structured diagnostic report (`drift check --json`)
  - `drift.signature-envelope/1`, `drift.signature-payload/1`, `drift.signature-payload/2` — detached OpenSSH signature envelopes and payloads

---

## 2. RFC 8785 (JCS) Canonicalization & Domain-Separated Digests

All contract, profile, config, and lock digests serialize normalized structures using **RFC 8785 (JSON Canonicalization Scheme)**:
- **UTF-8 encoding** with object keys sorted by **UTF-16-BE code unit order** (`key.encode("utf-16-be")`).
- **IEEE-754 shortest round-trip numbers:** `-0.0` renders as `0`; integers fit in `±(2^53 - 1)`; `NaN` and `Infinity` are rejected.
- **Fail-closed parsing:** Duplicate JSON keys are rejected in both the CLI and offline verifier.

| Identity | Domain | What It Binds |
|---|---|---|
| `dr2b` | `drift.behavior/2` | Normalized behaviour and its used profile/schema closure, excluding `[assurance]` and `[bind]` |
| `dr2a` | `drift.assurance/2` | Merged requirements, guards, budgets, formal obligations, cutover, risks, and controls |
| `dr2r` | `drift.requirement/2` | Individual obligation, its target cases' behaviour, and linked obligations |
| `dr2x` | `drift.execution/2` | Case's normalized constraints, invariants, write frame, schema/units, selected inputs, and environment |
| `dr2g` | `drift.grant-lock/2` | Clean-room `drift.grant-lock/1` contract behavior digests, posture floors, obligations, and source pins |
| `dr2k` | `drift.profile-lock/2` | Offline `drift.profile-lock/1` profile bundle pinning flat `0.3` TOML bytes |
| `dr2o` / `dr2p` | `drift.pact-offer/2` / `drift.pact-lock/2` | Blind `drift.pact-offer/1` seam offers and sealed bilateral `drift.pact-lock/1` clause envelopes |
| `dr1` | `—` | Canonical `.drift/config.toml` JSON with `[approval]` stripped (no domain tag; `dr1:sha256:<64-hex>` / `dr1:<12-hex>`) |

**Compact vs. Full Hex References:** `[approval]` and events accept compact 12-hex refs (`dr2b:<12-hex>`) or full 64-hex digests (`dr2b:sha256:<64-hex>`). Passing `--strict-hex` enforces full 64-hex `sha256:` refs on contract `[approval]` (`behavior_ref`/`assurance_ref`) and grant/pact lock pins (`trust.strict_hex_required` on compact pins) — **not** on `.drift/config.toml` `approval.ref` (compact 12-hex) or event digests.

---

## 3. Proof Events (`.jsonl`) & Discovery Sidecars (`.meta.json`)

Each test execution appends one UTF-8 JSON line to `<shard>.jsonl` conforming to [`schemas/drift-proof-event-0.3.schema.json`](../schemas/drift-proof-event-0.3.schema.json):

- **Required fields:** `test` (`<class>#<method>`), `contract` (kebab-case stem), `cases` (non-empty unique array), `level` (e.g. `unit`, `http`, `e2e`), `outcome` (`passed` | `failed` | `skipped` | `disabled` | `interrupted` | `timeout`), and `schema = "0.3"`.
- **Optional fields:** `read` (subset of `cases` with full `then.*` reads), `digest` (`dr2b:...`), `capabilities` (covering resolved `required_capabilities`), and `observations` (map of `case` → `drift.observation/1`, with optional `frame: {"writes": [...], "reads": [...]}`).
- **Strict schema validation (`DR-E701`):** Duplicate keys, unknown properties, empty `cases`, `read` entries outside `cases`, or invalid digests are rejected fail-closed.

Alongside `<shard>.jsonl`, bridges emit `<shard>.meta.json` (`{"version": 1, "classes": [...], "tests": [...]}` or `version: 2` requiring `execution_ref`):
- **Version matching (`ignored`):** Events whose `digest` does not match the contract's current `dr2b` digest/ref are counted as `ignored`.
- **Rerun replacement (`superseded`):** A later event for the same `(contract, digest, test)` supersedes earlier events for that test.
- **Inventory reconciliation (`gone`):** Events whose `test` or class is missing from `<shard>.meta.json` (or when `.meta.json` is absent) are discarded and counted in `gone`.
- **Supervisor sessions:** `drift.bridge-session/1` records out-of-band bridge telemetry (`channel`, `runner_exit`, `oracle_failures`, `incomplete_shards`, `verdict_swallowed`, `events`).

---

## 4. `(case, level)` Proof State Lattice & Exit Codes

Every required `(case, level)` evaluates deterministically to one of **7 states**:

1. `missing` — 0 counted events cover `(case, level)`.
2. `red` — at least 1 counted event has `outcome == "failed"` or an attached observation/frame check fails or is inconclusive (`obs.frame_missing`).
3. `interrupted` — no `red` events, and at least 1 counted event has `outcome == "interrupted"`.
4. `timeout` — no `red`/`interrupted` events, and at least 1 counted event has `outcome == "timeout"`.
5. `skipped` — no `red`/`interrupted`/`timeout` events, and at least 1 counted event has `outcome == "skipped"` or `"disabled"`.
6. `bound` — all counted events passed, but none includes `case` in `read` (or `require_observations = true` without valid `drift.observation/1`).
7. `verified` — all counted events passed and at least 1 counted event includes `case` in `read` (re-judged when `observations` are attached).

Non-passing precedence rank (lowest rank wins): `failed` (`red`, rank 0) < `interrupted` (rank 1) < `timeout` (rank 2) < `skipped`/`disabled` (rank 3).

**Policy Proof-Floor Level (`killed`):** `killed` is a **policy proof-floor level** evaluated via contract-oracle mutation sensitivity (`drift mutants`), **not** a raw per-event state and **not** implementation code mutation.

**Gate Exit Codes:**
- `0` — Gate is green (all approvals, policies, receipts, and required proof levels satisfied).
- `1` — Proof, policy, approval (`DR-E601`, `DR-E603`), signature, or event (`DR-E701`) failure.
- `2` — CLI usage, parse, I/O, or `--compare-gate` parity mismatch error.

---

## 5. Signing, Trust Root & Oracle Boundaries

- **Detached OpenSSH signatures:** Verified via `ssh-keygen -Y verify` against an `allowed_signers` trust root stored **outside `.drift/`** (`--trust-root <path>`, optional `--verify-time <ISO-8601>`).
- **Signature namespaces:** `drift-signature@v1` for `drift.signature-payload/1` (contract approvals) and `drift-signature@v2` for `drift.signature-payload/2` (remote review snapshots).
- **Authentication vs. Oracle Independence:** Signatures authenticate *who* approved a contract/manifest and its byte integrity; they do **not** prove that test assertions exercise real implementation code (non-independent oracles, `when → then` lookup tables, or in-process forged events require independent acceptance checks outside the patch author's write perimeter).

---

## 6. Offline MIT Verifier Architecture (`verifier/manifest.json`)

The MIT-licensed offline verifier ([`verifier/manifest.json`](../verifier/manifest.json)) is structured into three explicit tiers without mixing verdict logic and helper tools:

- **23 `trusted_core` verdict modules:** Zero third-party Python dependencies (Python 3.11+ stdlib only, ~7,001 LOC), forming an acyclic import DAG checked by `python3 -I -B verifier/verifier_manifest.py --check`.
- **1 isolated `selftest` module:** `drift_verify_selftest.py` (~159 LOC), outside the runtime verdict DAG.
- **11 companion tools (outside TCB, `in_tcb: false`):** `drift_base_authority.py`, `drift_base_replay.py`, `drift_blackbox_observer.py`, `drift_build_graph.py`, `drift_demo.py`, `drift_junit_ratchet.py`, `drift_profile_lock.py`, `drift_sarif.py`, `drift_sarif_ingest.py`, `drift_shadow_junit.py`, and `proves_bindings.py` (alongside [`verifier/verifier_manifest.py`](../verifier/verifier_manifest.py)).

---

## 7. Public Conformance Vectors (Non-Exhaustive Subset)

Two portable JSONL conformance suites are exported byte-identically from upstream corpora:

- [`docs/wire/certify_corpus.jsonl`](wire/certify_corpus.jsonl) — **21** bridge-certification corpus probes (`L0`/`L1` binding, sidecar canonicalization, lossless `i64` precision, UTF-8 lengths, exact presence).
- [`docs/wire/oracle_vectors.jsonl`](wire/oracle_vectors.jsonl) — **20** observation-oracle vectors (unit conversions, `self_stub` inconclusive handling, tolerance & peer arithmetic checks).

> **Scope Disclosure:** These 41 JSONL vectors form a portable bridge and observation-oracle conformance subset. They are not the full upstream test compatibility kit, which also exercises additional contract, profile, and area-level fixtures.
