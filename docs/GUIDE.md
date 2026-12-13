# DRIFT Assurance Practical Guide

**English** · [Italiano](GUIDE.it.md)

<p align="center">
  <img src="../assets/workflow.svg" alt="DRIFT Verification Loop" width="100%" />
</p>

DRIFT Assurance (`rad-ox/drift`) keeps one behaviour contract per slice in `.drift/contracts/<id>.toml`.
The human owner approves behaviour and assurance separately (`dr2b:` / `dr2a:`), and
the release gate is **green** only when tests that ran against that exact
version pass. Editing a contract's rules or outcomes makes its approval stale
(moving its `bind.code` paths does not invalidate the behavioural
digest during internal file renames—protect `.drift/**` via GitHub `CODEOWNERS`
and signed commits so both `[approval]` and `[bind]` edits require
authenticated owner review on pull requests), and an older test run never proves
a newer contract.

Install DRIFT first with **[INSTALL.md](INSTALL.md)** ([Italiano](INSTALL.it.md)).

All contracts, profiles, and configurations declare schema **`0.3`** (`drift = "0.3"`), which is the schema version rather than a CLI release number.

> **Not Pact's Drift:** Pact announced its [provider API drift checker on May 22, 2026](https://docs.pact.io/blog/2026/05/22/pact-open-source-update-may-2026). `drift pact` is DRIFT Assurance's internal bilateral contract equalizer (`drift.pact-lock/1`); OpenAPI scaffolding drafts `0.3` contracts for owner approval, not passive API drift monitoring.

---

## Core Concepts at a Glance

| Concept | File / Artifact | Role |
|---|---|---|
| **Area** | `.drift/config.toml` | Root configuration defining the area name, optional policy pack, and approvers. |
| **Profile** | `.drift/profiles/<name>@<ver>.toml` | Declares typed inputs/preconditions (`[schema.when]`) and outcomes (`[schema.then]`). |
| **Contract** | `.drift/contracts/<slice>.toml` | States the intended behaviour of one slice: `[scope]`, `[cases.<id>]`, and `[decisions.<id>]`. |
| **Approval** | `[approval]` (`behavior_ref = "dr2b:..."`, `assurance_ref = "dr2a:..."`) | Separate owner seals; a change makes the corresponding approval `stale` (`DR-E601`). |
| **Resolved View** | `<slice>.json` | Canonical JSON exported by `drift show --as json` and consumed by runtime test bridges. |
| **Proof Event** | `events.jsonl` + `.meta.json` | Emitted by JUnit / Scala MUnit, Node.js, Python, Rust, or V test runners when bound tests execute against a contract. |
| **Gate** | `drift gate` | Verifies that config + contracts are approved and every required case, budget, security receipt, and formal obligation has a passing current proof. |

---

## Adopt DRIFT in 4 Progressive Levels

Each level delivers standalone value—stop where the cost stops paying, or climb all the way to mutation-verified release attestations:

| Level | You Add | You Get | Edition |
|---|---|---|---|
| **Level 0** | `.drift/config.toml` + profiles + contracts | Owner-approved behaviour records (including relational `then` bounds, `[invariants]`, case `writes`, and `[assurance]` budgets, guards, and formal obligations) that automatically turn stale on unapproved edits | **Free** |
| **Level 1** | Test bindings (`@DriftCase` / `Drift.expect`, `runDriftCase`, `run_drift_case`) | A gate that turns **green** only when real Java, Scala, JS/TS, Python, Rust, or V tests pass against the approved version | **Free** |
| **Level 2** | Change-aware selection (`drift select`), `@recall`, OpenAPI/AsyncAPI & trace scaffolding | Fast incremental test & budget runs, snapshot-backed proof reuse, and contract scaffolding from specs or runtime traces | **Pro** |
| **Level 3** | `[policy]` (`core@1`) + `drift mutants` + `sweep --flow` + `gate --attest` (`--ssh-sign`) | Listed approvers, mandatory `verified` / `killed` proof floors, cross-service FSM/Saga/security flow audits, and OpenSSH-signed gate bundles | **Enterprise** |

---

## Level 0: Contracts, Decision Cards & Owner Approval

### 1. Initialize an Area

For a new project, [`drift start <owner>`](cli.md#drift-start) bootstraps the `.drift` area with a bundled profile and a draft contract. For this HTTP example, run `drift start alice . --profile http-json@1`. Replace the draft's `todo` values before owner approval.

Alternatively, initialize only the area configuration. It defaults to `proof = "verified"` with observations and redundancy-erosion gating active; pass `--bound` for shadow/JUnit onboarding, or inspect all options with `drift explain policy`:

```bash
drift init alice .                # or: drift init alice . --bound
drift approve .drift/config.toml --by alice
```

For optional local-only trace capture, see [`drift record`](cli.md#drift-record) (not for CI). For experimental, read-only agent inspection, see [`drift mcp`](cli.md#drift-mcp). For CI that loads protected base policy, see the [GitHub Actions workflow](workflows/github-actions.md#standalone-verifier-companions).

### 2. Scaffold a Slice Contract

`init` creates only configuration. For new services, copy one of the four curated MIT starter profiles (`http-json@1`, `cli-command@1`, `event-worker@1`, `library-api@1`) into your area with `--from` (re-running never overwrites an existing profile), then add any domain-specific `then` predicates (for example `name = { type = "string" }` below):

```bash
drift new .drift/profiles/http-json@1.toml --from http-json@1
drift new .drift/profiles/orders-api@1.toml --from http-json@1
```

For the `item-get` walkthrough below (which asserts `then.name`), save this minimal custom profile as `.drift/profiles/http-json@1.toml` (or add `name = { type = "string" }` to the copied starter's `[schema.then]`) before scaffolding:

```toml
drift = "0.3"
profile = "http-json@1"

[schema.when]
request = { type = "string" }

[schema.then]
status = { type = "int" }
name = { type = "string" }
error = { type = "string" }
```

Then scaffold the contract (it inherits the profile's schema version):

```bash
drift new .drift/contracts/item-get.toml --profile http-json@1 --intent "Return one item by id."
```

By design, a freshly scaffolded contract **cannot be approved yet**:
`indirect = "unknown"`, placeholder `todo` values, and any `[open.<id>]`
question block approval (`DR-E602`) so placeholders never slip into production.

### 3. Fill Scope, Cases & Decisions

Replace the placeholders with your concrete slice behaviour:

```toml
drift = "0.3"
id = "item-get"
intent = "Return one item by id."

[use]
profile = "http-json@1"

[scope]
surface = "GET /items/{id}"
writes = []
reads = ["items"]
indirect = "none"

[bind]
code = ["src/main/java/example/items/**"]

[cases.found]
at = ["http"]
when.request = "GET /items/1"
then.status = 200
then.name = "lamp"

[cases.missing]
at = ["http"]
when.request = "GET /items/99"
then.status = 404
then.error = "not_found"

[decisions.cache-lookup]
kind = "choice"
ask = "Read directly from the primary store or an in-memory cache?"
pick = "primary-store"
cases = ["found", "missing"]
note = "Single-node catalog latency is <2ms; caching adds invalidation complexity."
evidence = "observed"
why = "Direct read keeps consistency trivial without extra state."
options.primary-store = { does = "Query primary store on every GET.", complexity = "1/4", effort_h = 1, risk = "1/4", undo = "easy", leverage = "3/4" }
options.read-through-cache = { does = "Cache items by id with TTL.", complexity = "3/4", effort_h = 4, risk = "2/4", undo = "easy", leverage = "2/4" }
```

> **Note on TOML comments:** DRIFT refuses `#` comments in `.toml` files (`DR-E004`) so rationale is never hidden from review packets or digests. Put all prose inside `intent`, `ask`, `note`, `why`, or `because`.

### 4. Format, Check, Review & Approve

```bash
drift fmt .drift                                      # Canonical key ordering
drift check .drift                                    # Static validation in one pass
drift review .drift/contracts/item-get.toml --brief   # Prints cases + decision cards (exits 1 until approved)
drift approve .drift/contracts/item-get.toml --by alice
```

For a version-bound handoff, request `drift review <file|dir> --detail guided --as json` and retain the returned JSON in the host session. Approve it with `drift approve --reviewed FILE --expect-review REF --by OWNER`, where `REF` is the exact `review_snapshot.review_ref` shown in that JSON. The snapshot binds the area, selectors, targets, policy and decision context; it is not a signature or proof of who consented (for remote cryptographic sealing, sign `drift.signature-payload/2` under `drift-signature@v2` and verify against `--trust-root`). For omnichannel adapters and high-volume queues, `drift review <file|dir> --as packet [--tier 0|1|2]` emits a compact `drift.decision-packet/1` IR with computed `C0–C4` classes, and **Pro** `drift review <file|dir> --as digest [--max-items N] [--rho X]` adds `drift.cluster-digest/1` attention backpressure. Legacy `approve` remains available for explicit approvals without snapshot protection.

On desktop workstations, `drift-ask-ui <file|dir>` automates this guarded handoff over surface contract `/2` (`drift.ui-surface/1`, `ui-request/2`, `ui-gesture/2`) with zero background daemons: it opens the native Atmospheric DRIFT Observatory window on Windows 10/11 and WSL2 (or a single-use `127.0.0.1` loopback Observatory Deck on macOS and Linux Desktop) to compare reference-anchored option cards with dominance markers, inspect `WHEN → THEN` rules, and seal `--reviewed` snapshots—falling back cleanly to CLI in headless/SSH/CI sessions (`drift-ask-ui --status|--off|--on`; `[ui].theme = "auto|dark|light"` in `~/.config/drift/ui.toml` or `%APPDATA%\drift\ui.toml`).

If `drift check` reports a finding, run `drift explain <code>` (for example `drift explain DR-E601`) to see the exact cause and fix. `drift doctor` reports the whole area in one read-only run (edition, config approval, profiles, contracts, events, merge driver), and `drift completion <bash|zsh|fish|pwsh>` prints a shell completion script.

- A contract or profile needs no path: `drift show item-get`, `drift check item-get` and `drift prove item-get --events ev` read `.drift/contracts/item-get.toml` of the nearest area, and `drift show http-json@1` reads `.drift/profiles/http-json@1.toml`; an existing path always wins.
- `drift show item-get --as text` (or `--as md`) prints the effective cases (own, inherited, waived, deferred) and the invariants as a table; `drift show item-get#found` narrows the view, and `drift gate item-get#found --events ev --explain` the explanation, to one case.

### 5. Relational `then` Bounds & `[invariants]`

Beyond point scalars, schema `0.3` contracts express rich domain constraints directly in `.toml` (adding `body`, `price`, `tax`, `total`, and `currency` to `[schema.then]`):

```toml
drift = "0.3"
id = "item-get"
intent = "Return one item by id with relational postconditions."

[use]
profile = "http-json@1"

[scope]
surface = "GET /items/{id}"
writes = []
reads = ["items"]
indirect = "none"

[bind]
code = ["src/main/java/example/items/**"]

[invariants]
status = { in = [200, 400, 404] }
body = { keys = { forbid = ["password_hash", "internal_token"] } }

[cases.found]
at = ["http"]
writes = []
when.request = "GET /items/1"
then.status = 200
then.name = { len = { min = 1 } }
then.body = { keys = { allow = ["id", "name", "price", "tax", "total"] } }
then.price = 10.0
then.tax = 2.0
then.total = { min = 0.0, max = 10000.0, peer = { sum = ["then.price", "then.tax"] } }
then.currency = { not_in = ["UNKNOWN"] }
```

- **Relational `then` tables (`0.3`):** numeric intervals (`min`, `max`), tolerances (`eq` with `tol.abs` / `tol.rel`), trajectories (`series`), lengths (`len.min`, `len.max`), finite sets (`in`, `not_in`), string affixes (`prefix`, `suffix`, `contains`), recursive payload keys (`keys.allow`, `keys.forbid`), cross-field comparisons (`peer.le`, `peer.ge`, `peer.eq`), affine sums (`peer.sum`), and double-entry conservation (`peer.balance`). Literal maps use `eq = { ... }`.
- **`[invariants]`, `[assurance.guards]` & case `writes` frames:** `[invariants]` apply across all cases; `cases.<id>.writes` restricts which `scope.writes` resources a case may mutate; `[assurance.guards]` declares static `target` globs and dynamic `forbid_touched` guards under the separate `dr2a:` assurance seal.
- **Need Shadow Mode on an existing repo?** `--state-dir` fails closed: first run `drift init <owner> --state-dir <dir>` from the repository root. See **[docs/adopt/existing-repo.md](adopt/existing-repo.md)**.
- **Need a zero-write audit?** Prefix `pure_read` commands with `DRIFT_NO_OPS_LOG=1`: `status` (Free), or `plan` and `sweep` without `--apply` or other output-writing options (Pro+). This leaves the entire directory tree byte-identical by suppressing writes to the ops log and local cache. `DRIFT_NO_CACHE=1` bypasses the cache only; it does not disable ops logging.
- **Need performance budgets, security receipts, formal proofs, simulation replay, UI sequences, or cutover parity?** See the dedicated workflow guides in **[docs/workflows/](workflows/formal-and-regulated.md)**.

---

## Level 1: Binding Tests & Enforcing the Gate

Before any test has run against the approved contract, `drift gate` reports every case as `missing`:

```text
item-get dr2b:<12-hex>: not green (proof.not_green); 2 missing
```

`<12-hex>` stands for the reference computed from your contract and profile.

### Option A: Java, Scala 3 / MUnit, Maven & sbt (`drift-junit` + `drift-maven-plugin`)

Add the dependency and plugin to `pom.xml`:

```xml
<dependencies>
  <dependency>
    <groupId>io.github.rad-ox</groupId>
    <artifactId>drift-junit</artifactId>
    <version>0.15.0</version>
    <scope>test</scope>
  </dependency>
</dependencies>

<build>
  <plugins>
    <plugin>
      <groupId>io.github.rad-ox</groupId>
      <artifactId>drift-maven-plugin</artifactId>
      <version>0.15.0</version>
      <executions>
        <execution>
          <goals>
            <goal>prepare</goal>
            <goal>gate</goal>
          </goals>
        </execution>
      </executions>
    </plugin>
  </plugins>
</build>
```

Bind JUnit 5 tests with `@DriftCase` and read expected values via `Drift.expect`, then run `mvn verify`:

```java
@Test
@DriftCase(contract = "item-get", cases = "found", level = "http")
void returnsAnExistingItem() throws Exception {
    Drift.Case c = Drift.expect("item-get", "found");
    HttpResponse<String> r = send(c.whenString("request"));
    assertEquals(c.thenInt("status"), r.statusCode());
    assertEquals(c.thenString("name"), parseName(r.body()));
}
```

In **Scala 3 / sbt** (such as **MUnit** `FunSuite`), resolve `drift-junit` (`0.15.0`) from local Maven and call `Drift.expect(contract, caseId, level)` + `c.verify(...)`:

```scala
import drift.Drift

class ItemSuite extends munit.FunSuite:
  test("returns existing item") {
    val c = Drift.expect("item-get", "found", "http")
    val res = send(c.whenString("request"))
    c.verify("status", res.status, "name", res.name)
  }
```

- **Events directory:** `--events` can be omitted; `status`, `prove`, `gate`, and `select` resolve `[area].events` in `.drift/config.toml` or the nearest `.drift/events`.
- **`verified` vs `bound`:** reading/verifying every `then` key reaches **`verified`**; passing without checking every `then` key stays **`bound`**.

### Option B: JavaScript / TypeScript (`@rad-ox/drift-bridge` · `bridges/drift.mjs`)

Install the bundled local package into `vendor/` (`mkdir -p vendor && cp ~/.local/share/drift/bridges/drift-bridge-0.15.0.tgz vendor/ && npm install -D ./vendor/drift-bridge-0.15.0.tgz`):

```js
import { test } from 'node:test';
import { runDriftCase } from '@rad-ox/drift-bridge';

test('returns existing item', async (t) => {
  await runDriftCase({ contract: 'item-get', t, cases: ['found'], level: 'http' }, async (d) => {
    const res = await send(d.when('found', 'request'));
    await d.check('found', {
      status: res.status,
      name:   res.body.name,
    });
  });
});
```

```bash
drift run --events .drift-work/events-first --gate -- node --test
# On Windows for .cmd shims (npm, npx, mvn): drift run --events .drift-work/events-first --gate -- cmd /c npm test
```

### Option C: Python 3 (`bridges/drift.py`)

```python
import drift

def test_found():
    def verify(d):
        res = send(d.when("found", "request"))
        d.check("found", {"status": res.status, "name": res.name})

    drift.run_drift_case(
        contract="item-get",
        test="test_items.py#test_found",
        cases=["found"],
        level="http",
        fn=verify,
    )
```

```bash
PYTHONPATH="$HOME/.local/share/drift/bridges" DRIFT_STRICT_WHEN=1 drift run --events .drift-work/events-first --gate -- pytest
```

### Other Runtimes (Go, Rust, V, C++20, C#, Godot GDScript, PHP, JUnit 4, COBOL)

For Rust (Free+), use the native `drift_rust` bridge: `integrations/rust/` is the source checkout path; `bridges/rust/` is the path in the installed kit. Offline, unpack the `drift_rust` `.crate` archive and use the extracted crate as a Cargo path dev-dependency. Bind tests with `run_drift_case` so Cargo emits proof shards through the native bridge rather than an ad-hoc Python script.

All 12 zero-dependency bridges—plus compiled `drift.bridge-plan/2` (`.plans/<id>.plan.json`) zero-binary execution, `drift eval`, and Free black-box adapter certification (`drift bridge certify`)—are documented in one place: **[docs/bridges.md](bridges.md)**.

---

## Level 2 & Level 3: Scaling to Teams, Waves & High Assurance

Once Level 0–1 is green on your first slices, add only the workflow modules you need:

- **Incremental CI & multi-agent waves (`Pro`):** run only affected tests (`drift select --plan/--cmd/--build-graph`), reuse untouched proofs (`gate --base HEAD`), orient agents with `@recall`, schedule parallel waves (`drift plan --pack ready --active --compile-edges`), verify slice boundaries before review (`drift plan --verify-slice`), emit replayable `drift.certificate/1` proofs (`--certificates`), and scaffold from OpenAPI/AsyncAPI → **[docs/workflows/incremental-and-waves.md](workflows/incremental-and-waves.md)**.
  - **Cross-worker overlap triage:** run `drift plan .drift/contracts --overlaps compact --json` to distinguish `ww:` write/write mutex collisions from ordered `rw:` read/write dependencies.
- **Sweep hygiene (`Pro` and above; `--flow` requires Enterprise):** with `[policy]` `pack = "core@1"`, use `[policy].ignore` for fixtures, evals, and spikes to suppress `code.unowned_import` findings (and dead-glob/duplicate-symbol noise on ignored paths). The raw `unowned` and `suggested_ignores` lists still inventory unbound files. Use `[policy].uncovered` instead for real modules not yet covered by contracts.
- **High-assurance policy & mutation proofs (`Enterprise`):** enforce `[policy]` `pack = "core@1"` with listed `approvers` and `proof = "killed"` (`drift mutants`), cross-contract flow audits (`sweep --flow --simplify`), conflict relief explanations (`review --base --explain-conflicts`), and OpenSSH-signed release attestations (`gate --attest --ssh-sign --trust-root --as junit`) → **[docs/workflows/incremental-and-waves.md](workflows/incremental-and-waves.md)** & **[docs/workflows/formal-and-regulated.md](workflows/formal-and-regulated.md)**.
  - **What `killed` proves:** bound tests detect synthetic mutations to contract assertions. Use `drift mutants` with `--cases <id>` to focus on one case. This is not application-code mutation testing or adversarial code review.
- **Specialized workflows:**
  - **[Shadow Mode & Brownfield Adoption](adopt/existing-repo.md)** (`Free` / `Pro`)
  - **[AI Agents, Hooks & `drift-ask-ui`](adopt/ai-agents.md)** (`Free` / `Pro` / `Enterprise`)
  - **[Legacy Carve-Outs & Cutover](workflows/legacy-cutover.md)** (JUnit 4, PHP, COBOL, WSDL, `[assurance.cutover]`)
  - **[Real-Time & Simulation](workflows/realtime-and-simulation.md)** (`series`, `tol`, `peer.balance`, `sim-receipt/1`, zero-alloc budgets)
  - **[UI Sequence Observation](workflows/ui-sequences.md)** (`drift.ui-observation/1`)
  - **[Multi-Repo Grants, Pacts & Federation](workflows/multi-repo-governance.md)** (`export grant`, `drift pact`, `export boundary`)

---

## Editor Autocompletion & LSP (VS Code, Neovim, Helix & JetBrains)

DRIFT ships both a read-only **Free LSP 3.17 server (`drift lsp`)** with a zero-dependency VS Code extension (live push/pull `drift check` diagnostics, contract outline, compact-capsule hover, confined go-to-definition, `workspace/symbol`, and opt-in formatting—see **[docs/editors.md](editors.md)**) and JSON Schemas with inline property descriptions for contracts, profiles, proof events, and `.drift/config.toml` (installed in `~/.local/share/drift/schemas/` on Linux/macOS and `%LOCALAPPDATA%\Programs\drift\schemas\` on Windows, or `schemas/` in this repository).

Run `drift init <owner> . --taplo` to scaffold a `.taplo.toml` wiring all `.drift/**/*.toml` files automatically, or add the following to `.vscode/settings.json` (with the **Even Better TOML** / Taplo extension installed):

```json
{
  "evenBetterToml.schema.associations": {
    ".*\\.drift/contracts/.*\\.toml$": "./schemas/drift-contract-0.3.schema.json",
    ".*\\.drift/profiles/.*\\.toml$": "./schemas/drift-profile-0.3.schema.json",
    ".*\\.drift/config\\.toml$": "./schemas/drift-config-0.3.schema.json"
  }
}
```

---

## Common Diagnostic Codes Cheat Sheet

Run `drift explain <CODE>` at any time for full details.

| Code | Name | Meaning & How to Fix |
|---|---|---|
| `DR-E004` | `COMMENT_UNSUPPORTED` | `#` comments are forbidden in DRIFT TOML files. Move prose into `intent`, `ask`, `note`, `why`, or `because`. |
| `DR-E103` | `ID_MISMATCH` | The `id = "..."` field inside the file must match the filename stem (`<id>.toml`). |
| `DR-E401` | `PROFILE_NOT_FOUND` | The profile named in `[use].profile` was not found in `.drift/profiles/`. |
| `DR-E101` | `UNKNOWN_PREDICATE` | A case uses a predicate not declared in the profile's `[schema.when]` / `[schema.then]`. |
| `DR-E601` | `APPROVAL_STALE` | The contract or config was edited after approval. Review with `drift review --brief` and run `drift approve --by <owner>`. |
| `DR-E602` | `APPROVAL_BLOCKED` | The contract still has `indirect = "unknown"`, a `"todo"` value, or an unresolved `[open.<id>]` question blocking approval. |
| `DR-E603` | `APPROVER_UNKNOWN` | The approver in `[approval].by` is not listed in `.drift/config.toml` `[policy].approvers`. |

