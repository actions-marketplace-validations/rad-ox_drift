# GitHub Actions: Hardened Release Gate, Cross-Verification, PR Comments & BYO CLI

> **Tier:** Free (`mode: verifier`, `mode: cli`, `cross-verify`, `pr-comment`, SARIF, Zero-TOML JUnit ratchet) · Pro / Enterprise (Bring-Your-Own private-runner CLI via `byo-cli-path` + `byo-cli-sha256`)

The public DRIFT composite GitHub Action (`action.yml`, licensed under [MIT](../../LICENSE)) uses `shell: bash` and `shell: pwsh` with no third-party `uses:` references. It runs Python with `-I -B` and loads the verifier from `${GITHUB_ACTION_PATH}/verifier/`. The shared Bash runtime (`runtime.sh`, bootstrapped via physical-path validation without trusting `PATH`) and the BYO CLI, report normalization, PR comment, and shadow preflight helpers ship as separate files under `${GITHUB_ACTION_PATH}/action/`, not in the PR checkout.

Always pin the Action in your workflows to a full 40-character release commit SHA (never a mutable branch name):

```yaml
uses: rad-ox/drift@<40-char-release-commit-sha>
```

## Quickstart: Choose Your CI Mode (1-Page Copy-Paste)

Save this as `.github/workflows/drift-gate.yml`. Replace the release SHA placeholder with the full commit SHA from [GitHub Releases](https://github.com/rad-ox/drift/releases). This example runs on trusted pushes to `main` and assumes an npm project whose tests already bind to contracts. Replace the install/test commands with your project's equivalents, including any bridge setup needed to emit proof events into `DRIFT_EVENTS`.

**Mode 1 — Free MIT Verifier.** Use this default on `ubuntu-latest` to verify contracts and proofs with the MIT Python verifier, without downloading or running a closed binary.

```yaml
name: DRIFT proof gate
on:
  push:
    branches: [main]
permissions:
  contents: read
jobs:
  drift-gate:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@fbc6f3992d24b796d5a048ff273f7fcc4a7b6c09 # v5
      - name: Run bound tests
        env:
          DRIFT_EVENTS: .drift-work/events
        run: |
          npm ci
          npm test
      - name: Verify runtime proofs
        uses: rad-ox/drift@<40-char-release-commit-sha>
        with:
          contracts: .drift/contracts
          events: .drift-work/events
          mode: verifier
```

**Mode 2 — Free Native CLI.** Keep `runs-on: ubuntu-latest` and replace `mode: verifier` with these inputs. The Action installs the verified native binary into an isolated runner-temp prefix, not onto the checkout's `PATH`. Omit `cross-verify` if you don't need an independent MIT verdict comparison.

```yaml
          mode: cli
          cross-verify: 'true'
```

**Mode 3 — Pro / Enterprise BYO CLI.** Change `runs-on` to your private runner's labels (for example `[self-hosted, linux, drift-private]`). Preinstall the licensed CLI at an absolute, runner-owned path and set `DRIFT_BYO_CLI_SHA256` as a GitHub Actions variable to its matching 64-hex SHA-256. Replace `mode: verifier` with:

```yaml
          mode: cli
          byo-cli-path: /opt/drift/bin/drift-enterprise
          byo-cli-sha256: ${{ vars.DRIFT_BYO_CLI_SHA256 }}
```

`drift check` validates contract syntax and consistency statically. CI must also run the `drift gate` proof check: set the Action's `events` input to the path written by the tests. The Action runs the MIT equivalent of `drift gate` in verifier mode and `drift gate` itself in CLI mode. Before enabling PRs, see the [fork-safe workflow](#option-b-public-repositories-accepting-fork-prs-pull_request--workflow_run); do not run untrusted PR code on the private BYO runner.

---

## 1. Free Modes (`contents: read` Only)

### Verifier-Only Mode (Default — Zero Closed Binary)

`mode: verifier` executes only the 100% MIT Python 3.11+ standard-library verifier bundled with the Action (`${GITHUB_ACTION_PATH}/verifier/drift_verify.py`). No proprietary binary is downloaded or executed, and only `contents: read` is required:

```yaml
name: DRIFT Release Gate
on:
  pull_request:
  push:
    branches: [main]

permissions:
  contents: read

jobs:
  drift-gate:
    runs-on: ubuntu-24.04
    steps:
      - uses: actions/checkout@<40-char-commit-sha>
      - name: Run test suite emitting proof events
        run: npm test
      - name: Verify contracts & proofs (MIT verifier)
        uses: rad-ox/drift@<40-char-release-commit-sha>
        with:
          contracts: .drift/contracts
          config: .drift/config.toml
          events: .drift-work/events
          mode: verifier
          sarif-file: .drift-work/drift.sarif
```

### Native Free CLI Mode (POSIX & Windows, Isolated from PR `PATH`)

Setting `mode: cli` runs `drift gate` with the native DRIFT Free CLI binary. To prevent an untrusted pull request from hijacking execution via a trojan `drift` executable on `PATH`, the Action **never** invokes an ambient `drift` from `PATH`:

- **Linux / macOS:** installs into a fresh runner-temp prefix via `"${GITHUB_ACTION_PATH}/install.sh" --prefix "$drift_prefix" --no-maven --no-skill --no-hooks` (verifying `SHA256SUMS`, OpenSSH `RELEASE_SIGNERS`, and TUF `root.json`) and executes `"$drift_prefix/bin/drift"` directly.
- **Windows (`runner.os == 'Windows'`):** installs into an isolated temp prefix via `"${GITHUB_ACTION_PATH}/install.ps1" -Prefix $prefix -NoMaven -NoSkill -NoHooks -NoPath` and executes `"$prefix\bin\drift.exe"` directly.
- The temporary prefix is removed automatically when the step exits.

> **Untrusted PR Code Isolation:** The Action probes runner-owned interpreter paths (`/usr/bin/python3`, `${RUNNER_TOOL_CACHE}`, etc.) and skips any executable inside the workspace or current directory, and always runs Python with `-I -B`. However, if earlier steps in the same job execute untrusted PR code (for example `npm test`), isolate the DRIFT gate in a fresh trusted job or confine write tokens strictly to a separate `workflow_run` posting job (Option B below).

### Fail-Closed Input Validation

All Action inputs fail closed with exit code **`2`** on invalid values rather than silently falling back:

| Input | Default | Accepted Values / Rules |
|---|---|---|
| `contracts` | `.drift/contracts` | Contract directory or single `.toml` file |
| `config` | `.drift/config.toml` | Area config file |
| `events` | `''` | Proof events directory or `.jsonl` file (gate runs when non-empty) |
| `mode` | `verifier` | Strictly `verifier` or `cli` (any unknown value exits `2`) |
| `cross-verify` | `false` | Strictly `true` or `false` (any other value exits `2`) |
| `pr-comment` | `false` | Strictly `true` or `false`; hard-blocked (exit `2`) on `pull_request_target`; posts only on `pull_request` or bound `workflow_run` |
| `pr-number` | `''` | Optional positive integer PR number (bound to `workflow_run` PRs when used) |
| `github-token` | `''` | Optional token for `pr-comment` (falls back to `GITHUB_TOKEN` env var) |
| `byo-cli-path` | `''` | Optional **absolute** path to pre-installed CLI on a private runner (requires `mode: cli` + `byo-cli-sha256`) |
| `byo-cli-sha256` | `''` | Exact 64-char hex SHA-256; mandatory when `byo-cli-path` is set, forbidden otherwise |
| `sarif-file` | `''` | Optional SARIF 2.1.0 output path |
| `junit-base` / `junit-head` | `''` | Optional Zero-TOML JUnit XML test-erosion ratchet inputs |
| `junit-waivers` | `''` | Optional external waiver policy JSON path for JUnit Ratchet (requires `junit-base` and `junit-head`) |
| `test` | `''` | Test command (for example `pytest`); a non-empty value enables Zero-TOML Base-Tests Replay |
| `require-baseline` | `false` | With replay enabled, `true` exits `1` on any `uncomparable` result |
| `max-files-per-runner` | `''` | Optional positive integer cap on base test files replayed per runner (requires `test`) |
| `max-targets` | `''` | Optional positive integer cap on total base test targets replayed (requires `test`) |

---

## 2. Independent Cross-Verification (`cross-verify: true`)

Enable `cross-verify: true` (with `mode: cli`) to cross-check the primary gate JSON report against the **Action-bundled MIT verifier** (`python3 -I -B "${GITHUB_ACTION_PATH}/verifier/drift_verify.py" ... --compare-gate <report.json> --json`). Under `mode: verifier`, `drift_verify.py` is already the primary engine, so it executes once and the receipt records `Cross-Verify | NOT RUN` rather than running a duplicate check:

```yaml
      - name: Run native CLI with independent MIT cross-verification
        uses: rad-ox/drift@<40-char-release-commit-sha>
        with:
          contracts: .drift/contracts
          config: .drift/config.toml
          events: .drift-work/events
          mode: cli
          cross-verify: 'true'
```

Security and parity guarantees:

- **Untrusted PR verifier ignored:** Any `verifier/` directory or Python module placed inside the PR checkout is ignored because Python runs in isolated mode (`-I -B`) against `${GITHUB_ACTION_PATH}/verifier/drift_verify.py`.
- **Exact exit-code semantics (`0` / `1` / `2`):**
  - **`0`:** Both the primary gate and the Action-bundled MIT verifier agree **green**.
  - **`1`:** Both the primary gate and the Action-bundled MIT verifier agree **red** (contract or proof failure).
  - **`2`:** Primary gate and verifier **disagree** (parity mismatch) OR malformed/error input — the Action **always exits `2`** even if the primary CLI returned `0`, and renders SARIF/summary output from the trusted verifier verdict.

---

## 3. Correctness Receipt and Opt-In PR Comments

The final receipt step runs even after a check fails. When at least one check produces a report or the gate reports an error, it writes one **Correctness Receipt** to `$GITHUB_STEP_SUMMARY`, combining the available JUnit Ratchet, Base-Tests Replay, and Contract Proof Gate results. It distinguishes `verified` from `bound` and shows four verdict states:

- **A — Passed:** the active checks passed.
- **B — Blocked (replay):** base tests failed against the PR code.
- **C — Blocked (gate/ratchet):** the contract gate or JUnit ratchet failed, or there was a verification error.
- **D — Not Comparable:** replay could not judge test erosion (for example, missing base, removed API, missing prerequisite, flaky base, or budget exhaustion). Set `require-baseline: true` to make any `uncomparable` replay result fail the Action.

PR comments are disabled by default (`pr-comment: false`). With `pr-comment: true` and a token with `pull-requests: write`, the Action posts or updates a single sticky comment marked with `<!-- drift-release-gate-summary -->`, using the same Markdown-escaped receipt.

### Standalone Verifier Companions

These helpers are outside the 23-module verdict core; [`drift_verify.py`](../../verifier/drift_verify.py) still decides contract proof verdicts.

- [`verifier/drift_base_replay.py`](../../verifier/drift_base_replay.py) runs changed or deleted base tests against the PR code to detect test erosion without TOML.
- [`verifier/drift_base_authority.py`](../../verifier/drift_base_authority.py) stages protected base-commit policy, and optionally contracts, for separate verification. Supply trust roots from outside the untrusted PR checkout.
- [`verifier/drift_blackbox_observer.py`](../../verifier/drift_blackbox_observer.py) captures HTTP or CLI observations from trusted CI for reconciliation by the gate; capture alone does not establish conformance.

### Security Guard: Never Use `pull_request_target`

> **Hard Security Block:** If `pr-comment: 'true'` is used when `GITHUB_EVENT_NAME == 'pull_request_target'`, the Action **immediately fails closed with exit `2`** before executing any API call. Checking out untrusted fork code inside a privileged `pull_request_target` workflow exposes repository secrets and write tokens to arbitrary code execution.

### Option A: Same-Repository Pull Requests

For internal repositories or same-repo branches where `pull_request` holds `pull-requests: write`:

```yaml
name: DRIFT PR Gate
on:
  pull_request:

permissions:
  contents: read
  pull-requests: write

jobs:
  gate:
    runs-on: ubuntu-24.04
    steps:
      - uses: actions/checkout@<40-char-commit-sha>
      - run: npm test
      - uses: rad-ox/drift@<40-char-release-commit-sha>
        env:
          GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}
        with:
          events: .drift-work/events
          mode: verifier
          pr-comment: 'true'
```

If the same workflow runs on a **fork PR** where GitHub downgrades `GITHUB_TOKEN` to read-only (returning HTTP `403`), the Action degrades cleanly: it emits a `::warning::` annotation, appends a note to `$GITHUB_STEP_SUMMARY`, and preserves the exact underlying gate exit code (`0`, `1`, or `2`).

### Option B: Public Repositories Accepting Fork PRs (`pull_request` + `workflow_run`)

To post sticky comments on fork PRs without ever granting write permissions to untrusted fork code—and without trusting fork-produced PR numbers or free-form Markdown—split execution into two workflows:

**1. Unprivileged Gate Workflow (`.github/workflows/drift-gate.yml`):**

```yaml
name: DRIFT Gate (Untrusted PR)
on:
  pull_request:

permissions:
  contents: read

jobs:
  verify:
    runs-on: ubuntu-24.04
    steps:
      - uses: actions/checkout@<40-char-commit-sha>
      - run: npm test
      - name: Run DRIFT gate (read-only; writes Step Summary only)
        uses: rad-ox/drift@<40-char-release-commit-sha>
        with:
          events: .drift-work/events
          mode: verifier
          pr-comment: 'false'
```

**2. Privileged Commenter Workflow (`.github/workflows/drift-pr-comment.yml` — zero fork checkout, zero untrusted artifact Markdown):**

The privileged job derives the target PR strictly from GitHub's `workflow_run` repository/head association (skipping if 0 or >1 ambiguous PRs match), renders trusted run metadata (`conclusion`, `head_sha`, and `html_url`) rather than republishing fork-controlled text, and upserts only the bot's own `<!-- drift-release-gate-summary -->` comment against the explicit repository:

```yaml
name: DRIFT PR Commenter
on:
  workflow_run:
    workflows: ["DRIFT Gate (Untrusted PR)"]
    types: [completed]

permissions:
  contents: read
  actions: read
  pull-requests: write

jobs:
  comment:
    if: ${{ github.event.workflow_run.event == 'pull_request' }}
    runs-on: ubuntu-24.04
    steps:
      - name: Bind PR from GitHub run metadata and upsert sticky comment
        env:
          GITHUB_TOKEN: ${{ secrets.GITHUB_TOKEN }}
          GITHUB_REPOSITORY: ${{ github.repository }}
          RUN_CONCLUSION: ${{ github.event.workflow_run.conclusion }}
          RUN_HEAD_SHA: ${{ github.event.workflow_run.head_sha }}
          RUN_HEAD_BRANCH: ${{ github.event.workflow_run.head_branch }}
          RUN_HEAD_OWNER: ${{ github.event.workflow_run.head_repository.owner.login }}
          RUN_HTML_URL: ${{ github.event.workflow_run.html_url }}
        run: |
          python3 -I -B - <<'PY'
          import json, os, urllib.parse, urllib.request

          MARKER = "<!-- drift-release-gate-summary -->"
          repo = os.environ["GITHUB_REPOSITORY"]
          token = os.environ["GITHUB_TOKEN"]
          head_owner = os.environ["RUN_HEAD_OWNER"]
          head_branch = os.environ["RUN_HEAD_BRANCH"]
          head_sha = os.environ["RUN_HEAD_SHA"]
          conclusion = os.environ["RUN_CONCLUSION"]
          run_url = os.environ["RUN_HTML_URL"]
          api = (os.environ.get("GITHUB_API_URL") or "https://api.github.com").rstrip("/")
          hdrs = {
              "Authorization": f"Bearer {token}",
              "Accept": "application/vnd.github+json",
              "X-GitHub-Api-Version": "2022-11-28",
              "User-Agent": "drift-pr-commenter",
          }

          def req(method, url, payload=None):
              data = json.dumps(payload).encode("utf-8") if payload is not None else None
              rh = dict(hdrs)
              if data is not None:
                  rh["Content-Type"] = "application/json; charset=utf-8"
              with urllib.request.urlopen(urllib.request.Request(url, data=data, headers=rh, method=method), timeout=15) as r:
                  raw = r.read().decode("utf-8", errors="replace")
                  return json.loads(raw) if raw.strip() else {}

          q = urllib.parse.urlencode({"state": "open", "head": f"{head_owner}:{head_branch}", "per_page": "100"})
          prs = [p for p in req("GET", f"{api}/repos/{repo}/pulls?{q}") if (p.get("head") or {}).get("sha") == head_sha]
          if len(prs) != 1:
              print(f"::warning::expected 1 matching PR for {head_owner}:{head_branch}@{head_sha}, found {len(prs)}; skipping comment.")
              raise SystemExit(0)
          pr_num = int(prs[0]["number"])
          badge = "Passed" if conclusion == "success" else f"Blocked (`{conclusion}`)"
          body = (
              f"{MARKER}\n"
              f"## DRIFT Release Gate — {badge}\n\n"
              f"- Commit: `{head_sha}`\n"
              f"- Detailed step summary: {run_url}\n"
          )

          target_id, complete = None, False
          for page in range(1, 101):
              items = req("GET", f"{api}/repos/{repo}/issues/{pr_num}/comments?per_page=100&page={page}")
              for c in items:
                  if (c.get("user") or {}).get("login") == "github-actions[bot]" and str(c.get("body") or "").splitlines()[:1] == [MARKER]:
                      target_id = int(c["id"])
              if len(items) < 100:
                  complete = True
                  break
          if target_id is not None:
              req("PATCH", f"{api}/repos/{repo}/issues/comments/{target_id}", {"body": body})
          elif complete:
              req("POST", f"{api}/repos/{repo}/issues/{pr_num}/comments", {"body": body})
          PY
```

> **If you also transfer a structured report artifact:** export a dedicated JSON file explicitly from the gate step (never `$GITHUB_STEP_SUMMARY` from a subsequent step), grant `actions: read` to the `workflow_run` job, and validate/re-render only bounded structured fields (never republishing raw artifact Markdown verbatim).

---

## 4. Private-Runner BYO Pro / Enterprise CLI (`byo-cli-path` + `byo-cli-sha256`)

The public GitHub Action never ships or downloads commercial binaries. Organizations with a DRIFT Pro or Enterprise license (or an approved Open-Source Maintainer Grant under [`LICENSE-BINARY`](../../LICENSE-BINARY) Part III, Section 2) can execute a pre-installed binary on a **private or self-hosted runner** using `byo-cli-path` and `byo-cli-sha256`:

```yaml
      - name: Run BYO DRIFT Enterprise CLI with cross-verification
        uses: rad-ox/drift@<40-char-release-commit-sha>
        with:
          contracts: .drift/contracts
          config: .drift/config.toml
          events: .drift-work/events
          mode: cli
          cross-verify: 'true'
          byo-cli-path: /opt/drift/bin/drift-enterprise
          byo-cli-sha256: ${{ vars.DRIFT_BYO_CLI_SHA256 }}
```

Security and licensing controls enforced automatically:

1. **Mandatory absolute path & exact SHA-256 verification:** `byo-cli-path` must be an absolute runner-owned path (never searched on `PATH`), and `byo-cli-sha256` must be an exact 64-character hexadecimal SHA-256 digest matching the open file byte-for-byte. Missing, malformed, relative, or mismatched inputs—or setting `byo-cli-sha256` without `byo-cli-path`—immediately fail closed with exit **`2`**.
2. **Identity-bound execution & symlink refusal:** The Action validates the target via `lstat`, opens it with `O_NOFOLLOW` (Linux/POSIX) or a `FILE_SHARE_READ` handle lock (Windows, rejecting reparse-point ancestors and hashing directly via `ReadFile`), verifies SHA-256 over the open descriptor/handle, and executes that verified file directly (`os.execve(fd, ...)` on Linux) without ever closing and re-resolving by path. On POSIX runners without fd-execution (such as macOS), `byo-cli-path` must be a **canonical, symlink-free path whose entire ancestor chain is root-owned and non-writable by the runner job** (for example `/opt/drift/bin/drift-enterprise`); mutable, relative, noncanonical, or symlinked paths fail closed with exit **`2`**.
3. **Zero copying or artifact exposure (`LICENSE-BINARY` Part III, Section 2):** The verified binary is executed directly from its runner-owned path without copying it into the workspace, runner temp directory, cache, or downloadable CI artifacts. Do not commit `drift-pro` / `drift-enterprise` to version control or upload them as workflow artifacts.

---

## Related Documentation

- [DRIFT Editions & Tiering (`EDITIONS.md`)](../../EDITIONS.md)
- [Dual-Surface Binary License (`LICENSE-BINARY`)](../../LICENSE-BINARY)
- [Security Policy (`SECURITY.md`)](../../.github/SECURITY.md)
- [Diagnostic Error Catalog (`docs/errors.md`)](../errors.md)
- [CLI Reference (`docs/cli.md`)](../cli.md)
