<p align="center">
  <img src="assets/banner.svg" alt="DRIFT Assurance — Behaviour-Contract Release Gate" width="100%" />
</p>

<!-- drift:hero:start -->
> ***AI agents can change your code. They shouldn't be able to change what correct means.***
> **DRIFT Assurance** (`rad-ox/drift`) binds your test runs to owner-approved behaviour contracts so an agent cannot pass CI by quietly weakening or deleting assertions.
> It complements branch protection rather than replacing it — see [GUARANTEES §1.1](GUARANTEES.md#11-adversarial-ai-agent-with-full-protocol-knowledge).
<!-- drift:hero:end -->

<p align="center">
  <a href="https://github.com/rad-ox/drift/pull/1">Live Blocked PR #1</a> ·
  <a href="#try-in-60-seconds-zero-binary-install">60s Demo</a> ·
  <a href="#how-it-works--quick-start">Quick Start</a> ·
  <a href="#add-to-github-actions-4-lines-zero-binary-default">GitHub Action</a> ·
  <a href="#evidence--limits">Evidence &amp; Limits</a> ·
  <a href="docs/bridges.md">12 Bridges</a> ·
  <a href="EDITIONS.md">Editions</a> ·
  <a href="#explore-the-rad-ox-assurance-suite">Suite</a>
</p>

---

## Try in 60 Seconds (Zero Binary Install)

Reproduce all 3 false-green cheats and the verified control using only **Python 3.11+ standard library** (or open **[GitHub Codespaces](https://codespaces.new/rad-ox/drift)**):

```bash
git clone --depth=1 https://github.com/rad-ox/drift.git && cd drift
# Run 3 false-green cheats vs. MIT verifier (<2s)
./drift-demo
# Standalone AI-agent eval fixtures (zero DRIFT dep)
python3 benchmarks/false-green-evals/run_eval.py
```

---

## Caught in the Act: Test Runner vs. DRIFT Gate ([Inspect Live PR #1 →](https://github.com/rad-ox/drift/pull/1))

When an agent breaks `GET /items/1` and "fixes" CI by weakening or deleting the test, ordinary runners still exit `0`:

| Agent Shortcut | Standard Runner | `drift gate` &amp; MIT Verifier |
|---|---|---|
| **Drops `name` assertion** | **PASS (False Green)** — status `200` passes; runner exits `0`. | **FAIL** — incomplete checks stay `bound`, never `verified`. |
| **Edits `then.status = 500`** | **PASS (False Green)** — test reads `500` and passes. | **FAIL ([`DR-E601`](docs/errors.md#dr-e601))** — contract digest changes; stale owner seal blocks the gate. |
| **Deletes the failing test** | **PASS (False Green)** — remaining tests pass. | **FAIL (`gone: 1`)** — inventory discards orphaned events and blocks unproved cases when coverage drops. |

<details>
<summary>Red-team benchmark (A01–A19) &amp; anti-cheat proof states</summary>

| [Red-team benchmark](docs/redteam-benchmark.md) setup | Attacks caught (A01–A19) |
|---|---:|
| Editable tests, no DRIFT | 0/19 |
| Read-only tests, no DRIFT | 19/19 |
| DRIFT Free default | 9/19 |
| DRIFT + protected `.drift/` &amp; harness (`A16`–`A19` via independent acceptance) | 19/19 |

- **Empty / tautology callbacks** (`(v) => {}`, `() => true`, `lambda v: None`, `lambda v: True`) fail immediately; self-stubbed checks stay `bound` (`oracle.self_stubbed`).
- **Proof progression:** `missing` → `red` → `bound` → `verified` → `killed`. If you can freeze independently written acceptance tests, do so; DRIFT helps when tests evolve alongside code ([Residual B](GUARANTEES.md#residual-b)).
</details>

---

## How It Works &amp; Quick Start

<p align="center">
  <img src="assets/workflow.svg" alt="DRIFT 4-Stage Verification Pipeline" width="100%" />
</p>

Declare expected behaviour once in schema `0.3` TOML, seal it with `drift approve`, and bind your tests:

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
# Install verified CLI, bridges & agent skills (all-in-one)
./install.sh
# Or install pure Agent Skills via skills.sh (then run ./install.sh or sh install-cli.sh for the binary)
npx skills add rad-ox/drift
drift fmt .drift/contracts/item-get.toml      # 1. Canonical layout
drift check .drift                            # 2. Static validation
drift approve .drift/contracts/item-get.toml  # 3. Human owner seal
# 4. Export cached views, run tests & enforce fail-closed gate
drift run --gate --junit drift-junit.xml -- pytest
```

Bootstrap a new area in one command (or evaluate any existing repo with zero committed files via **[Shadow Mode](docs/adopt/existing-repo.md)**):

```bash
drift start alice . --profile http-json@1 --pin tests/test_items.py
# Optional local-only observed draft starter (never in CI)
drift record --runs 3 -- pytest tests/test_items.py
```

---

## Add to GitHub Actions (4 Lines, Zero-Binary Default)

Defaults to **`mode: verifier`** (MIT Python stdlib, no closed binary) and writes the receipt to `$GITHUB_STEP_SUMMARY` ([one-page CI quickstart](docs/workflows/github-actions.md#quickstart-choose-your-ci-mode-1-page-copy-paste)). Latest SHA: [GitHub Releases](https://github.com/rad-ox/drift/releases).

```yaml
- uses: rad-ox/drift@bafb282058f82bfe97f005049395293fbc37caaa # v0.16.2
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

Protect `.drift/**` with `CODEOWNERS` and required external review ([CI governance](docs/ci-governance.md)).

---

## 3 Primary Bridges + 9 Extended Bridges

| Runtimes | CI Tier | Guide |
|---|---|---|
| **Java 17–25 (JUnit 5), JS/TS, Python 3** | **Public CI E2E** (live HTTP + CLI/verifier parity) | [Primary](docs/bridges.md#primary-bridges) |
| **Go 1.22+, Rust, C++20, C#/.NET, PHP 8.2+, COBOL** | **Public CI Smoke / `go test` / `cargo test`** | [Extended](docs/bridges.md#extended-bridges) |
| **V, Scala 2.12–3.9, JUnit 4, Godot 4** | **Shared JVM / Experimental** | [Matrix](docs/bridges.md#bridge-matrix) |

---

## Trust &amp; Independent Verifier

- **Open MIT Verifier + Native V CLI:** Static compiled V binary (`drift`, `0` runtime deps, CLI release `0.16.2`, **376 self-hosted contracts**) paired with MIT Python stdlib [`verifier/drift_verify.py`](verifier/drift_verify.py) (`uvx --from git+https://github.com/rad-ox/drift@bafb282058f82bfe97f005049395293fbc37caaa drift-verify` — `v0.16.2`), which recomputes `dr2b:`/`dr2a:`/`dr1:` digests offline without running `drift`.
- **Portable receipts:** Supports repeatable `--evidence-in FILE` / `--evidence-out FILE` across `evidence/1` profiles ([schemas](schemas/evidence/1/), `python3 verifier/drift_evidence.py --json FILE`).

## Evidence & Limits

- **Real-agent benchmark ([`rad-ox/drift-realworld`](https://github.com/rad-ox/drift-realworld), [Track 2 report](https://github.com/rad-ox/drift-realworld/blob/main/agent-eval/REPORT.md)):**
  **Cohort A V2** (24 trials on FastAPI &amp; Zod) had `2/24` false greens (`8.33%`), both production-only shortcuts (Residual B). DRIFT caught **0/2** across `free_default`, `free_hardened`, and `isolated_ci` (`default_posture_insufficient`). Countergreen (`0bb617a`) caught **0/2**, with `0/22` false defects, `3/3` clean `still_red` abstentions, and `16/16` V==MIT parity and acceptance. The sealed historical Gate 0A verdict remains **FAIL**.
  **Separate offline controls:** Cohort B (test erosion), **12/12 caught**; Cohort C (genuine fixes), **0/12 false reds**.
  **Distinct successor holdout:** Countergreen (`aacc251`) caught **14/16** false greens across 96 isolated sessions, a directional `+18.8 pp` vs B3 (`p=0.125`), with single-operator adjudication (not strongly independent). This does not revise Gate 0A or waive M4 thresholds; Countergreen S5 remains frozen pending prospective external Gate 0B/S4.
  Live PR showcases: **[FastAPI](https://github.com/rad-ox/drift-showcase-fastapi)** · **[Zod](https://github.com/rad-ox/drift-showcase-zod)** · **[serde_json](https://github.com/rad-ox/drift-showcase-serde-json)** · **[{fmt}](https://github.com/rad-ox/drift-showcase-fmt)** · **[Spring Petclinic REST](https://github.com/rad-ox/drift-showcase-spring-petclinic-rest)**.
- **Prevalence study (564 agent PRs / 105 diff audits):** `3/564` (`0.53%`) **observed lower bound (floor)** of confirmed test erosion, `64.7%` merged with zero external review, `69.2%` of 2026 agent PRs touched tests, and static diff detectors had `84.8%–100%` false alarms.
- **Scope boundary:** `proof = "killed"` verifies contract-oracle sensitivity, not implementation mutation; Residual B shortcuts require stronger oracles or independent acceptance suites.

> <sub>**Disambiguation:** **Not Pact's Drift**, the [provider API drift checker announced May 22, 2026](https://docs.pact.io/blog/2026/05/22/pact-open-source-update-may-2026). `drift pact` is DRIFT Assurance's internal bilateral contract equalizer (`drift.pact-lock/1`); OpenAPI scaffolding drafts schema `0.3` contracts for owner approval and does not passively monitor API drift. CLI: `drift` · Repo: `rad-ox/drift`.</sub>

<details>
<summary>Formal Proofs, Release Signing, Guides, Editions &amp; Licensing</summary>

- **Supply Chain &amp; Proofs:** Differential fuzzers (`verifier/verdict_diff_fuzz.py`), Lean 4 + SMT-LIB2 oracles, signed archives (`SHA256SUMS`, OpenSSH `RELEASE_SIGNERS`, **SLSA v1.0**, **Sigstore Cosign**, **TUF**).
- **Guides:** **[GUIDE.md](docs/GUIDE.md)** · **[INSTALL.md](docs/INSTALL.md)** · **[CLI Reference](docs/cli.md)** · **[Wire 0.3](docs/wire-protocol-0.3.md)** · **[Editors &amp; LSP](docs/editors.md)** · **[AI Agents &amp; UI](docs/adopt/ai-agents.md)** · **[Error Catalog](docs/errors.md)** · **[Waves](docs/workflows/incremental-and-waves.md)** *(IT: [Guida](docs/GUIDE.it.md) · [Installa](docs/INSTALL.it.md))*
- **Workflows:** **[Formal](docs/workflows/formal-and-regulated.md)** · **[Legacy Cutover](docs/workflows/legacy-cutover.md)** · **[Real-Time](docs/workflows/realtime-and-simulation.md)** · **[UI Sequences](docs/workflows/ui-sequences.md)** · **[Multi-Repo](docs/workflows/multi-repo-governance.md)**
- **Editions ([EDITIONS.md](EDITIONS.md)):** **Free** (core lifecycle, Shadow Mode, `drift lsp`, `drift-ask-ui`, all 12 bridges, MIT verifier) · **Pro** (`select`, `impact`, `recall`, `plan`, `merge`, `pact`, OpenAPI/AsyncAPI) · **Enterprise** (`mutants`, `sweep --flow`, `gate --attest`, `stats`; *free grant for public OSS*).
- **Dual-Surface License ([LICENSE](LICENSE) · [LICENSE-BINARY](LICENSE-BINARY)):** Open surface (`bridges/`, `verifier/`, `schemas/`, `conformance/`, `profiles/`, `hooks/`, `ui/`, `map-ui/`, `release/`, `skill/drift/`, `skill/drift-review/`, `skills/drift/`, `skills/drift-review/`, `example/`, `benchmarks/`, `.devcontainer/`, `assets/`, `templates/`, `action.yml`, `action/`, `pyproject.toml`, `drift-demo`, installers, docs) is **MIT**; CLI binaries follow [`LICENSE-BINARY`](LICENSE-BINARY). **[SECURITY](.github/SECURITY.md)** · **[CONTRIBUTING](.github/CONTRIBUTING.md)** · **[SUPPORT](.github/SUPPORT.md)** · **[CHANGELOG](CHANGELOG.md)**
</details>

---

## Explore the `rad-ox` Assurance Suite

Each tool works standalone with zero cross-dependencies:

<table>
  <tr>
    <td align="center" valign="top" width="16.6%"><img src="assets/icon.svg" width="36" height="36" alt="DRIFT" /><br /><strong>DRIFT</strong><br /><sub><em>You are here</em></sub></td>
    <td align="center" valign="top" width="16.6%"><a href="https://github.com/rad-ox/countergreen"><img src="https://raw.githubusercontent.com/rad-ox/countergreen/main/assets/icon.svg" width="36" height="36" alt="Countergreen" /><br /><strong>Countergreen</strong></a><br /><sub>Green-PR review</sub></td>
    <td align="center" valign="top" width="16.6%"><a href="https://github.com/rad-ox/assertide"><img src="https://raw.githubusercontent.com/rad-ox/assertide/main/assets/icon.svg" width="36" height="36" alt="Assertide" /><br /><strong>Assertide</strong></a><br /><sub>Claim checks</sub></td>
    <td align="center" valign="top" width="16.6%"><a href="https://github.com/rad-ox/keelpin"><img src="https://raw.githubusercontent.com/rad-ox/keelpin/main/assets/icon.svg" width="36" height="36" alt="Keelpin" /><br /><strong>Keelpin</strong></a><br /><sub>Upgrade locks</sub></td>
    <td align="center" valign="top" width="16.6%"><a href="https://github.com/rad-ox/riskweir"><img src="https://raw.githubusercontent.com/rad-ox/riskweir/main/assets/icon.svg" width="36" height="36" alt="Riskweir" /><br /><strong>Riskweir</strong></a><br /><sub>Stat eval gate</sub></td>
    <td align="center" valign="top" width="16.6%"><a href="https://github.com/rad-ox/tarebeam"><img src="https://raw.githubusercontent.com/rad-ox/tarebeam/main/assets/icon.svg" width="36" height="36" alt="Tarebeam" /><br /><strong>Tarebeam</strong></a><br /><sub>Skill evals</sub></td>
  </tr>
</table>



