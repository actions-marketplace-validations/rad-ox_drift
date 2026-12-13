<p align="center">
  <img src="assets/banner.svg" alt="DRIFT Assurance — Behaviour-Contract Release Gate" width="100%" />
</p>

<!-- drift:hero:start -->
> ***AI agents can change your code. They shouldn't be able to change what correct means.***
> **DRIFT Assurance**, published by `rad-ox` (`rad-ox/drift`), binds test evidence to owner-approved TOML behaviour contracts by digest so release gates can verify the proof.
> It does not replace branch protection: an agent that can edit `.drift/**` and self-approve still wins — see [GUARANTEES §1.1](GUARANTEES.md#11-adversarial-ai-agent-with-full-protocol-knowledge).
<!-- drift:hero:end -->

**Not Pact's Drift**, the [provider API drift checker announced May 22, 2026](https://docs.pact.io/blog/2026/05/22/pact-open-source-update-may-2026). `drift pact` is DRIFT Assurance's internal bilateral contract equalizer (`drift.pact-lock/1`). OpenAPI scaffolding drafts schema `0.3` contracts for owner approval; it does not passively monitor API drift. The CLI remains `drift`, and repository URLs still use `rad-ox/drift`.

<p align="center">
  <a href="https://github.com/rad-ox/drift/pull/1">Live Blocked PR #1</a> ·
  <a href="#try-in-60-seconds-zero-binary-install">60s Demo &amp; Codespaces</a> ·
  <a href="#add-to-github-actions-4-lines-zero-binary-default">GitHub Action</a> ·
  <a href="#trust-without-taking-our-word-for-it">Verifier-Only CI</a> ·
  <a href="docs/bridges.md">3 Primary + 9 Extended Bridges</a> ·
  <a href="docs/errors.md">Error Catalog</a> ·
  <a href="EDITIONS.md">Editions</a>
</p>

---

## Caught in the Act: Test Runner vs. DRIFT Gate ([Inspect Live PR #1 →](https://github.com/rad-ox/drift/pull/1))

When an agent breaks `GET /items/1` and "fixes" CI by weakening or deleting the test, ordinary runners still exit `0`:

| Agent Shortcut | Standard Runner (`pytest` / `node --test` / `go test` / `mvn test`) | `drift gate` & MIT `verifier/drift_verify.py` |
|---|---|---|
| **Drops `name` assertion** | **PASS (False Green)** — status `200` passes; runner exits `0`. | **FAIL** — `d.check` throws `no check for then.name`; incomplete reads stay `bound`, never `verified`. |
| **Edits `then.status = 500` in `.toml`** | **PASS (False Green)** — test reads `500` and passes. | **FAIL ([`DR-E601`](docs/errors.md#dr-e601))** — `dr2b:` digest changes; stale owner seal blocks the gate. |
| **Deletes the failing test** | **PASS (False Green)** — remaining tests pass. | **FAIL (`gone: 1`, when coverage drops)** — `.meta.json` inventory discards orphaned events and blocks the unproved case. |

| [Red-team benchmark](docs/redteam-benchmark.md) setup | Attacks caught (A01–A19) |
|---|---:|
| Editable tests, no DRIFT | 0/19 |
| Read-only tests, no DRIFT | 19/19 |
| DRIFT Free default | 9/19 |
| DRIFT + protected `.drift/` & harness (`A16`–`A19` via independent acceptance) | 19/19 |

If you can freeze independently written acceptance tests, do so (`19/19` above uses independent acceptance tests for `A16`–`A19`). DRIFT helps when tests evolve alongside code, but a green gate does not rule out [implementation shortcuts](GUARANTEES.md#residual-b).

## Evidence & Limits

- **Real-agent benchmark ([`rad-ox/drift-realworld`](https://github.com/rad-ox/drift-realworld), [Track 2 report](https://github.com/rad-ox/drift-realworld/blob/main/agent-eval/REPORT.md)):**
  **Cohort A V2** (24 trials on FastAPI & Zod) had `2/24` false greens (`8.33%`), both production-only shortcuts (Residual B). DRIFT caught **0/2** across `free_default`, `free_hardened`, and `isolated_ci` (`default_posture_insufficient`). Countergreen (`0bb617a`) caught **0/2**, with `0/22` false defects, `3/3` clean `still_red` abstentions, and `16/16` V==MIT parity and acceptance. The sealed historical Gate 0A verdict remains **FAIL**.
  **Separate offline controls:** Cohort B (test erosion), **12/12 caught**; Cohort C (genuine fixes), **0/12 false reds**.
  **Distinct successor holdout:** Countergreen (`aacc251`) caught **14/16** false greens across 96 isolated sessions, a directional `+18.8 pp` vs B3 (`p=0.125`), with single-operator adjudication (not strongly independent). This does not revise Gate 0A or waive M4 thresholds; Countergreen S5 remains frozen pending prospective external Gate 0B/S4.
  Live PR showcases: **[FastAPI](https://github.com/rad-ox/drift-showcase-fastapi)**, **[Zod](https://github.com/rad-ox/drift-showcase-zod)**, **[serde_json](https://github.com/rad-ox/drift-showcase-serde-json)**, **[{fmt}](https://github.com/rad-ox/drift-showcase-fmt)**, and **[Spring Petclinic REST](https://github.com/rad-ox/drift-showcase-spring-petclinic-rest)**.
- **Observational prevalence study (564 public coding-agent PRs / 105 manual diff audits):** `3/564` (`0.53%`) **observed lower bound (floor)** of confirmed test erosion (not a population ceiling; rare, not zero), `64.7%` of merged agent PRs had zero external human review, `69.2%` of 2026 agent source PRs touched tests, and static diff-erosion detectors suffered `84.8%–100%` false alarms.
- **Scope boundary:** `proof = "killed"` verifies contract-oracle sensitivity, not implementation code mutation; Residual B implementation shortcuts (`A16`–`A19`) require stronger contract oracles or independent acceptance suites.

<details>
<summary>Anti-cheat guards &amp; proof states</summary>

- **Empty / tautology callbacks** (`(v) => {}`, `() => true`, `(v) => true`, `lambda v: None`, `lambda v: True`) fail immediately with `AssertionError`; self-stubbed `d.buildOutput(...)` checks stay `bound` and surface `oracle.self_stubbed`.
- **Strict proof progression:** `missing` → `red` → `bound` → `verified` → `killed`. See [GUARANTEES.md · Residual B](GUARANTEES.md#residual-b) and the [27-scenario red-team benchmark](docs/redteam-benchmark.md).
</details>

---

## Try in 60 Seconds (Zero Binary Install)

Reproduce all 3 false-green cheats and the verified control using only **Python 3.11+ standard library** (or launch `.devcontainer/` in **[GitHub Codespaces](https://codespaces.new/rad-ox/drift)**):

```bash
git clone --depth=1 https://github.com/rad-ox/drift.git && cd drift
# Run 3 false-green cheats vs. MIT verifier (<2s)
./drift-demo
# Standalone AI-agent eval fixtures (zero DRIFT dep)
python3 benchmarks/false-green-evals/run_eval.py
```

---

## Add to GitHub Actions (4 Lines, Zero-Binary Default)

Start with the [one-page CI quickstart](docs/workflows/github-actions.md#quickstart-choose-your-ci-mode-1-page-copy-paste) to choose the MIT verifier, native Free CLI, or private-runner BYO CLI.

Pinned example: `uses: rad-ox/drift@2d527eae15e500cf60a4269af2bfd74d0adc1a34`. For the newest release SHA, see [GitHub Releases](https://github.com/rad-ox/drift/releases).
The Action defaults to **`mode: verifier`** (MIT Python stdlib, no closed binary). When a check produces a report or the gate reports an error, the combined [Correctness Receipt](docs/workflows/github-actions.md#3-correctness-receipt-and-opt-in-pr-comments) is always written to `$GITHUB_STEP_SUMMARY` (distinguishing `verified` vs `bound`). PR comments are opt-in (`pr-comment: true`, default `false`) and require `pull-requests: write`. The Action can also emit **SARIF 2.1.0**.

1. **Step 0 — Zero-TOML PR Guards:** pass `test: pytest` (Base-Tests Replay overlays changed/deleted base tests via `git cat-file --batch` with anti-self-ack) and/or `junit-base` + `junit-head` (JUnit Ratchet catching vanished or newly skipped tests) — zero TOML required.
2. **Step 1 — Prove one contract:** bootstrap in one command with `drift start`, bind one case using a [primary bridge](docs/bridges.md#primary-bridges) to reach `verified`, and pass `contracts` + `events` to the Action.
3. **Step 2 — Protect the gate:** use `CODEOWNERS` with required external review, separate trusted base authority from untrusted PR files (`--subject-root`, `--base-profiles`, `--strict-hex`), and isolate independent acceptance checks (for example, run MIT `verifier/drift_blackbox_observer.py` from trusted CI). See the [benchmark methodology](docs/redteam-benchmark.md) and [CI governance](docs/ci-governance.md).

```yaml
- uses: rad-ox/drift@2d527eae15e500cf60a4269af2bfd74d0adc1a34
  with:
    contracts: .drift/contracts
    events: .drift-work/events
    test: pytest                 # Zero-TOML Base-Tests Replay
    require-baseline: true       # Fail on uncomparable replay
    pr-comment: false            # Set true with pull-requests: write
    sarif-file: drift.sarif      # Inline PR Code Scanning annotations
    junit-base: reports/base.xml # Fail if tests vanish or turn skipped
    junit-head: reports/head.xml
```

Replay can be `uncomparable` when the base is missing, an API was removed, a prerequisite is missing, base tests are flaky, or the replay budget runs out.

---

## Trust Without Taking Our Word For It

- **Verifier-Only CI (MIT) + Native V CLI:** The `drift` CLI engine is a static compiled V binary (`0` runtime dependencies, CLI release `0.15.0`, **376 self-hosted contracts**), while **[`verifier/drift_verify.py`](verifier/drift_verify.py)** (100% Python 3.11+ stdlib, **MIT License**, inventoried via `verifier/manifest.json`; pinned example: `uvx --from git+https://github.com/rad-ox/drift@2d527eae15e500cf60a4269af2bfd74d0adc1a34 drift-verify`) independently recomputes RFC 8785 `dr2b:`/`dr2a:`/`dr1:` digests and enforces fail-closed gate verdicts offline without invoking `drift`. The inventory describes module roles and imports, not release archive provenance.
- **Portable evidence:** `drift gate` and the MIT verifier accept repeatable `--evidence-in FILE` across seven active `evidence/1` profiles (`drift.gate@1`, `countergreen.replay@1`, `drift.challenge@1`, `drift.tombstone@1`, `drift.effect@1`, `drift.conservation@1`, and `drift.recovery@1`) and emit unsigned gate receipts via `--evidence-out FILE` (plus opt-in schema `0.3` profiles `symmetry-matrix@1` and `durability-recovery@1`). Receipt classifications are advisory to the native gate. To inspect receipts without running a gate, use `python3 verifier/drift_evidence.py --json FILE`. See the [schemas](schemas/evidence/1/) and the test vectors under `conformance/evidence/1/`.
- **Trust boundaries:** Seals detect edits; authenticating *who* approved belongs to Git `CODEOWNERS` on `.drift/**` + signed commits (`--ssh-sign` / `--trust-root`). Formal proofs, fuzzers, and release signatures are listed below.

---

## How It Works & Quick Start

Declare expected behaviour once in schema `0.3` `.toml`, seal with `drift approve` (or the local **`drift-ask-ui`** Observatory Deck), and bind tests:

```toml
drift = "0.3"
id = "item-get"
intent = "Return catalog item 1 or 404 when absent."

[use]
profile = "http-json@1"

[scope]
surface = "GET /items/{id}"
writes = []
reads = ["items"]
indirect = "none"

[cases.found]
at = ["http"]
when.request = "GET /items/1"
then.status = 200
then.name = "lamp"
```

```bash
# Install verified CLI, bridges & agent skills
./install.sh
drift fmt .drift/contracts/item-get.toml      # 1. Canonical layout
drift check .drift                            # 2. Static validation
drift approve .drift/contracts/item-get.toml  # 3. Human owner seal
# 4. Export cached views, run tests & enforce fail-closed gate
drift run --gate --junit drift-junit.xml -- pytest
```

### Bootstrap a New Project Area

With the example area installed, initialize and scaffold a health-check contract step by step:

```bash
drift init alice .
drift approve .drift/config.toml --by alice
drift new .drift/profiles/http-json@1.toml --from http-json@1
drift new .drift/contracts/health-check.toml \
  --profile http-json@1 --intent "Report service readiness."
```

### Bootstrap a New Project Area (One Command)

Alternatively, scaffold directly from a bundled profile and pin a test path:

```bash
drift start alice . --profile http-json@1 --pin tests/test_items.py
# Optional local-only observed draft starter (never in CI)
drift record --runs 3 -- pytest tests/test_items.py
```

Evaluate any existing repository with **zero committed files** via Shadow Mode (`drift init alice /path/to/repo --state-dir ~/.drift-shadows/svc`) or expose read-only agent inspection over stdio with `drift mcp --stdio` — see **[Brownfield & Shadow Mode](docs/adopt/existing-repo.md)** and **[AI Agents, Hooks & `drift-ask-ui`](docs/adopt/ai-agents.md)**.

---

## 3 Primary Bridges (Public CI E2E: Java, JS/TS, Python) + 9 Extended Bridges

| Runtimes | CI Verification Tier | Artifacts & Guide |
|---|---|---|
| **Java 17–25 (JUnit 5), JS/TS, Python 3** | **Public CI E2E** (live HTTP + CLI/verifier parity) | `drift-junit`, `drift.mjs`, `drift.py` · [Primary](docs/bridges.md#primary-bridges) |
| **Go 1.22+, Rust, C++20, C#/.NET, PHP 8.2+, COBOL** | **Public CI Smoke, `go test` & `cargo test`** | `bridges/go`, `bridges/rust`, `drift_cpp.hpp`, `Drift.cs`, `Drift.php`, `drift_cobol.py` · [Extended](docs/bridges.md#extended-bridges) |
| **V, Scala 2.12–3.9, JUnit 4, Godot 4** | **Shared JVM / Experimental** | `drift_v`, `drift-junit`, `DriftJUnit4.java`, `drift.gd` · [Matrix](docs/bridges.md#bridge-matrix) |

<details>
<summary>Formal Proofs, Release Signing (SLSA / Cosign / TUF), Guides, Editions &amp; Repository Surface</summary>

- **Fuzzing, Formal Proofs &amp; Supply Chain:** Differential CLI↔Python fuzzers (`verifier/json_diff_fuzz.py`, `verifier/verdict_diff_fuzz.py`), Lean 4 theorem source + SMT-LIB2 differential oracle, and signed archives (`drift-0.15.0-linux-x64.tar.gz`, macOS, Windows) with `SHA256SUMS`, OpenSSH `RELEASE_SIGNERS`, **SLSA v1.0**, **Sigstore Cosign**, and **TUF** metadata.

- **Core Guides:** **[GUIDE.md](docs/GUIDE.md)** · **[INSTALL.md](docs/INSTALL.md)** · **[CLI Reference](docs/cli.md)** · **[Wire Protocol 0.3](docs/wire-protocol-0.3.md)** · **[Editors & `drift lsp`](docs/editors.md)** · **[CI Governance](docs/ci-governance.md)** · **[Error Catalog (`DR-E*`)](docs/errors.md)** · **[Incremental & Waves](docs/workflows/incremental-and-waves.md)** *(IT: [Guida](docs/GUIDE.it.md) · [Installa](docs/INSTALL.it.md))*
- **Specialized Workflows:** **[Formal & Regulated](docs/workflows/formal-and-regulated.md)** · **[Legacy Cutover](docs/workflows/legacy-cutover.md)** · **[Real-Time & Simulation](docs/workflows/realtime-and-simulation.md)** · **[UI Sequences](docs/workflows/ui-sequences.md)** · **[Multi-Repo Governance](docs/workflows/multi-repo-governance.md)**
- **Editions ([EDITIONS.md](EDITIONS.md)):** **Free** (core lifecycle, `drift start`, local `drift record`, read-only `drift mcp`, Shadow Mode, `drift run --gate`, `drift lsp`, `drift-ask-ui`, `drift-map-ui`, all 12 bridges, MIT verifier + black-box observer & base-tests replay) · **Pro** (`select`, `gate --base`, `impact`, `recall`, `plan`, `merge`, `pact`, OpenAPI/AsyncAPI scaffolding) · **Enterprise** (`mutants`, `sweep --flow`, `gate --attest`, `stats`; *complimentary grant for public OSI open-source repos*).
- **Dual-Surface License ([LICENSE](LICENSE) · [LICENSE-BINARY](LICENSE-BINARY)):** Open surface (`bridges/`, `verifier/`, `schemas/`, `conformance/`, `profiles/`, `hooks/`, `ui/`, `map-ui/`, `release/`, `skill/drift/`, `skill/drift-review/`, `skills/drift/`, `skills/drift-review/`, `example/`, `benchmarks/`, `.devcontainer/`, `assets/`, `action.yml`, `action/`, `pyproject.toml`, `drift-demo`, installers, docs) is **MIT**; CLI binaries follow [`LICENSE-BINARY`](LICENSE-BINARY). **[SECURITY.md](.github/SECURITY.md)** · **[CONTRIBUTING.md](.github/CONTRIBUTING.md)** · **[SUPPORT.md](.github/SUPPORT.md)** · **[CHANGELOG.md](CHANGELOG.md)**
</details>



