# DRIFT Assurance Editions: Free, Pro & Enterprise

<p align="center">
  <img src="assets/logo.svg" alt="DRIFT Logo" width="120" />
</p>

DRIFT Assurance (`rad-ox/drift`) is packaged into three progressive editions—**Free**, **Pro**, and **Enterprise**—across Linux (`x86_64`), macOS (`arm64` Apple Silicon and `x86_64` Intel), and Windows (`x86_64`).

`drift pact` is DRIFT Assurance's internal bilateral contract equalizer (`drift.pact-lock/1`), not Pact's Drift ([provider API drift checker, May 22, 2026](https://docs.pact.io/blog/2026/05/22/pact-open-source-update-may-2026)). CLI commands still use `drift`, and repository URLs still use `rad-ox/drift`.

Every edition is a **self-contained standalone package**: it ships the CLI, the agent skills for that tier, all language bridges (`drift-junit` for Java & Scala/MUnit, `drift-maven-plugin`, `drift.mjs`, `drift.py`, `bridges/go`, `bridges/v/drift_v`, `bridges/rust` / `drift_rust`, `Drift.php`, `drift_cobol.py`, `drift_cpp.hpp`, `Drift.cs`, `drift.gd`, and `bridges/legacy/junit4/DriftJUnit4.java`), MIT CI & governance companions (`verifier/drift_sarif.py`, `verifier/drift_sarif_ingest.py`, `verifier/drift_profile_lock.py`, `verifier/drift_junit_ratchet.py`, `drift-demo`), starter profiles (`profiles/`), editor JSON Schemas, and agent hooks in one step.

All editions include `drift` and `drift-review`. Pro and Enterprise add `drift-fleet` and `drift-recall`; `drift-pro` and `drift-enterprise` are explicit compatibility aliases, not separate workflows.

The [guide](docs/GUIDE.md) uses **contract/profile/config schema `0.3`**: code bindings live in `[bind]`, obligations in `[assurance]`, and owner approval has independent `dr2b:` / `dr2a:` seals (`keys.allow` / `keys.forbid`, `eq` + `tol`, and `peer.balance`). For the auto-generated CLI usage and flag syntax of every command, see **[docs/cli.md](docs/cli.md)**.

---

## 1. Philosophy of the Three Tiers

| Edition | Target Audience | Core Value |
|---|---|---|
| **DRIFT Free** (`drift`) | Individual developers, open-source maintainers, and teams adopting Specification-Driven Development | • **Lifecycle & Shadow Mode**: Draft, format (`--sync-vocab` with domain-separated `dr2b:`/`dr2a:` digests), check, diff, review, approve (`--reviewed`, `--ssh-sign`, `--sig-out`), export views, and adopt zero-footprint via `--state-dir` / `--unshadow` (`verifier/drift_shadow_junit.py`).<br>• **12 Polyglot Bridges**: Bind Java/Scala/JUnit 4/Node/Python/Go/Rust/V/C++/C#/GDScript/PHP/COBOL tests (`drift.observation/1` lossless observations & kernel COBOL copybook decode, `drift.bridge-session/1` supervisor sessions, recursive `keys.allow`/`keys.forbid`, `not_in`, `eq` + `tol.abs`/`tol.rel`, `peer.balance`, `checkFrame`, `checkLogSink`, `checkAdverse`).<br>• **Assurance & Gate**: Verify `[invariants]`, `[assurance.guards]`, `[assurance.risks]`/`[assurance.controls]` (`*.study.json`, `*.evaluation.json`, detached `.sig.json`), `[assurance.budgets.<id>]` (`--measurements`), `*.security.json`, `drift.sim-receipt/1`, and `[assurance.formal.<id>]` (`*.formal.json` / `*.model.json`) receipts at the release gate. |
| **DRIFT Pro** (`drift-pro`) | Fast-moving engineering teams and multi-agent workflows | • **Incremental Selection & Reuse**: Change-based test & budget selection (`select --plan`, `--cmd`), automatically populated local cache for area advisories and Git-blob source facts, and bounded proof/performance/security reuse (`gate --base`, `--security-lock`).<br>• **Graph, Waves & `@recall`**: Blast-radius (`impact`), wave DAG scheduling (`plan`, `--overlaps <compact\|pairs>`), `@recall` context capsules (`recall`), and 3-way semantic contract merge (`merge`).<br>• **Scaffolding & Baseline Review**: OpenAPI 3.2/AsyncAPI/WSDL/copybook/runtime-trace scaffolding (`new --openapi`, `--asyncapi`, `--wsdl`, `--copybook`, `--from-upstream`) and baseline delta, rename pairing & leading-indicator reviews (`review --base`, `review --measurements`). |
| **DRIFT Enterprise** (`drift-enterprise`) | Regulated, mission-critical, and large-scale multi-service organizations *(plus public open-source maintainers via complimentary grant)* | • **Mutation Proofs**: Contract and seam mutation testing with configurable `[policy].priority_weights` (`mutants`, `proof = "killed"`).<br>• **Signed Attestations & CI Reports**: Cryptographic gate attestations with performance, security, regulated & OpenSSH signature bundles (`gate --attest`, `--ssh-sign`, `--trust-root`) plus JUnit XML CI reports (`gate --as junit`).<br>• **Fleet Audits & Analytics**: Fleet dataflow, `L0–L3` causal execution coupling, FSM/Saga, AsyncAPI epoch, budget & security boundary audits (`sweep --flow --simplify --promote`) and multi-version analytics (`stats --churn-list`). |

> **DRIFT for Open Source (Complimentary Enterprise Grant):** Owners and maintainers of public OSI-licensed open-source repositories can request a free **DRIFT Enterprise** license for their open-source projects by opening a GitHub Issue on [`rad-ox/drift`](https://github.com/rad-ox/drift/issues/new?template=oss_grant.yml) titled `"[OSS Grant] <owner/repo>"` with the repository URL (see Part III, Section 2 of [`LICENSE-BINARY`](LICENSE-BINARY)). For commercial or team pilot inquiries, use the separate [Pilot & Commercial Inquiry form](https://github.com/rad-ox/drift/issues/new?template=commercial_pilot.yml).

---

## 2. Complete Command & Option Matrix

### Standalone CLI Commands

| Command | Free | Pro | Enterprise | Description |
|---|:---:|:---:|:---:|---|
| `drift init` | ✅ | ✅ | ✅ | Initialize an area configuration (`.drift/config.toml` with default `proof = "verified"` and observations active by default, optional `--bound` for shadow/JUnit onboarding, optional `.taplo.toml` via `--taplo`, external shadow state via `--state-dir` / `--unshadow`, promote shadow state via `--graduate`, adopt a clean-room grant via `--grant <dir>`, or onboard a bilateral pact via `--pact <lock.json>`) |
| `drift start` | ✅ | ✅ | ✅ | One-command local bootstrap emitting `.drift/config.toml`, materialized bundled starter profile (`library-api@1` default, or `--profile <http-json@1\|cli-command@1\|event-worker@1\|library-api@1>`), and canonical unapproved starter contract (`then = "todo"`, optional `--pin <test>`) with always-on next-step hints |
| `drift new` | ✅ | ✅ | ✅ | Scaffold a new contract or profile |
| `drift case` | ✅ | ✅ | ✅ | Append draft cases to an existing contract (`case add`; `--from-intent` and `--unbound-vocab` in **Pro**) |
| `drift check` | ✅ | ✅ | ✅ | Static validation of schema `0.3` contracts, profiles, `[concepts]`, `[invariants]`, `[assurance.guards]` (`forbid_touched`), `[assurance.risks]`/`[assurance.controls]`, `[assurance.cutover]`, `[assurance.budgets.<id>]`, `[requires].security`, `[requires].budgets`, `[requires].budget_metrics`, `[assurance.formal.<id>]`, UI surfaces, and `.drift/config.toml` |
| `drift status` | ✅ | ✅ | ✅ | Compact summary of area approval and proof states (`--detail summary\|guided`) |
| `drift show` | ✅ | ✅ | ✅ | Export resolved contract views (`--as json\|text\|md`, `--detail full`, `--out`; `--boundary` in **Pro**) |
| `drift export` | ✅ | ✅ | ✅ | Export contract views (`export views` in **Free**; `export boundary` and `export grant` in **Pro**) |
| `drift fmt` | ✅ | ✅ | ✅ | Canonical TOML formatter (`--check`, `--diff`, `--sync-vocab`) |
| `drift diff` | ✅ | ✅ | ✅ | Structural, semantic, and `--behavior` (2-file guarantee) diff between two contracts |
| `drift approve` | ✅ | ✅ | ✅ | Owner approval seal (`--by OWNER`, `--pin-sources`, `--reviewed --expect-review`, `--ssh-sign`, `--sig-out`) |
| `drift run` | ✅ | ✅ | ✅ | Export canonical `DRIFT_RESOLVED` views atomically, prepare `DRIFT_EVENTS` without deleting shards, execute `<cmd>` directly with live stdio (`-- <cmd> [args...]`), and optionally chain `drift gate` on exit `0` (`--gate`) |
| `drift bridge` | ✅ | ✅ | ✅ | Certify polyglot test bridges as standalone black-box executables (`bridge certify --capabilities <caps.json> [--with-verifier] [--timeout-ms <N>] -- <adapter-cmd> [args...]`) against an embedded `drift.bridge-plan/2` corpus by rejudging actual emitted shards and sidecars across `L0`/`L1`/`L2` and `strict_when` (`drift.bridge-certification/1`) |
| `drift-ask-ui` | ✅ | ✅ | ✅ | Zero-daemon decision and snapshot-approval broker on channel-agnostic surface contract `/2` (`drift.ui-surface/1`, compact GLANCE delta card, `step_up`, partial-group sealing; native WPF on Windows/WSL2, `127.0.0.1` loopback deck on macOS/Linux, `--on\|--off\|--status`, automatic CLI fallback; opt-in Pro `[ui.passkey]` ES256 step-up and `[ui.predict]` pre-reveal draft handoff) |
| `drift eval` | ✅ | ✅ | ✅ | Judge `drift.observation/1` envelopes (one object, or JSONL from a file or `-`) against one case, `<id>#<case>`, with the kernel oracle; read-only, exit 0 / 1 / 2, emits no proof event |
| `drift record` | ✅ | ✅ | ✅ | Opt-in local observation trace producer (`record [--out FILE] [--runs N] [--profile REF] [--redact RE...] -- <cmd> [args...]`) with pre-write secret redaction, multi-run stability demotion (`keys.allow`/`tol`), `drift eval` compatibility, and fail-closed refusal under `CI=true` / `GITHUB_ACTIONS=true` |
| `drift map` | ✅ | ✅ | ✅ | Pure-read contract/area flow maps (`drift.flow-map/1`), sanitizer-hardened `--as mermaid` (`flowchart TD/LR`, `stateDiagram-v2`, `sequenceDiagram`), typed `map focus` (`drift.focus/1`), Enterprise `map walk` (`drift.flow-walk/1`), and `--what-if` in-memory overlays |
| `drift-map-ui` | ✅ | ✅ | ✅ | Isolated offline loopback SVG flow explorer (`install/map-ui/`, separate from `drift-ask-ui`, zero approval authority) with layered routed links, pan/zoom, search, link inspector, on-map Walk stepping, CLI-backed Copia Mermaid, and stdout `drift.focus/1` emission |
| `drift-demo` | ✅ | ✅ | ✅ | Self-contained 60-second live false-green showcase (`install/demo/drift-demo` & MIT `verifier/drift_demo.py`), reproducing dropped assertions, unapproved `.toml` edits, and deleted tests against the open MIT verifier |
| `drift explain` | ✅ | ✅ | ✅ | Detailed cause and remediation for any `DR-E*` code, reason token, sweep check, external envelope, or active policy posture (`explain policy [--json]`, `--list [codes\|reasons\|checks\|operators\|envelopes]`, `--example`) |
| `drift doctor` | ✅ | ✅ | ✅ | Read-only diagnosis of the area: edition, config approval, approvers, profiles, contracts, resolved events, `DRIFT_*` variable names, merge driver and operational log |
| `drift hook` | ✅ | ✅ | ✅ | Single-process native lifecycle hook (`hook <session\|prompt\|stop\|notify>`) reading host JSON payloads on `stdin` across POSIX, WSL2, and Windows |
| `drift completion` | ✅ | ✅ | ✅ | Print a shell completion script (`bash`, `zsh`, `fish`, `pwsh`) generated from the option registry of the edition |
| `drift lsp` | ✅ | ✅ | ✅ | Native read-only LSP 3.17 stdio server for `.drift/**/*.toml` with diagnostics using unsaved profiles, document and workspace navigation, contextual completion, safe code actions, and explicit canonical formatting |
| `drift mcp` | ✅ | ✅ | ✅ | Experimental read-only MCP stdio server (newline-delimited JSON-RPC 2.0) exposing four confined tools (`drift_status`, `drift_eval`, `drift_explain`, `drift_review_delta`) with untrusted-data framing and zero approval authority |
| `drift version` | ✅ | ✅ | ✅ | Print CLI version, schema version, digest algorithm, and build ID (`--json` adds editions and capabilities) |
| `drift select` | — | ✅ | ✅ | Change-based test and performance-budget selection (`--plan`, `--cmd`, `--build-graph-base` / `--build-graph`, `[runners.<id>]`, `[policy].uncovered`) across JVM (Java/Scala), JS, Python, V, Rust, C++, C#, GDScript, PHP, COBOL, and Pug/Sass/CSS graphs |
| `drift impact` | — | ✅ | ✅ | Blast radius, lexical query, and transitive dependency graph |
| `drift plan` | — | ✅ | ✅ | Wave DAG scheduling, `what_if` cuts, default `--overlaps <compact\|pairs>` hyperedge overlaps, `--active` non-completed wave projection, `--compile-edges` & `--build-graph <file>` compile-order staging, `--pack <group\|ready\|all\|speculative>` worker bundles, `--pack-base <file>` backscatter delta packs, `--staffing <file>` agent-pool, `verify_slots`, and opt-in `[andon]` role token-bucket sizing (`schedule.staffing`), `--certificates <file>` (`drift.certificate/1` proof bundle), and pure-read pre-review slice verification (`--verify-slice <pack.json> --base <ref> [--head <ref>] [--frozen <glob>...]`, `drift.slice-verification/1`) |
| `drift recall` | — | ✅ | ✅ | Symbolic context capsules (`recall query`, marking drifted conditional dead-ends `[due]` and drifted incident anchors `[stale_anchor]`, opt-in `--max-degraded-lenses <N>` over-compression guard and `--lens-diagnostics` per-clause accounting), ring maintenance (`recall sync`), and atomic finding capture (`recall record <id> [--dead-end TEXT [--revisit-if ANCHOR...] | --incident TEXT --incident-scope SCOPE --expires UTC --anchor ANCHOR... [--incident-id ID] [--redact PAT...]] [--retire MATCH] [--shared]`) across code and `#<Type>.<method>` / `#<mixin>` anchors |
| `drift pact` | — | ✅ | ✅ | Bilateral contractual equalizer across peer areas (`pact offer`, `pact equalize` incl. opt-in `--ledger-left`/`--ledger-right`/`--conserve-out` finite-multiset conservation receipts, `pact seal`, `pact ack` over blind `drift.pact-offer/1` and `drift.pact-lock/1` seam envelopes) |
| `drift merge` | — | ✅ | ✅ | Three-way structural and semantic TOML contract merge (`--out FILE\|-` previews or redirects the result) |
| `drift mutants` | — | — | ✅ | Generate synthetic contract mutants (`--out`, `--when`, `--pairs`, `--budget` with `[policy].priority_weights`, `--detail summary`) |
| `drift stats` | — | — | ✅ | Area footprint, risk radar, `--density` per-resource cost-per-verified-obligation (`C/U`) telemetry, `--calibrate` (`--as-of`) empirical wave lead-time & rework calibration, `--marginal-value <file>` advisory marginal-value report from deduplicated external ablation runs (`auto_retire_permitted = false`), `--churn-list` and `--since` carve-out hotspots & `churn.coupled_contracts` co-change pairs, `--detail summary`, and multi-version benchmark comparison |

`drift mutants` performs **contract/oracle clause mutation**, not application source-code mutation. Its campaign checks whether bound tests reject altered or weakened `then` clauses (and `when` clauses with `--when`). Even a 100% kill rate only covers the contract mutants tested; it does not rule out unasserted implementation bugs or shortcuts. Counterfactual source and suite adequacy reviews, such as Countergreen, complement DRIFT by asking which incorrect implementations could still pass.

### Hybrid Commands (Tiered by Subcommand or Option)

Several core commands belong to **DRIFT Free** in their standard usage and unlock advanced subcommands or flags in **Pro** and **Enterprise**:

| Command | Free Usage | Pro Subcommands / Options | Enterprise Subcommands / Options |
|---|---|---|---|
| `drift case` | `drift case add <file> [<id>] --ask <text> [--blocks <phase>]` | `--from-intent`, `--unbound-vocab`, `--from-signal <file>`, `--deployment <file>` | *(all Pro options)* |
| `drift export` | `drift export views [<path>...] --out <dir>` | `drift export boundary [<path>...] --out <file> [--area ...] [--openapi ... \| --asyncapi ... \| --wsdl ... \| --copybook ...]`, `drift export grant [<path>...] --policy <file> [--out <dir> \| --dry-run] [--ssh-sign <key>] [--json]` | *(all Pro options)* |
| `drift review` | `drift review <path> [--brief] [--as json\|packet\|summary] [--tier 0\|1\|2] [--detail full\|summary\|guided]` | `--base <ref>` (`contract_change = "renamed"`, `case.moved`, `budget-coarsened`, `budget.referent_changed`, `budget-offset-unverified`, `security-coarsened`, `concept_changes`, `when.narrowed`/`when.shifted`, `writes.widened`, `keys.allow`/`keys.forbid`/`not_in` `then.widened`, `added-case-undiscriminated`, `unexercised-then-keys`, `refinement`, `relaxation_witnesses`, `recall-revisit:<id>:<anchor>`), `--delta`, `--base-profiles`, `--events`, `--measurements` (`budget-at-risk` & `revisit_triggered`), `--subject*`, `--run-id`, `--upstream`, `--as md`, `--as digest`, `--max-items`, `--rho` | `--explain-conflicts` (requires a baseline; JSON or Markdown) |
| `drift new` | `drift new <file> [--profile REF] [--concept ID...] [--from <sibling>] [--code ...] [--intent ...]` | `--openapi <file>`, `--asyncapi <file>`, `--wsdl <file>`, `--copybook <file>`, `--from-upstream`, `--resource`, `--from-recall <id>`, `--from-intent` | *(all Pro options)* |
| `drift prove` | `drift prove <path> --events <dir> [--measurements <file> --subject* --run-id ...] [--at LEVEL...] [--explain] [--json]` | `--base <ref>`, `--changed`, `--changed-list`, `--changed-none`, `--security-lock` | `--mutants <file>`, `--mutation-events <dir>` |
| `drift gate` | `drift gate <path> --events <dir> [--grant-lock <file>] [--pact-lock <file>...] [--subject-root <dir>] [--base-profiles <dir>] [--strict-hex] [--execution-context <file> [--base-snapshot ... --result-snapshot ...]] [--measurements <file> --subject* --run-id ...] [--at LEVEL...] [--phase ...] [--explain] [--as summary\|json\|md] [--detail full\|summary\|guided] [--evidence-in FILE]... [--evidence-out FILE]` *(Note: `policy.sweep = "soundness"` in `.drift/config.toml` emits a warning on stderr in Free and `verifier/drift_verify.py`; area soundness gating runs in Pro/Enterprise)* | `--base <ref>` (including `performance_reuse = "execution"` and `--security-lock` receipt reuse), `--changed`, `--changed-list`, `--changed-none`, `--upstream` | `--mutants`, `--mutation-events`, `--attest <file>` (with `performance`, `security_checks`, `--attest-sig`, `--ssh-sign`, `--trust-root`, `--verify-time`, `--signatures`, `--signature-policy`, `--allow-break-glass`), `--as junit`, `--compare-before` |
| `drift sweep` | — | `sweep check`, `sweep sync-scope [--apply]`, `--root <dir>`, `--base <ref>`, `--delta`, `--as md`, `--certificates <file>`, `recall sync` (ring upkeep), `--sync-scope` | `sweep simplify` (`contract.ephemeral_id`, `contract.compound_topic`, `scope.code_in_sources`, advisory `resource.write_duplicate` & `code.duplicate_symbol`; `--level epistemic\|all --json` also emits non-blocking `then.identical_case_oracles` & `then.loose_string_bound` advisories with checked `admits` witnesses), `sweep promote`, `--flow` (resource, `L0–L3` causal execution coupling, DB/CICS/ORM/game seam, boundary unit, budget, security, AsyncAPI epoch & `--pacts` fleet conservation checks), `--openapi`, `--asyncapi`, `--wsdl`, `--copybook`, `--epoch-manifest`, `--scaffold-profile`, `--promote`, `--simplify`, `--apply`, `--upstream`, `--pacts` |
| `drift map` | `drift map <file> [--view cases] [--focus REF...] [--max-nodes N] [--skip N] [--as text\|json\|mermaid]`, `drift map focus <file> <HANDLE>... [--map REF] [--question TEXT] [--as text\|json]` | `drift map <dir>` (`flow` view, `--depth N`, `--what-if FILE`), `drift map focus <dir> <HANDLE>...` (`--what-if FILE`) | `--flow` overlay, `state` FSM view, `drift map walk <dir> --from H#CASE [--via H#CASE...] [--max-hops N] [--what-if FILE]` |

---

## 3. Agent Skills & Lifecycle Hooks Across Tiers

| Component | DRIFT Free | DRIFT Pro | DRIFT Enterprise |
|---|---|---|---|
| **Canonical skills** | `drift` (contract lifecycle), `drift-review` (owner review) | Free skills + `drift-fleet` (multi-slice coordination), `drift-recall` (context retrieval) | Same four skills, with Enterprise guidance where applicable |
| **Explicit compatibility aliases** | — | `drift-pro` | `drift-pro`, `drift-enterprise` |
| **Bundled `references/`** | `drift`: `adoption.md`, `integration-first.md`, `jvm-bridge.md`, `proof-tiers.md`; `drift-review`: `native-flow.md` | + `drift-review`: `cold-review.md`; `drift-fleet`: `area-analysis.md`, `schedule-orchestration.md`; `drift-recall`: `query-grammar.md`, `cards-and-dead-ends.md` | Same reference files, including Enterprise-only sections |
| **`SessionStart` Hook** | Single-process native `hook session` injects `status` into agent context | Single-process native `hook session` injects `status` + active recall hints | Single-process native `hook session` injects `status` + active recall hints |
| **`Stop` Hook** | Single-process native `hook stop` blocks turn on broken contracts | Single-process native `hook stop` blocks on broken contracts **and** uncontracted source changes | Single-process native `hook stop` blocks on broken contracts **and** uncontracted source changes |

Each canonical skill owns its single-source `references/`; packages include only the files and sections for their tier. The aliases route to those skills only when explicitly invoked and carry no `references/` of their own.

---

## 4. Transparent Sibling Delegation & `DRIFT_EDITION`

When `drift-pro` or `drift-enterprise` is installed in the same directory as `drift` (for example `~/.local/bin/`):

1. Invoking `drift <command>` executes **Free** commands directly in-process with zero overhead.
2. If you pass a **Pro** or **Enterprise** command or flag to `drift`, it automatically delegates execution to the sibling `drift-enterprise` or `drift-pro` binary when present.
3. If the required tier binary is not installed, `drift` exits with code **`2`** and prints a clear diagnostic naming the required edition:
   ```text
   drift: command "select" requires DRIFT Pro (install drift-pro)
   drift: option "--attest" on "gate" requires DRIFT Enterprise (install drift-enterprise)
   ```
4. **Simulating a Lower Tier**: Developers with Enterprise installed can test Free or Pro behaviour at any time by setting `DRIFT_EDITION`:
   ```bash
   DRIFT_EDITION=free drift select      # exits 2 (requires DRIFT Pro)
   DRIFT_EDITION=pro  drift mutants     # exits 2 (requires DRIFT Enterprise)
   ```

---

## 5. Feature Tiering Criteria (`Capability` Mapping)

Every new CLI command, subcommand, or option maps to one of the seven `Capability` classes in the CLI capability table:

| Edition | `Capability` Class | Assignment Criteria |
|---|---|---|
| **DRIFT Free** | `core_free` | Single-contract authoring, formatting, static validation, diffing, owner approval, and local runtime verification (`prove`, `gate`, `--measurements` performance bundles, `*.security.json` receipts, `verifier/drift_verify.py`, and all polyglot language bridges: JVM/Scala/JUnit 4, JS/TS, Python, Rust, V, C++20, C#/.NET, GDScript, PHP, COBOL). |
| **DRIFT Pro** | `incremental_baseline`<br>`graph_recall_plan`<br>`boundary_scaffold` | Git-baseline comparisons and proof/budget/security reuse (`--base`, `--delta`, `--changed*`, `review --events`/`--measurements`), dependency graphs and change-based selection (`select`, `impact`, `plan`, `recall`, `sweep check\|sync-scope`), 3-way contract merging (`merge`), and contract/case scaffolding or clean-room handoffs from OpenAPI, boundaries, recall capsules, or prose (`--openapi`, `--from-recall`, `--from-intent`, `export boundary`, `export grant`). |
| **DRIFT Enterprise** | `flow_refactor`<br>`mutation_attest`<br>`fleet_analytics` | Cross-contract dataflow, budget compatibility, and security boundary verification (`sweep --flow`, `review --base --explain-conflicts`), automated contract/profile simplification and vocabulary promotion (`sweep simplify\|promote`), contract mutation campaigns (`mutants`), cryptographic release attestations and CI JUnit XML (`gate --attest`, `gate --as junit`, `--compare-before`), and multi-version fleet telemetry (`stats`). |

---

## 6. GitHub Action: Free vs. BYO Pro / Enterprise Boundaries

The public composite GitHub Action (`action.yml`, licensed under [`LICENSE`](LICENSE)) never ships, mirrors, or downloads **DRIFT Pro** or **DRIFT Enterprise** binaries:

| Capability | Free (`rad-ox/drift` Action) | BYO Pro / Enterprise (`byo-cli-path` + `byo-cli-sha256`) |
|---|---|---|
| **MIT Verifier (`mode: verifier`)** | ✅ Default; zero closed binary, `python3 -I -B` against Action-bundled `verifier/drift_verify.py` (`contents: read` only) | ✅ Available (`cross-verify: true` always uses the Action-bundled MIT verifier) |
| **Native CLI (`mode: cli`)** | ✅ Installs DRIFT Free into an isolated runner-temp prefix via `install.sh` (POSIX) or `install.ps1` (Windows); never trusts PR `PATH` | ✅ Executes a runner-owned pre-installed `drift-pro` / `drift-enterprise` binary directly after mandatory 64-hex SHA-256 verification |
| **Independent `cross-verify: true`** | ✅ Compares primary gate JSON against `${GITHUB_ACTION_PATH}/verifier/drift_verify.py` (`0` green / `1` red / `2` disagreement) | ✅ Same independent MIT parity check on top of BYO Pro/Enterprise gate output |
| **Zero-TOML JUnit Ratchet, SARIF & Safe `pr-comment`** | ✅ Built-in (`pr-comment: true` hard-blocks `pull_request_target` with exit `2` and degrades cleanly on HTTP `403`) | ✅ Built-in |
| **Binary Isolation & Licensing** | Governed by [`LICENSE`](LICENSE) (Open Integration Surface) + [`LICENSE-BINARY`](LICENSE-BINARY) Part II (Free CLI) | Direct in-place execution with zero copying into workspace, cache, or downloadable CI artifacts, strictly complying with [`LICENSE-BINARY`](LICENSE-BINARY) Part III, Section 2 |

See **[docs/workflows/github-actions.md](docs/workflows/github-actions.md)** for full workflow templates, `pull_request` + `workflow_run` fork-PR commenting, and private-runner BYO setup.


