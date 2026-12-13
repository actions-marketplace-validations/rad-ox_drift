# DRIFT Epistemic Guarantees, Threat Model & Proof Protocol

> **Falsifiable Promise:** DRIFT prevents unapproved changes to declared software behaviour from passing the release gate, and distinguishes what was **executed (`bound`)**, **reported by the bridge as having read/checked every `then.*` expectation (`verified`, independently re-judged when `observations` are attached)**, and **shown sensitive to generated contract mutants (`killed`, not implementation code mutation; see [Residual B](#residual-b))**.

This document describes the boundaries of what DRIFT guarantees, what it detects vs. blocks, how to verify proofs independently without trusting the proprietary CLI binary, and how the 9 adversarial regression scenarios (covering all 8 threat classes in §1) are tested in CI. All contracts, profiles, and area configurations use **schema `0.3`** (legacy `0.2` files are rejected with `DR-E002`).

---

## 1. Guarantee & Threat Matrix

DRIFT is designed for **epistemic honesty**: it never claims that a green gate proves absence of bugs outside declared contracts.

| Scenario / Threat | Detected by DRIFT Free? | Gate Verdict | Required Condition / Control Boundary |
|---|:---:|:---:|---|
| **1. Unapproved edit to `when` / `then` / `scope.writes`** | **Yes (`DR-E601`)** | **Blocked** | Always active; a behavioural change alters the `dr2b:sha256` digest and makes `[approval].behavior_ref` stale (`[approval].ref` `dr1:` on `.drift/config.toml`). Assurance edits independently stale `assurance_ref`. |
| **2. Stale test replay after contract change** | **Yes** | **Blocked (`proof.not_green`)** | Events carrying an older behavioural digest are counted as `ignored`, leaving the updated case `missing`. |
| **3. Deleted or unexecuted test (`gone`)** | **Yes (event discarded; blocked when coverage drops)** | **Discards stale event; blocks (`proof.not_green`) when remaining evidence no longer covers the requirement** | Active when the test bridge writes the `.meta.json` discovery inventory sidecar alongside `.jsonl` events. When another passing test still covers the same `(case, level)`, `gone` is reported in the summary without failing a covered requirement. |
| **4. Test passes without reading/checking all `then.*` fields (or forbidden `writes` frame)** | **Yes** | **`bound` only (or `AssertionError` in `d.check` / `checkFrame`; `obs.frame_missing` -> `red`)** | Direct observation matching `d.check(case, { key: actual })` and `checkProjection` / `check_projection` (which auto-emit `drift.observation/1` in JVM/JS/Python/Rust bridges, plus typed `ObsScalar` / `emitObservedProofBatch` in C++20), `[invariants]` postconditions, and `checkFrame` / `checks.frame` on `scope.writes \ cases.<id>.writes` fail immediately on mismatch or forbidden writes, keep unobserved frame cases (including `{ "observed": false }` collector reports) at `bound` (never `verified`), and fail closed with `obs.frame_missing` (`inconclusive` -> `red` in `prove`/`gate` and offline verifier) when a case strictly restricts `scope.writes` (`scope.writes \ permitted != ∅`) yet omits `frame` or `frame.writes` (including `"frame": {}`). Note: for read-only contracts (`scope.writes = []`), purity is not proven by the mere absence of `"frame"` (which is enforced only when the case restricts declared `scope.writes`). Calling getter APIs (`d.expect()` / `d.findThen()`) records `read` in the bridge; under `core@1` `proof = "verified"` and `"killed"` (`drift init <owner>` default), `[policy].require_observations` and `[policy].block_redundancy_erosion` default to `true` so read-only events without `drift.observation/1` payloads stay `bound` and baseline-compared runs (`--base`, `--compare-before`, or MIT `verifier/drift_verify.py --baseline-verdict`) fail with `proof.redundancy_eroded` when `proving_tests_removed` shrinks a case's proving test set without an approved contract change (opt out explicitly with `require_observations = false` or `block_redundancy_erosion = false`, or `drift init <owner> --bound` for shadow/JUnit onboarding). For contract-oracle sensitivity with `proof = "killed"`, see [Residual B](#residual-b). |
| **5. Callback ignores expected value or returns constant `true` (`() => {}`, `() => true`, `(v) => true`, `lambda v: None`, `lambda v: True`)** | **Yes** | **Blocked (`AssertionError`)** | Prefer declarative observation matching `d.check(case, { key: actual })`. Legacy callbacks must accept the expected parameter and perform a non-constant assertion or comparison; `proof = "killed"` checks sensitivity to generated contract mutants (`drift mutants`, **Enterprise**), not all possible implementation defects. |
| **6. Forged `[approval].by` or unreviewed `bind.code` change** | **Requires VCS / Policy** | **Requires authenticated review / signatures** | Protect `.drift/**` with GitHub `CODEOWNERS` + signed commits (`git commit -S`). An approver allowlist constrains names, not identity. Enterprise gate attestations are unsigned by default; authenticate them with OpenSSH signatures and a verifier-pinned `--trust-root`. |
| **7. Test feeds a tracked self-stub into `checkProjection` or uses unverified/stale `.drift/seam-stub/` fixtures** | **Yes (`oracle.self_stubbed`, `oracle.unverified_seam`, `oracle.stale_seam_stub`)** | **Surfaced in `review` / `gate --explain`; blocked by `proof = "killed"` / `prove.seam_mutants`** | Bridges record self-contract `buildOutput` / `buildStub` calls and `.drift/seam-stub/` producer provenance in `.meta.json` (isolated from `test_inputs`), probe 2-skeleton neighbor extremes via `checkSeamBounds`, and inject incoming-seam faults via `prove.seam_mutants` (**Enterprise**). These checks cannot in general prove the test calls real implementation code; see [Residual B](#residual-b). |
| **8. Missing or violated performance (`[assurance.budgets.<id>]`, `[requires].budgets`, `[requires].budget_metrics`), security (`[requires].security`), regulated (`[assurance.risks]`/`[assurance.controls]`, `*.study.json`, `*.evaluation.json`), simulation (`drift.sim-receipt/1`), formal (`[assurance.formal.<id>]`), parity/migration (`*.parity.json` / `*.migration.json`), or federated composition (`*.composition.json`, `drift.composition-manifest/1`) evidence** | **Yes** | **Blocked (`performance.*`, `security.*`, `control.*`, `sim.*`, `formal.*`, `parity.*`, `migration.*`, `federation.*`)** | Both `drift gate` and `verifier/drift_verify.py` fail closed when required `--measurements` (including `alloc_bytes_total` / `alloc_count_total` / `cpu_time_ns`), `*.security.json` (`--security-lock`), `*.study.json` / `*.evaluation.json` (and detached `.sig.json` signatures), `drift.sim-receipt/1`, `*.formal.json` / `*.model.json` (`tlc`, `cbmc`, `alloy`, `spin`, Kani, `gappa`, `stochastic_experiment`, QCEC `equivalence`), `*.parity.json` (`drift.parity-receipt/1`), `*.migration.json` (`drift.migration-receipt/1`), or `*.composition.json` (`drift.composition-manifest/1`) receipts are missing, stale, partial, or violated (`violated` takes precedence over truncation/conflicts). |

### 1.1 Adversarial AI Agent with Full Protocol Knowledge

DRIFT's protocol is intentionally public and deterministic. Security against an adversarial agent that knows the protocol rests on **permission boundaries** (who can edit contracts, acceptance tests, CI runners, and signing keys), not protocol secrecy:

| Adversarial Bypass Vector (when the agent has write access to code, tests & `.drift/`) | Blocked by DRIFT Free alone? | Control Boundary / Mitigation |
|---|:---:|---|
| **A. Self-approval** — Agent edits a contract, recomputes `dr2b` using the public algorithm, and writes a name listed in `[policy].approvers` into `[approval].by` | **No** | Enforce VCS ownership (`CODEOWNERS` + required human review + signed commits) on `.drift/**`, or require OpenSSH approval signatures (`require_signed_approval` + verifier-pinned `--trust-root`). |
| **B. Non-independent or incomplete oracle** — Literal actuals and `when → then` lookup tables can avoid the SUT; even genuine SUT calls can miss hardcoded canonical state IDs, format-valid unkeyed hashes, circular parity helpers sharing the same bug, or caller-supplied signing/auth keys. | **No, not in general** | Use [independent acceptance evidence](#residual-b) outside the agent's write perimeter. |
| **C. In-process forged `.jsonl` / `.meta.json`** — Test code running inside the same process writes synthetic passing events directly to the event path | **No** | Run acceptance tests in an isolated CI job whose test harness is reviewed/owned independently from the agent's patch, and authenticate release verdicts with externally signed attestations (`--trust-root`). |
| **D. Policy downgrade (`A15`)** — Agent edits a writable `.drift/config.toml` to drop `require_signed_approval` / `require_observations` (or lower `proof = "killed"` to `"verified"`), then self-approves the config and weakened contract | **No** | Load `.drift/config.toml` and `allowed_signers` from the protected base ref in CI rather than the untrusted PR head, and protect `.drift/**` with `CODEOWNERS` + required external review. |

#### Residual B

**Scope of `proof = "killed"`:** This is evidence of **contract-oracle sensitivity**: bound tests that pass the control run reject the generated contract mutants (and, where selected, mutated stimuli or seam faults). It does not mutate implementation code, prove an oracle independent, or show that declared cases distinguish hardcoded canonical state IDs, unkeyed hashes that satisfy length/prefix rules, circular parity helpers sharing the same bug, or caller-supplied signing/auth keys.

Close those gaps with independent golden preimages and known-answer vectors across distinct inputs, golden outputs computed without shared implementation helpers, and negative trust-root checks that show caller input cannot select signing/auth keys. Keep those oracles and trust roots outside the patch author's write perimeter. Use black-box process-boundary observers such as `verifier/drift_blackbox_observer.py` with independent expectations, adversarial review of key provenance and shared helpers, and independent code-level mutation to check that the tests reject those implementation shortcuts. Neither isolation nor a process boundary supplies a missing oracle by itself.

In the sealed joint **Cohort A V2** record, DRIFT and Countergreen (`0bb617a`) each caught **0/2** false greens; Countergreen had `0/22` false defects and `16/16` V==MIT parity and acceptance. The historical Gate 0A verdict remains **FAIL**. **Separate offline controls:** Cohort B caught `12/12` test-erosion fixtures; Cohort C had `0/12` false reds. **Distinct successor holdout:** Countergreen (`aacc251`) caught **14/16** false greens on four disjoint repositories, a directional `+18.8 pp` vs B3 (`p=0.125`), with single-operator adjudication (not strongly independent). Neither result changes DRIFT's Residual B boundary, waives independent acceptance, or waives M4 external validation. Countergreen S5 remains frozen pending prospective external Gate 0B/S4.

See **[Anti-False-Green Red-Team Benchmark & Differential Fuzzing](docs/redteam-benchmark.md)** for 27 scenarios (19 attacks `A01`–`A19` and 8 positive controls `P01`–`P08`) across 7 configurations: `baseline-unit-tests`, `isolated-unit-tests-no-drift`, `drift-free-verified`, `drift-free-strict-when`, `drift-free-hardened`, `drift-enterprise-hardened`, and `drift-isolated-ci`. The benchmark separates gate verdicts from independent acceptance rejections for `A16`–`A19`.

---

## 2. Independent Open-Source Proof Verifier (`verifier/drift_verify.py`)

You do **not** need to trust the precompiled `drift` CLI binary to verify a contract's `dr2:` seals (or config `dr1:` seal) or a `drift gate` verdict.

This repository includes **[`verifier/drift_verify.py`](verifier/drift_verify.py)** (100% Python 3.11+ standard library, **MIT License**), an independent reference implementation of the DRIFT proof protocol that:

1. Parses `.drift/config.toml`, `.drift/profiles/*.toml`, and `.drift/contracts/*.toml` on schema `0.3` (including `[concepts]`, `[invariants]`, `[assurance.guards]` with `forbid_touched`, `[assurance.risks]`/`[assurance.controls]`, case `writes` frames, `[assurance.cutover]`, `[assurance.budgets.<id>]`, `[requires].security`, `[requires].budgets`, `[requires].budget_metrics`, `[assurance.formal.<id>]`, and external Shadow Mode areas via `--state-dir` / `DRIFT_STATE_DIR`).
2. Recomputes domain-separated 256-bit `dr2b`/`dr2a`/`dr2r`/`dr2x`/`dr2g`/`dr2p` digests and verifies `[approval].behavior_ref` / `assurance_ref` (`DR-E601`), `[policy].approvers` (`DR-E603`), `policy.max_open`, `[policy.autonomy]` bounds (`autonomy.out_of_envelope`), clean-room `drift.grant-lock/1` (`--grant-lock`), bilateral `drift.pact-lock/1` (`--pact-lock`, directional `0.3` cell coverage, and `pact.producer`/`pact.consumer` quorum), and optional OpenSSH / detached `.sig.json` multi-party and `drift-signature@v2` (`drift.signature-payload/2`) remote snapshot signatures (`--trust-root`, `--verify-time`).
3. Validates every `.jsonl` proof event against [`schemas/drift-proof-event-0.3.schema.json`](schemas/drift-proof-event-0.3.schema.json) (plus `drift.observation/1` lossless `ObsValue` records and `drift.bridge-session/1` supervisor sessions), reconciles active tests against `.meta.json` inventory sidecars (`gone`, `superseded`, `ignored`, `self_stubbed`, `.drift/seam-stub/` provenance, and `verifier/drift_shadow_junit.py` `drift.shadow-run/1` two-phase XML runs), and evaluates UI sequence observations (`drift.ui-observation/1`), `--measurements` bundles, `*.security.json` (`--security-lock`), `*.study.json` / `*.evaluation.json`, `drift.sim-receipt/1`, `*.parity.json` / `*.migration.json` cutover receipts, `*.formal.json` / `*.model.json` formal receipts, and `drift.composition-manifest/1` federated composition bundles.
4. Computes the deterministic state (`missing`, `red`, `bound`, `verified`, `killed`) for every `(case, level)` requirement and exits `0` if and only if the gate is green (pass `--compare-gate <gate-cli.json>` to assert exact per-contract and per-`(case, level)` parity against `drift gate --json`, exiting `2` on any mismatch; pass `--certificates <certs.json>` to independently verify `drift.certificate/1` exact-integer proof bundles emitted by `sweep check`/`plan --certificates`):

```bash
python3 verifier/drift_verify.py example/.drift/contracts \
  --config example/.drift/config.toml \
  --events /tmp/drift-ci/events \
  --json
```

In our public CI ([`.github/workflows/verify.yml`](.github/workflows/verify.yml)), every positive and gate pass/fail adversarial scenario (Scenarios A–G & I) is checked by **both** `drift gate` and `python3 verifier/drift_verify.py`, asserting identical verdicts; Scenario H additionally asserts advisory `oracle.self_stubbed` triage on `drift gate --explain` and `.meta.json` provenance.

[`verifier/manifest.json`](verifier/manifest.json) inventories the 23-module verdict core, its module roles, and import edges. Run `python3 -I -B verifier/verifier_manifest.py --check` to compare it with the Python source structure. It contains no content digests and does not authenticate release archives; for that, use signed archive checksums, OpenSSH signatures, and TUF metadata (see [installation](docs/INSTALL.md)).

[`drift_base_replay.py`](verifier/drift_base_replay.py), [`drift_base_authority.py`](verifier/drift_base_authority.py), and [`drift_blackbox_observer.py`](verifier/drift_blackbox_observer.py) are [companion tools](docs/workflows/github-actions.md#standalone-verifier-companions), not part of the verdict core. They replay tests, stage base authority, or capture boundary observations; they do not decide contract proof verdicts.

> **Scope note (`policy.sweep = "soundness"`):** Area-wide soundness gating (`policy.sweep = "soundness"` in `.drift/config.toml`) requires the whole-area graph engine in **DRIFT Pro / Enterprise**. On **DRIFT Free** and `verifier/drift_verify.py`, single-contract proofs still fail closed, and an explicit warning is written to `stderr` whenever `policy.sweep = "soundness"` is active so area soundness is never silently assumed.

---

## 3. Proof Protocol (`0.3` Dual Seals)

For the standalone MIT wire specification and portable bridge/oracle conformance vectors, see [Wire Protocol 0.3 & Conformance Vectors](docs/wire-protocol-0.3.md).

### 3.1 Domain-Separated Identities & Canonical JSON

Schema `0.3` uses domain-separated SHA-256 identities:

| Identity | Domain | What It Binds |
|---|---|---|
| `dr2b` | `drift.behavior/2` | Normalized behaviour and its used profile/schema closure, excluding `[assurance]` and `[bind]` |
| `dr2a` | `drift.assurance/2` | Merged requirements, guards, budgets, formal obligations, cutover, risks, and controls |
| `dr2r` | `drift.requirement/2` | An individual obligation, its target cases' behaviour, and linked obligations |
| `dr2x` | `drift.execution/2` | A case's normalized constraints, invariants, write frame, schema/units, selected inputs, and environment |
| `dr2g` | `drift.grant-lock/2` | Clean-room `drift.grant-lock/1` contract behavior digests, posture floors, obligations, and source pins |
| `dr2k` | `drift.profile-lock/2` | Offline `drift.profile-lock/1` enterprise profile bundles (`verifier/drift_profile_lock.py`), pinning exact distributed flat `0.3` TOML bytes (`revision`/`supersedes` tracks producer lineage, not offline rollback protection without a protected digest pin) |
| `dr2o` / `dr2p` | `drift.pact-offer/2` / `drift.pact-lock/2` | Blind `drift.pact-offer/1` seam offers and sealed bilateral `drift.pact-lock/1` clause envelopes, operational bounds, and decoupled seam obligations |

`[approval]` records **`behavior_ref = "dr2b:<12-hex>"`** and **`assurance_ref = "dr2a:<12-hex>"`**, plus `by` and `at`; full `dr2b:sha256:<64-hex>` / `dr2a:sha256:<64-hex>` values are also accepted. JSON views expose full `digest` and `assurance_digest`. Behaviour and assurance can become stale independently; both approvals must be current for the gate. Compact references are not collision-resistant authentication and do not prove the identity in `by`.

The exact canonical payload construction is implemented by the open [`verifier/drift_verify_03.py`](verifier/drift_verify_03.py).

All digests follow **RFC 8785 (JSON Canonicalization Scheme)**:
- **UTF-16 Code Unit Key Ordering**: Object keys are sorted by their UTF-16-BE code unit sequence (`key.encode("utf-16-be")`), which matches RFC 8785 §3.2.3 even for supplementary Unicode characters above `U+FFFF`.
- **ECMAScript `Number::toString` Formatting**: Integers must lie within `±(2^53 - 1)`; floats use shortest round-trip decimal digits with `-0.0` rendered as `0`, fixed notation for `-6 < n <= 21`, and exponential notation otherwise (`NaN` and `Infinity` are rejected).
- **String Escaping**: Mandatory escapes `\"`, `\\`, `\b`, `\f`, `\n`, `\r`, `\t`, `\u00xx` for other control bytes `< 0x20`, and literal UTF-8 otherwise.

**Area Configuration Seal (`dr1` on `.drift/config.toml`):**

- Remove the `approval` table from `.drift/config.toml` (`drift = "0.3"`, `kind = "config"`), serialize as RFC 8785 Canonical JSON, and hash with SHA-256: `digest = "dr1:sha256:" + hex`, `ref = "dr1:" + hex[:12]`.

### 3.2 Proof Event Line (`<shard>.jsonl`) & Inventory Sidecar (`<shard>.meta.json`)

Each test execution appends one UTF-8 JSON line to `<shard>.jsonl` (schema: [`schemas/drift-proof-event-0.3.schema.json`](schemas/drift-proof-event-0.3.schema.json)). A simple scalar-only contract with no required capabilities can emit:

```json
{"test":"ci.mjs#found","contract":"item-get","cases":["found"],"level":"http","outcome":"passed","read":["found"],"digest":"dr2b:sha256:5153b5fae73c95f18e67bc30fa4390400dc2a99817ef2219f2304da683b2194f","schema":"0.3","capabilities":[]}
```

The digest is illustrative; bridges must use the current resolved behaviour digest, not copy this value. `schema = "0.3"` and capability coverage prevent older bridges from silently ignoring newer constraints.

Alongside `<shard>.jsonl`, the bridge writes the discovery sidecar **`<shard>.meta.json`** (`{"version": 1, "classes": ["ci.mjs"], "tests": ["ci.mjs#found"]}`):

- **Strict Schema Validation (`DR-E701`)**: Both the CLI and `verifier/drift_verify.py` reject duplicate JSON keys, unknown event properties, empty `cases`, `read` entries not present in `cases`, and invalid digests. Events carry `schema = "0.3"` and `capabilities` covering the resolved view's `required_capabilities`.
- **Version matching**: An event counts only if `event.digest` matches the contract's current `digest` or 12-hex `ref`. Older events are counted as `ignored`.
- **Rerun replacement (`superseded`)**: Within an event stream, a later event for the same `(contract, digest, test)` supersedes earlier events for that test.
- **Inventory reconciliation (`<shard>.meta.json`)**: When `<shard>.meta.json` is absent or an event's `test` / class is absent from `tests` / `classes`, the event is discarded and counted in `gone`.
- **Requirement state (`(case, level)`)**:
  - `missing`: 0 counted events cover `(case, level)`.
  - `red`: at least 1 counted event has `outcome != "passed"`.
  - `verified`: all counted events passed, and at least 1 counted event includes `case` in `event.read` (meaning the bridge recorded full reads of every `cases.<case>.then` key; when `observations.<case>` is attached, both the CLI and independent verifier re-judge it and demote violations or inconclusive results to `red`).
  - `bound`: all counted events passed, but none includes `case` in `event.read`.

### 3.3 Inventory Sidecar Constraints (`<shard>.meta.json`) & Execution Provenance

Every `<shard>.meta.json` sidecar is validated against `$defs.inventorySidecar` in the [`0.3` proof schema](schemas/drift-proof-event-0.3.schema.json):

- `version`: must be the integer `1` or `2` (booleans and strings rejected; `2` binds `execution_ref` under `drift.execution-context/1`).
- `classes`: sorted, unique array of non-empty class/file names (no `#`, whitespace, `/`, `\`, `(`, `)`, `[`, `]`).
- `tests`: sorted, unique array of `<class>#<method>` identifiers where `<class>` is present in `classes`.
- `snapshot` *(optional)*: 40-char (SHA-1) or 64-char (SHA-256) lowercase hex Git tree/commit OID. When `snapshot` is set and `tests` is non-empty, an empty `<shard>.jsonl` is flagged as `shard.incomplete`.
- `pack_ref` *(optional)*: `dr2b:<12-hex>` schedule pack reference.
- `execution_ref` *(optional, v2)*: `sha256:<64-hex>` complete execution-context identity.
- `touched` *(optional)*: sorted, unique array of normalized relative paths or `<path>#<symbol>` anchors (no leading `/`, no `\`, no `.` or `..` segments). Represents the **declared execution perimeter** (`DRIFT_TOUCHED` / worker-pack fencing and `[assurance.guards].forbid_touched` checks).
- `inputs` *(optional)*: map from `<test>` (must be in `tests`) to `{ "<relative_path>": "<digest>" }`.
- `env` *(optional)*: object with the exact 7 required non-empty string keys `["toolchain", "deps", "config", "runner", "drift", "adapter", "policy"]`.

**Proof Coherence vs. Trusted Execution Provenance:** A standalone verifier (`drift_verify.py` or `drift gate`) proves that the supplied `.jsonl` events and `.meta.json` sidecars are schema-valid, match the approved behavioural digest (`dr2b`), and cover every required `(case, level)`; the gate also checks current assurance approval and required evidence. Because `.jsonl` files and default `drift gate --attest` RFC 8785 bundles are plain JSON text (not cryptographically signed unless paired with optional OpenSSH `ssh-keygen -Y sign/verify` and a verifier-pinned `--trust-root`), proving that those events were genuinely produced by executing the test suite on a specific commit requires running the test suite and verifier inside a trusted CI runner or verifying an externally signed attestation against a verifier-pinned trust root. Likewise, on clean-room specification handoffs (`drift export grant` / `drift.grant-lock/1`), in-tree `[policy].grant_lock` guards an honest Grantee against unapproved agent edits, while adversarial Grantor acceptance evaluates `<delivered>/.drift/contracts` in Grantor CI with an external `--grant-lock <grantor.lock.json>` (and optional `--trust-root`) rather than trusting Grantee lock files or self-reported events.

---

## 4. Reproducible Conformance & Adversarial Suite (Tested Across Linux, macOS & Windows CI)

The public CI workflow ([`.github/workflows/verify.yml`](.github/workflows/verify.yml)) runs across **Linux (`x86_64`)**, **macOS (`arm64`)**, and **Windows (`x86_64`)**, executing `python3 verifier/drift_verify.py --self-test` (35+ conformance vectors covering RFC 8785, event schema, and all `.meta.json` fields), compiling and running the **JVM Maven/JUnit 5 bridge (`bridges/jvm/drift-junit`)** and **`example/pom.xml` (`ItemGetTest` over live HTTP)**, running **24-way parallel concurrency stress tests** (`AsyncLocalStorage` in JS, `ContextVar` + `RLock` in Python, `ThreadLocal` in JVM), plus 9 end-to-end adversarial scenarios covering all 8 threat classes in §1 against the packaged `0.3` example area:

1. **Scenario A — Incomplete Observation Check (Threat 4)**: A test omits `then.name` when checking `cases.found` → `d.check` throws `AssertionError: item-get.found: no check for then.name`.
2. **Scenario B — Application Regression (`200` → `500`, Threat 4)**: The service returns status `500` → declarative `d.check('found', { status: res.status, name: res.name })` throws `AssertionError: item-get.found: expected then.status=200, got 500`.
3. **Scenario C — Empty / No-Op Callback (Threat 5)**: A test passes `status: (v) => {}` or `lambda v: None` → rejected with `AssertionError: ... must inspect the expected value`.
4. **Scenario D — Unapproved Contract Edit (`DR-E601`, Threat 1 & Threat 2)**: An agent alters `then.status` in `item-get.toml` without owner approval → both `drift gate` and `verifier/drift_verify.py` exit `1` with `reasons: ["contract.findings", "contract.approval.stale", "proof.not_green"]`.
5. **Scenario E — Deleted Test (`gone`) in `<shard>.meta.json` (Threat 3)**: A test listed in `js.jsonl` is removed from `js.meta.json` `classes` / `tests` → both `drift gate` and `verifier/drift_verify.py` exit `1` with `gone: 1` and `reasons: ["proof.not_green"]`.
6. **Scenario F — Malformed Event / Inventory Schema Violation (`DR-E701`, Threat 3)**: An unknown property or invalid `snapshot`/`env`/`inputs` entry is injected into `.jsonl` or `.meta.json` → both `drift gate` and `verifier/drift_verify.py` reject it fail-closed (`drift gate` exits `2` on malformed `.meta.json` inventory input and `1` on event findings; `verifier/drift_verify.py` exits `1` with `events.invalid`).
7. **Scenario G — Unlisted Approver (`DR-E603`, Threat 6)**: An unlisted actor (`by = "forged-actor"`) is injected into `[approval]` under an active `[policy] approvers` allowlist → both `drift gate` and `verifier/drift_verify.py` exit `1` with `contract.approval.unlisted`. (This checks allowlist membership; cryptographic approver identity requires signed commits or OpenSSH signatures verified against `--trust-root`.)
8. **Scenario H — Self-Stubbed Test Oracle (`oracle.self_stubbed`, Threat 7)**: A test feeds `d.buildOutput('found')` back into `d.check` without calling real application code → the bridge records `.drift/self-stub/<contract>` provenance in `.meta.json` and `drift gate --explain` surfaces advisory `oracle.self_stubbed` triage.
9. **Scenario I — Missing or Violated Assurance Receipts (`security.*` / `performance.*`, Threat 8)**: A contract requiring `[requires] security = ["sast"]` or `[assurance.budgets.<id>]` is evaluated without a valid receipt or with a violated receipt → both `drift gate` and `verifier/drift_verify.py` fail closed (`security.missing`, `security.violated`, `performance.missing`).
