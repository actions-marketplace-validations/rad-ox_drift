# CI Governance & Protected-Ref Verification Guide

> **Audience:** Repository owners and CI maintainers deploying DRIFT against false-green pull requests from AI coding agents or fast-moving teams.

DRIFT proof gates detect weakened assertions, stale contract seals, and vanished tests, but **repository governance comes first**. If an untrusted pull request can merge without independent review or rewrite `.drift/config.toml` in the same branch, an attacker or over-eager coding agent can disable policy checks (`A15`) and self-approve a weakened contract before CI evaluates it.

This guide pairs five ready-to-adopt MIT templates and companions shipped in `templates/` and `verifier/`:

- `templates/workflows/drift-protected-gate.yml` — two-job protected-ref GitHub Actions workflow.
- `templates/workflows/drift-blackbox-acceptance.yml` — optional two-job black-box acceptance workflow isolating PR artifact builds from base-ref acceptance tests (`A10`/`A11`).
- `templates/governance/ruleset-anti-false-green.json` — GitHub Repository Ruleset preventing self-merge and stale approvals.
- `templates/governance/CODEOWNERS.drift` — ownership boundaries over `.drift/`, trust roots, workflows, and acceptance tests.
- `templates/archunit/` — Java 25 / ArchUnit (`com.tngtech.archunit:archunit-junit5:1.5.1`) + JUnit (`org.junit.jupiter:junit-jupiter:5.14.4`) + `drift-junit:0.16.2` template producing observations via `c.verify(...)` under `proof = "verified"` defaults.
- `verifier/drift_sarif_ingest.py` — MIT stdlib SARIF 2.1.0 to `*.security.json` companion (`sast`/`policy`) with composite `ruleset_ref` pinning for `--security-lock`.

---

## 1. Why Governance Comes First

Without protected-ref CI and branch rulesets, two trivial bypasses defeat any repository-local gate:

1. **Unreviewed self-merge:** A PR author edits `.drift/contracts/*.toml`, runs `drift approve`, and merges without an external reviewer checking the contract diff.
2. **PR policy downgrade (`A15`):** A PR deletes `require_signed_approval = true` or `require_observations = true` from `.drift/config.toml`, self-approves the downgraded config, and passes CI against a broken implementation.

Loading `.drift/config.toml`, `ci/allowed_signers`, and the verifier strictly from the **protected base ref** prevents a PR's modified policy from governing **that PR's verification run**, while still letting authorized owners submit signed contract updates in pull requests. Base pinning does **not** automatically reject a policy-only downgrade PR targeting *future* runs; blocking policy-only edits still depends on independent human `CODEOWNERS` review and `require_last_push_approval` before merge.

### Three Independent Prerequisites

Effective protection against false-green pull requests depends on **three independent prerequisites** working together:

1. **Trusted workflow source:** Base-ref checkout pins verifier inputs, not the `pull_request` workflow YAML itself. When untrusted contributors can push same-repo edits to `.github/workflows/`, enforce the verification workflow from an owner-controlled **Organization Required Workflow** or repository ruleset workflow rule hosted in a separate protected repository.
2. **Bootstrapped OpenSSH signatures on the default/base branch:** Commit `ci/allowed_signers` outside `.drift/`, seal `.drift/config.toml` with `pack = "core@1"` and `require_signed_approval = true`, and merge initial `.drift/signatures/*.sig.json` envelopes onto the default branch **before** enabling branch rulesets.
3. **Independent acceptance oracle for `A10`/`A11`:** When guarding against hardcoded lookup tables (`A10`) or in-process forged proof events (`A11`), pair this workflow with `templates/workflows/drift-blackbox-acceptance.yml` and `verifier/drift_blackbox_observer.py` running outside PR write access.

---

## 2. Hardened Signing Bootstrap Prerequisites

Before enabling `templates/workflows/drift-protected-gate.yml` or importing the ruleset, bootstrap hardened signing on your default branch so `protected-verify` does not fail with a setup error (exit `2`):

1. **Create an external trust root outside `.drift/`** at `ci/allowed_signers` listing authorized owner keys (paths inside `.drift/` are rejected fail-closed).
2. **Enable hardened policy on `.drift/config.toml`:** set `pack = "core@1"` and `require_signed_approval = true` under `[policy]`, then seal `.drift/config.toml` with `drift approve .drift/config.toml --by <owner>`.
3. **Sign existing contracts into `.drift/signatures/`:**
   ```bash
   drift approve .drift/contracts/ \
     --by alice \
     --ssh-sign ~/.ssh/id_ed25519 \
     --sig-out .drift/signatures
   ```
4. **Commit and merge** `ci/allowed_signers`, sealed `.drift/config.toml`, `.drift/signatures/`, and your executable `ci/run-pr-tests.sh` test hook onto the default branch **before** activating `ruleset-anti-false-green.json`.

Exit codes in `protected-verify` distinguish setup errors from verification failures:
- **Exit `2`:** Missing hardened signing prerequisite (missing `_base/ci/allowed_signers`, missing pinned verifier, or unsigned/non-`core@1` `_base/.drift/config.toml`).
- **Exit `1`:** Upstream `pr-tests` failed/skipped, missing `_head/.drift/profiles`, missing/rejected owner signature, or failed proof gate.
- **Exit `0`:** Hardened policy, signatures, and proof events verified.

---

## 3. Two-Job Protected-Ref Workflow Architecture

Copy `templates/workflows/drift-protected-gate.yml` to `.github/workflows/drift-protected-gate.yml`. The workflow leaves `on.pull_request:` unfiltered by branch name so rulesets targeting `~DEFAULT_BRANCH` always receive `protected-verify` whether your default branch is `main`, `master`, or `trunk` (if you add `branches:`, keep it identical to your default branch).

### Job 1: `pr-tests` (Untrusted)

- Triggered on `pull_request` (never `pull_request_target` with PR code checkout or execution).
- Explicitly checks out `ref: ${{ github.event.pull_request.head.sha }}` (matching the exact revision inspected by Job 2 rather than the synthetic merge commit) with minimal permissions (`contents: read`), zero signing keys, and zero protected secrets.
- Invokes the executable project test hook `./ci/run-pr-tests.sh` (overridable via `vars.DRIFT_PR_TEST_CMD`) after clearing `.drift-work/events` and `_reports/junit-head` to fresh empty directories on every run, failing closed if the hook is missing or emits no fresh `*.jsonl` proof event files (or no `*.xml` files when `vars.DRIFT_ENABLE_JUNIT_RATCHET == 'true'`):

```bash
#!/usr/bin/env bash
set -euo pipefail
DRIFT_EVENTS="${DRIFT_EVENTS_DIR}/py.jsonl" \
  pytest --junitxml="${DRIFT_JUNIT_DIR}/pytest.xml"
```

### Job 2: `protected-verify` (Zero PR Code Execution Under a Trusted Workflow Definition)

- Declares `needs: pr-tests` with job-level `if: ${{ always() && github.event.pull_request.base.ref == github.event.repository.default_branch }}` and a mandatory trusted first step (`id: preflight`, before any checkout) that verifies a **non-empty, case-sensitive** match between `github.event.pull_request.base.ref` and `github.event.repository.default_branch` (closing GitHub Actions' case-insensitive `==` operator) and **fails closed** unless `needs.pr-tests.result == 'success'` — preventing GitHub from treating a skipped required check as green when `pr-tests` fails or is skipped. Later `!cancelled()` steps are also gated on `steps.preflight.outcome == 'success'`.
- Checks out the **protected base commit** (`github.event.pull_request.base.sha`) into `_base/` to pin:
  - `_base/.drift/config.toml` (sealed `core@1` with `require_signed_approval = true`).
  - `_base/ci/allowed_signers` (external OpenSSH trust root outside `.drift/`).
  - `_base/ci/junit-waivers.json` (optional JUnit transition waivers).
  - `_base/verifier/drift_verify.py`, `_base/verifier/drift_sarif.py`, and `_base/verifier/drift_junit_ratchet.py`.
- Checks out **data files only** from `github.event.pull_request.head.sha` into `_head/` via sparse checkout (`.drift/contracts`, `.drift/profiles`, `.drift/signatures`), validates before verification that `_head`, `_head/.drift`, and all entries under contracts/profiles/signatures (requiring `_head/.drift/signatures` with `*.sig.json` envelopes) are ordinary non-symlink directories and regular files contained within `_head/`, validates contract `use.profile` and profile `extends` references against the `<name>@<N>` profile-ID grammar so profile resolution stays confined to `_head/.drift/profiles`, segregates proof events into `_work/events-only` (staging all regular non-symlink evidence files — proof JSONL, `.meta.json`, `.security.json`, `.formal.json`, `.model.json`, `.sim.json`, `.bundle.json`, etc. — preserving relative paths while excluding detached `*.sig.json` envelopes so artifacts cannot satisfy owner approval), and **never executes any code or script from `_head/`**.
- Always verifies the head profile tree (`--profiles _head/.drift/profiles`, refusing to fall back to `_base/.drift/profiles`), generates and logs a trusted CI UTC `--verify-time` from the runner clock (never from PR data), and runs `_base/verifier/drift_verify.py` with `--config _base/.drift/config.toml`, `--trust-root _base/ci/allowed_signers`, `--signatures _head/.drift/signatures`, and `--events _work/events-only`.
- **Permissions & optional features:**
  - **`protected-verify` is strictly read-only (`contents: read` only):** On a **private** repository, uncomment/add `actions: read` on `protected-verify` only when enabling `vars.DRIFT_ENABLE_JUNIT_RATCHET == 'true'` (for cross-run baseline provenance REST lookups).
  - **Optional isolated `upload-sarif` job (`vars.DRIFT_UPLOAD_SARIF == 'true'`):** `security-events: write` is isolated into a separate `upload-sarif` job (`needs: protected-verify`) with **zero checkout** and **zero shell (`run:`) execution**. When `vars.DRIFT_UPLOAD_SARIF == 'true'`, `protected-verify` uploads `_work/*.sarif` as the same-run `drift-protected-sarif` artifact, and `upload-sarif` runs even on a red gate (`always() && !cancelled()`) to download and upload `_sarif/drift-gate.sarif` and `_sarif/junit-ratchet.sarif` (requires public repo or GitHub Advanced Security Code Scanning; on private repos, uncomment `actions: read` inside `upload-sarif` if Code Scanning requires run metadata lookup).
  - **Opt-in `--strict-hex` (`vars.DRIFT_STRICT_HEX == 'true'`, default `false`):** Fails closed if any contract `[approval]` (`behavior_ref`/`assurance_ref`) or grant/pact lock pin uses a compact 12-hex ref instead of a full 64-hex SHA-256 ref (`dr2b:sha256:<64hex>` / `dr2a:sha256:<64hex>`); does **not** require 64-hex on `.drift/config.toml` `approval.ref` (compact 12-hex) or event digests. **Warning:** standard `drift approve` currently emits compact 12-hex refs (`dr2b:<12hex>` / `dr2a:<12hex>`); enable `vars.DRIFT_STRICT_HEX = 'true'` only after migrating contract approvals and lock pins to full 64-hex refs. Any value other than `'true'` or `'false'` exits `2`.

### Signing Legitimate Contract Updates on a PR (`P06`)

When a pull request legitimately updates a contract under `require_signed_approval = true`, an authorized owner listed in `ci/allowed_signers` seals and signs the contract into `.drift/signatures/`:

```bash
drift approve .drift/contracts/item-get.toml \
  --by alice \
  --ssh-sign ~/.ssh/id_ed25519 \
  --sig-out .drift/signatures
```

Job 2 verifies the detached `*.sig.json` envelope from `_head/.drift/signatures` against the pinned `_base/ci/allowed_signers` trust root, trusted CI `--verify-time`, and `_base/.drift/config.toml`. Unauthorized or unsigned edits (`A01`, `A08`) and config downgrades (`A15` on this run) fail closed.

### Supply-Chain Hygiene & Workflow-Definition Trust

- **Never use `pull_request_target` with PR code checkout or execution:** combining `pull_request_target` with PR tests exposes repository secrets and write tokens to untrusted PR code.
- **Pin every `uses:` GitHub Action to a full 40-character commit SHA:** floating major tags such as `@v4` or `@main` can shift unexpectedly; the workflow template pins every action by immutable commit SHA.
- **Trusted workflow-definition assumption:** checking out `base.sha` pins verifier *inputs*, **not** the `pull_request` workflow definition itself. `CODEOWNERS` protects **merge**, not pre-review execution of same-repo edits to `.github/workflows/`, and a named required status context (`protected-verify`) does not attest which workflow produced it. When untrusted contributors can push same-repo branches that edit workflows, enforce this verification check from an owner-controlled **Organization Required Workflow** (or repository ruleset workflow rule referencing a separate protected repository) or an external trusted check service.

---

## 4. GitHub Repository Ruleset & `CODEOWNERS`

1. Copy `templates/governance/CODEOWNERS.drift` to `.github/CODEOWNERS` and replace `@org/owners`, `@org/security`, and `@org/qa` with your real GitHub team handles.
2. Import `templates/governance/ruleset-anti-false-green.json` on your default branch via the GitHub UI (**Settings → Rules → Rulesets → Import a ruleset**) or CLI:

```bash
gh api repos/{owner}/{repo}/rulesets \
  --method POST \
  --input templates/governance/ruleset-anti-false-green.json
```

The ruleset enforces:

- `required_approving_review_count: 1` with `require_code_owner_review: true` (external owner sign-off on `.drift/`, `ci/allowed_signers`, workflows, and acceptance tests).
- `dismiss_stale_reviews_on_push: true` and `require_last_push_approval: true` (prevents approving a clean commit and pushing a silent downgrade afterward).
- `required_review_thread_resolution: true`, `non_fast_forward`, `deletion` protection, and empty `bypass_actors: []`.
- `required_status_checks` requiring `protected-verify` with `strict_required_status_checks_policy: true`.

---

## 5. Provenance-Verified Base-SHA JUnit Baseline & Waivers

When using the Zero-TOML JUnit Test-Erosion Ratchet (`verifier/drift_junit_ratchet.py`) alongside or before full TOML contracts:

1. **Publish base baselines from a dedicated default-branch `push` workflow** (default `junit-baseline.yml`, overridable via `vars.DRIFT_JUNIT_BASELINE_WORKFLOW`): upload the passing JUnit XML directory per matrix leg as `junit-baseline-${{ github.sha }}-linux-x64`.
2. **Resolve baseline provenance by workflow run ID in Job 2:** paginate `repos/{owner}/{repo}/actions/workflows/{workflow}/runs` filtered by `event=push`, protected `branch=base.ref`, `head_sha=base.sha`, same repository, and `conclusion=success`, then paginate `repos/{owner}/{repo}/actions/runs/{run_id}/artifacts?name=...` for **that run ID**. Fail closed on missing runs, missing required provenance fields, cross-page ambiguous matches (`!= 1`), or API errors — never select an artifact by name alone across untrusted runs, and never fall back to the PR head JUnit XML.
3. **Pin `--waivers` from `_base/ci/junit-waivers.json`:** legitimate test renames, deletions, or skips are declared under `schema: "drift.junit-waivers/1"` outside `.drift/` and reviewed through `CODEOWNERS`:

```json
{
  "schema": "drift.junit-waivers/1",
  "waivers": [
    {
      "transition": "rename",
      "old_id": "items.ItemTest#testFound",
      "new_id": "items.ItemTest#testFoundById",
      "reason": "Clarify test method name after endpoint refactor"
    }
  ]
}
```

---

## 6. Optional Black-Box Acceptance Workflow (`A10` & `A11` Isolation)

When your threat model includes hostile PRs that could forge in-process proof events (`A11`) or hardcode contract-only lookup tables (`A10`), copy `templates/workflows/drift-blackbox-acceptance.yml` alongside (or in place of) `drift-protected-gate.yml`:

- **Job 1 (`build-pr-artifact`, untrusted, `contents: read`):** checks out `head.sha`, runs `./ci/build-pr-artifact.sh` to build and package only the PR binary or OCI image tarball into `_dist/pr-artifact` (executing **no** PR tests), and uploads `drift-pr-artifact`.
- **Job 2 (`blackbox-acceptance`, zero PR code/test execution):** gates on `always()` + exact default-branch match + `build-pr-artifact` success, checks out `.drift/`, `ci/allowed_signers`, `verifier/drift_verify.py`, and `_base/ci/run-blackbox-acceptance.sh` strictly from `base.sha`, downloads `drift-pr-artifact`, launches the PR artifact as a black box over CLI or network, collects `*.jsonl` events outside the PR write perimeter into `_events`, and verifies them with MIT `verifier/drift_verify.py --trust-root _base/ci/allowed_signers`.
- All GitHub Actions are pinned to 40-hex commit SHAs, `pull_request_target` is never used with PR code, and `blackbox-acceptance` can be added directly to `required_status_checks` in your Repository Ruleset.

---

## 7. Static & Architecture Linters (`verifier/drift_sarif_ingest.py` & `templates/archunit/`)

External static analyzers, design-system linters, and Java architecture tests integrate with DRIFT without growing the trusted core:

### SARIF 2.1.0 to `*.security.json` (`verifier/drift_sarif_ingest.py`)

Convert SARIF 2.1.0 reports from `sast` and `policy` scanners (for example Semgrep, ESLint SARIF, Ruff, or SpotBugs SARIF) into deterministic `<contract>.<category>.<tool>.security.json` receipts verified identically by `drift gate --security-lock` and `verifier/drift_verify.py --security-lock`:

- **Protected-runner `--mode verified`:** run the pinned scanner outside the PR write perimeter (evaluating candidate files as data without executing PR build plugins), check `--verify-tool` before execution, pass explicit `--covered-scope <glob>...`, `--fail-on error|warning|note`, `--suppressions fail`, `--unowned fail|report`, and a bare lowercase 40/64-hex `--code-snapshot`, and stage receipts into a dedicated directory separate from PR-writable `--events`. Invocation failures (`executionSuccessful != true`) or `toolExecutionNotifications` errors downgrade clean runs to `inconclusive`; omitting `invocations` requires `--assert-execution-successful`.
- **Untrusted `--mode findings-only`:** converts untrusted SARIF reports into findings-only diagnostics and **never** emits `outcome = "passed"`.
- **Composite `ruleset_ref` pinning:** `ruleset_ref` hashes the ruleset files together with `fail_on`, `suppressions`, `mode`, `category`, `tool`, and the ingestor's own SHA-256 so weakening `--fail-on` or editing rules trips `security.ruleset_stale`. Because `--security-lock` pins tools that appear rather than enforcing tool presence when another scanner in the same category passed, verify the expected scanner inventory explicitly in the protected CI step.

### Java Architecture Rules (`templates/archunit/`)

Copy `templates/archunit/` to bind ArchUnit (`com.tngtech.archunit:archunit-junit5:1.5.1`) rules to DRIFT `0.3` contracts under `proof = "verified"` and `require_observations = true`:

- Use `@DriftCase(..., strictWhen = true)`, dispatch rules through an allowlist keyed by `c.whenString("rule_id")`, evaluate `rule.evaluate(eligibleClasses)` on eligible production classes only (never `rule.check(...)` or consumer-only `c.check(...)`), and emit observations via `c.verify("analyzed_classes", eligibleCount, "violations", violations)` against `then.analyzed_classes = { min = 1 }` and `then.violations = 0`.
- Keep architecture contracts at `proof = "verified"` (logic mutants rarely flip package rules), require a provenance-verified baseline for overlapping-test erosion detection (`--base` or `--baseline-verdict`), and run protected base-ref ArchUnit rules against candidate compiled bytecode as data when guarding against hostile PRs (`A11`).

---

## 8. Scope & Honest Isolation Limits

Protected-ref CI + hardened signed approvals + GitHub Rulesets close policy downgrade on the verified PR (`A15`), unauthorized contract edits (`A01`, `A08`), and silent test deletions in provenance-verified JUnit baselines, **but they do not prevent every false green on their own** — all three independent prerequisites from Section 1 (trusted workflow source, bootstrapped default-branch signatures, and an independent acceptance oracle) remain required:

- **Workflow-definition tampering by same-repo writers:** as noted in Section 3, base checkout pins inputs rather than the `pull_request` workflow YAML; enforce the verification workflow from an owner-controlled protected source when untrusted contributors can edit `.github/workflows/`.
- **Policy-only downgrades for future runs:** base pinning prevents a downgraded `.drift/config.toml` from governing the current PR's run, while human `CODEOWNERS` review + `require_last_push_approval` is what prevents that downgrade from merging into the default branch for future PRs.
- **Hardcoded lookup tables (`A10`):** a PR implementation that memorizes only the declared contract inputs and returns hardcoded outputs satisfies both contract assertions and observations until unseen inputs or mutation testing probe it.
- **In-process forged proof events or head JUnit XML (`A11`):** because Job 1 (`pr-tests`) executes PR code, a hostile PR can still fabricate JSONL proof events, `.meta.json` sidecars, or head JUnit XML inside Job 1 without calling the system under test.

Closing `A10` and `A11` requires an **isolated acceptance-test harness** whose runner, hidden or protected test suite, and emitted proof artifacts live outside the PR author's write access (alongside mutation verification where available). For full threat-model details and measured results across configurations, see [GUARANTEES.md](../GUARANTEES.md), [Red-Team Benchmark](redteam-benchmark.md), and [Formal & Regulated Workflows](workflows/formal-and-regulated.md).
