# Polyglot Test Bridges & Observation Protocol

> **Tier:** Free (All 12 bridges, `drift eval`, compiled `.plans/<id>.plan.json`, `drift.observation/1`, `drift.bridge-session/1`)

DRIFT ships **12 zero-dependency, MIT-licensed test bridges** — **3 Primary Bridges** verified **Public CI E2E** (Java JUnit 5, JavaScript/TypeScript, Python 3) and **9 Extended Bridges** (Go, Rust, V, C++20, C#, Godot 4 GDScript, PHP, Java 6–8/JUnit 4, COBOL) — covering **13 runtime rows** below (Java JUnit 5 and Scala MUnit share the `drift-junit` JVM artifact). Expected values live once—in `.drift/contracts/<id>.toml`—and bound tests read inputs (`when`), check observed outputs (`then`), and emit `<shard>.jsonl` proof events + `<shard>.meta.json` discovery inventories.

---

## Bridge Matrix

| Runtime | Artifact | Baseline | CI Verification Status | Proof & Anti-Cheat Capabilities |
|---|---|---|---|---|
| **Java 17–25 (JUnit 5)** | `drift-junit` + `drift-maven-plugin` (`0.15.0`) | Java 25 LTS (Java 17 floor) | **Public CI E2E** (live HTTP + CLI/verifier parity) | `@DriftCase`, `Drift.expect`, `verify`, Maven `prepare`/`gate`, `-Ddrift.changed=auto` |
| **Scala 2.13–3.9 (MUnit / sbt)** | `drift-junit` (`0.15.0`) | Scala 3.9 / sbt | **Shared JVM Artifact** (uses verified `drift-junit`; no sbt job in public CI) | Closure-based `Drift.expect(contract, case, level)` + `c.verify(...)` (`case class` `Product` verify requires 2.13+; 2.12 uses tuples/maps) |
| **JavaScript / TypeScript** | `bridges/drift.mjs` | Node.js 24 LTS (18+) | **Public CI E2E** (live HTTP, concurrency, adversarial, parity) | `runDriftCase`, `d.check`, `node --test`, Vitest, Jest, in-process mutants |
| **Python 3** | `bridges/drift.py` | Python 3.14 (3.11+) | **Public CI E2E** (live HTTP, concurrency, adversarial, parity) | `run_drift_case`, `d.check`, `pytest`, `unittest`, in-process mutants |
| **Go** | `bridges/go` (`drift`) | Go 1.22+ | **Public CI `go test`** | `RunDriftCase`, `d.When`, `d.Check`, `BuildOutput` self-stub guard, `drift.observation/1`, `.meta.json` sidecar |
| **Rust** | `bridges/rust` (`drift_rust`) | Rust 1.80+ (Edition 2021) | **Public CI `cargo test`** + Private E2E parity | `#![forbid(unsafe_code)]`, `run_drift_case`, `check_projection`, subprocess mutants |
| **V** | `bridges/v/drift_v` | V 0.5.3 | **Private CI E2E** (no V compiler installed on public runner) | `vlib`-only `run_drift_case`, `touched_symbols` L2 witness, PID-sharded mutants |
| **C++20** | `bridges/drift_cpp.hpp` | C++20 | **Public CI Smoke (`g++ -std=c++20`)** + Private E2E | Single-header, `series` trajectory invariants, `tol`, `peer.balance`/`peer.sum`, canonical sidecar `emitProofBatch`, typed `ObsScalar` / `emitObservedProofBatch` (`drift.observation/1`), `replayCounterexamples`, `sim-receipt/1` |
| **C# / .NET / Unity** | `bridges/Drift.cs` | .NET 8.0+ | **Public CI Smoke (`dotnet`)** when runtime present | Single-file, `series`, `tol`, `peer.balance`, `sim-receipt/1` |
| **Godot 4 GDScript** | `bridges/drift.gd` | GDScript 4.3+ | **Experimental (static checks only; no Godot CI runtime)** | Single-file, `series`, `tol`, `peer.balance`, `sim-receipt/1`, `checkFrame` |
| **PHP 8.2+** | `bridges/Drift.php` | PHP 8.2+ | **Public CI Smoke (`php`)** when runtime present | Single-file, JSON Pointer projections, `keys.forbid`, `not_in`, `checkFrame`, `*.cex.json` |
| **Java 6–8 (JUnit 4)** | `bridges/legacy/junit4/DriftJUnit4.java` | Java 6+ / JUnit 4 | **Private CI E2E** (compiled & executed in upstream harness) | Single-file `RunListener` (`bound`), `DriftJUnit4.verify` (`verified`), `*.cex.json` |
| **COBOL 85 Batch** | `bridges/drift_cobol.py` | Python 3.11+ | **Public CI Smoke (copybook marshal/check)** + Private parity | Copybook `PIC`/`COMP-3`/EBCDIC marshaling, kernel decode, `drift.parity-receipt/1` |

> **Verification tiers:** *Public CI E2E* runs live SUT tests and CLI↔Python verifier parity in `.github/workflows/verify.yml`; *Public CI Smoke* compiles/executes positive, regression, and unsupported-capability checks in public CI; *Private CI E2E* runs in the upstream build harness; *Experimental* bridges are shipped without live runtime execution in CI.

Plan-loading bridges (JVM, JS/TS, Python, Rust, V, PHP, COBOL) load compiled zero-binary verification plans (`.plans/<id>.plan.json`) emitted by `drift show --out <dir>` and `drift export views --out <dir>`, so CI test containers do not need the `drift` binary on `PATH` during test execution; the single-file native/game bridges (`drift_cpp.hpp`, `Drift.cs`, `drift.gd`) expose direct check helpers (`checkPlanBalance`, `checkPlanPeerSum`, `checkPlanScaledBounds`, `checkMonotonic`, `checkFrame`) alongside proof shard and simulation receipt emitters.

---

## Running Test Suites with `drift run` (Free)

`drift run` exports canonical `DRIFT_RESOLVED` views atomically, resolves and creates `DRIFT_EVENTS` without deleting existing shards, sets `DRIFT_CLI` (plus `DRIFT_STATE_DIR` and `DRIFT_SOURCE_ROOT` in shadow mode), executes `<cmd>` directly without a shell, and optionally chains `drift gate` on exit `0` (`--gate`):

```bash
DRIFT_STRICT_WHEN=1 drift run --gate -- pytest -q
DRIFT_STRICT_WHEN=1 drift run --gate -- node --test
DRIFT_STRICT_WHEN=1 drift run --gate -- cargo test -- --test-threads=4
DRIFT_STRICT_WHEN=1 drift run --gate -- ./gradlew :test --rerun --no-daemon

# Compose with Pro / Enterprise gate flags without coupling policy into `drift run`:
drift run -- pytest -q && drift gate .drift/contracts --events .drift-work/events --base HEAD --as junit
```

- **Auto-env vs explicit bridges:** `DRIFT_EVENTS` and `DRIFT_RESOLVED` are read automatically by the **JVM (JUnit 5 / MUnit), JS/TS, Python, Rust, and V** bridges. Single-file native/legacy bridges (**C++, C#, PHP, GDScript, COBOL**) do not auto-read environment variables; their harness reads `DRIFT_EVENTS` explicitly when integrating with `drift run`.
- **Zero clobber & exit codes:** `drift run` never deletes files in `DRIFT_EVENTS`, exits `127`/`126` if `<cmd>` is missing or non-executable, warns on `stderr` if exit `0` writes no new `*.jsonl` shards, and skips `--gate` (propagating the child exit code) when `<cmd>` exits non-zero.
- **Windows note:** on Windows, `.cmd` shims (`npm`, `mvn`, `gradlew.bat`) require `drift run -- cmd /c <shim> ...`.

---

## Primary Bridges

### Java (JUnit 5 & Maven Plugin)

Add `drift-junit` and `drift-maven-plugin` (`0.15.0`) to `pom.xml`, annotate tests with `@DriftCase`, and run `mvn verify`:

```xml
<dependency>
  <groupId>io.github.rad-ox</groupId>
  <artifactId>drift-junit</artifactId>
  <version>0.15.0</version>
  <scope>test</scope>
</dependency>
```

```java
import drift.Drift;
import drift.DriftCase;
import org.junit.jupiter.api.Test;
import static org.junit.jupiter.api.Assertions.assertEquals;

class ItemHttpTest {
    @Test
    @DriftCase(contract = "item-get", cases = "found", level = "http")
    void returnsExistingItem() throws Exception {
        Drift.Case c = Drift.expect("item-get", "found");
        var response = send(c.whenString("request"));
        assertEquals(c.thenInt("status"), response.statusCode());
        assertEquals(c.thenString("name"), response.json().get("name"));
    }
}
```

For Java architecture testing with ArchUnit (`com.tngtech.archunit:archunit-junit5:1.5.1`) under `proof = "verified"` and `require_observations = true`, copy `templates/archunit/`—it pairs `@DriftCase(..., strictWhen = true)`, `rule.evaluate(eligibleClasses)`, and `c.verify("analyzed_classes", eligibleCount, "violations", violations)` so empty package scans and disabled tests fail closed without modifying `drift-junit`.

### Java (Gradle + JUnit 5)

Resolve `drift-junit` (`0.15.0`) from your local Maven repository alongside your project's JUnit Jupiter engine and enable `useJUnitPlatform()` (JUnit Platform auto-discovers `DriftListener` and `DriftSelect` via `META-INF/services`):

```kotlin
repositories {
    mavenLocal {
        content { includeGroup("io.github.rad-ox") }
    }
    mavenCentral()
}

dependencies {
    testImplementation("io.github.rad-ox:drift-junit:0.15.0")
}

tasks.withType<Test>().configureEach {
    useJUnitPlatform()
    // Optional: explicitly forward only allowlisted -Ddrift.* flags to forked test JVMs
    // (never copy all Gradle daemon system properties).
    listOf("drift.events", "drift.resolved", "drift.snapshot", "drift.select", "drift.contracts")
        .forEach { key -> System.getProperty(key)?.let { systemProperty(key, it) } }
}
```

```bash
mkdir -p build/drift/resolved
drift show .drift/contracts --as json --out build/drift/resolved

rm -rf build/drift/events && mkdir -p build/drift/events
DRIFT_EVENTS="$PWD/build/drift/events" \
DRIFT_RESOLVED="$PWD/build/drift/resolved" \
DRIFT_SNAPSHOT="$(git rev-parse HEAD^{tree})" \
./gradlew :test --rerun

drift gate .drift/contracts --events build/drift/events
```

Operational notes for Gradle / JUnit 5:
- **Prefer environment variables across forked workers**: Gradle does not forward CLI `-Ddrift.*` flags to forked test JVMs unless allowlisted via `systemProperty(...)` in `tasks.withType<Test>`. Environment variables (`DRIFT_EVENTS`, `DRIFT_RESOLVED`, `DRIFT_SNAPSHOT`, `DRIFT_SELECT`, `DRIFT_CONTRACTS`) cross forked workers with zero build-script changes.
- **Force execution when changing `DRIFT_EVENTS` (`--rerun`)**: Gradle does not treat `DRIFT_EVENTS` or `DRIFT_RESOLVED` as `:test` task inputs; without `--rerun` (or explicit task inputs / `outputs.upToDateWhen { false }` on a dedicated verification task), `:test UP-TO-DATE` skips execution and leaves the events directory empty.
- **Use a clean directory for `DRIFT_EVENTS` under `maxParallelForks > 1`**: directory mode gives every worker JVM its own `<ts>-<pid>-<seq>.jsonl` + `.meta.json` shard with zero contention; clear the directory before full or release proofs.
- **`@ParameterizedTest` binding (`@DriftCase` static vs dynamic)**: `@DriftCase(contract = "c", cases = {"a", "b"}, level = "unit")` emits all listed cases on every row (one failing row marks every listed case red). Omit `cases` (`@DriftCase(contract = "c", level = "unit")`) and call `Drift.expect("c", caseId)` per row to isolate per-invocation cases while keeping the method discovered in `.meta.json` and selectable via `DRIFT_CONTRACTS` / `DRIFT_SELECT`.
- **Strict `when.*` enforcement (`strictWhen` / `DRIFT_STRICT_WHEN`)**: set `@DriftCase(..., strictWhen = true)`, `-Ddrift.strictWhen=true`, or `DRIFT_STRICT_WHEN=1` (evaluated as a logical OR) to fail tests that leave declared `when.*` keys unread, including `@ParameterizedTest` with `cases = {}` and `@TestFactory` `DynamicTest` children. Set `@DriftCase(..., allowUnreadWhen = true)` to opt a single case out of global `DRIFT_STRICT_WHEN=1` / `-Ddrift.strictWhen=true` (setting both `strictWhen = true` and `allowUnreadWhen = true` throws `IllegalArgumentException`). Plain `@Test` methods without `@DriftCase` require `@ExtendWith(DriftWhenExtension.class)` or `-Djunit.jupiter.extensions.autodetection.enabled=true` (via `META-INF/services/org.junit.jupiter.api.extension.Extension`) so JUnit 5 fails natively alongside `.jsonl`; outside JUnit 5, wrap each case in `Drift.runCase(contract, caseId, level, c -> ...)` to enforce `strictWhen` and capture exceptions cleanly.

### Scala 3 / sbt (MUnit)

Resolve `drift-junit` from local Maven (`resolvers += Resolver.mavenLocal`, `"io.github.rad-ox" % "drift-junit" % "0.15.0" % Test`) and call `Drift.expect` + `c.verify(...)` inside plain `munit.FunSuite` tests:

```scala
import drift.Drift

class ItemSuite extends munit.FunSuite:
  override def afterAll(): Unit =
    Drift.flushEvents()
    super.afterAll()

  test("returns existing item") {
    val c = Drift.expect("item-get", "found", "http")
    val res = send(c.whenString("request"))
    c.verify("status", res.status, "name", res.name)
  }
```

Operational notes for sbt / MUnit:
- **Clean events directory per run**: clear `DRIFT_EVENTS` before each full run (`rm -rf .drift-work/events && mkdir -p .drift-work/events`). Reusing a populated directory across partial filters (`testOnly Suite -- *pattern*`) marks unselected siblings `gone`, while skipping an entire suite (`munitIgnore = true`) leaves prior shards intact until the directory is cleared.
- **Forked sbt modules (`fork := true`)**: pass `DRIFT_RESOLVED` and `DRIFT_EVENTS` as environment variables (or configure `Test / javaOptions`); `-Ddrift.*` flags placed in `SBT_OPTS` are not forwarded to forked test JVMs.
- **Interactive sbt (`fork := false`)**: call `Drift.flushEvents()` in `afterAll()` so proof shards and `.meta.json` flush immediately instead of waiting for sbt JVM exit (`flushEvents()` is idempotent and keeps a single cumulative shard per JVM).
- **Standalone emission boundary**: without JUnit 5 `TestExecutionListener`, proof events are emitted by `c.verify(...)`, `c.checkProjection(...)`, and `c.checkFrame(...)`; plain MUnit assertions or exceptions thrown before `c.verify(...)` do not emit proof events.
- **Scala version note**: `c.verify(caseClass)` inspects `Product.productElementName`, which requires **Scala 2.13+** (on Scala 2.12, pass `(key -> value)` tuples, key/value arguments, or maps).

### JavaScript / TypeScript (`@rad-ox/drift-bridge` · `bridges/drift.mjs` + `bridges/drift.d.mts`)

Compatible with `node --test`, **Vitest**, and **Jest** (pass `test: 'Suite#case'` when not using `node:test`'s `t`; install `./vendor/drift-bridge-0.15.0.tgz` via `npm install -D ./vendor/drift-bridge-0.15.0.tgz` so `drift.d.mts` types and all ESM modules resolve offline across clones). For multi-project runners (e.g., Vitest `zod` + `compile-mode`), pass `project: '<name>'` or set `DRIFT_TEST_PREFIX=<name>` so projects emit distinct test IDs (`superseded = 0`). Enable `strictWhen: true` or `DRIFT_STRICT_WHEN=1` to fail closed if declared `when.*` keys are never read; pass `allowUnreadWhen: true` to opt an individual case out of `DRIFT_STRICT_WHEN=1` (combining both throws an `Error`).

```js
import { test } from 'node:test';
import { runDriftCase } from '@rad-ox/drift-bridge';

test('GET /items/1 returns existing item', async (t) => {
  await runDriftCase({ contract: 'item-get', t, cases: ['found'], level: 'http' }, async (d) => {
    const res = await send(d.when('found', 'request'));
    await d.check('found', { status: res.status, name: res.body.name });
  });
});
```

### Python 3 (`bridges/drift.py`)

Compatible with **pytest** and `unittest` (supports `strict_when=True` / `DRIFT_STRICT_WHEN=1` and per-case `allow_unread_when=True`; passing both `strict_when=True` and `allow_unread_when=True` raises `ValueError`):

```python
import drift

def test_returns_existing_item():
    def verify(d):
        res = send(d.when("found", "request"))
        d.check("found", {"status": res.status, "name": res.json()["name"]})

    drift.run_drift_case(
        contract="item-get",
        test="test_items.py#test_returns_existing_item",
        cases=["found"],
        level="http",
        fn=verify,
    )
```

---

## Extended Bridges

### Go (`bridges/go`)

Zero-dependency Go package (`Go 1.22+`) supporting `RunDriftCase`, `d.When`, `d.Check`, `BuildOutput` self-stub detection, `drift.observation/1`, and `.meta.json` discovery sidecars under `go test`.

### Rust (`bridges/rust` · `drift_rust`)

Supports `RunOptions { strict_when: true, .. }` / `DRIFT_STRICT_WHEN=1` and per-case `allow_unread_when: true` (setting both returns a harness error):

```rust
use drift_rust::{canonical_rust_test_id, run_drift_case, RunOptions};

#[test]
fn returns_existing_item() {
    let tid = canonical_rust_test_id("catalog", module_path!(), "returns_existing_item");
    run_drift_case(
        RunOptions {
            contract: "item-get".to_string(),
            test: tid,
            cases: vec!["found".to_string()],
            level: "http".to_string(),
            ..Default::default()
        },
        |ctx| {
            let payload = send(ctx.when_str("found", "request")?);
            ctx.check_projection("found", &payload)
        },
    ).expect("drift case verified");
}
```

```bash
drift show .drift/contracts --as json --out target/drift/resolved
DRIFT_RESOLVED=target/drift/resolved DRIFT_EVENTS=target/drift/events cargo test
drift gate .drift/contracts --events target/drift/events
```

### V (`bridges/v/drift_v`)

```v
import drift_v

fn test_returns_existing_item() {
	res := drift_v.run_drift_case(drift_v.RunOptions{
		contract: 'item-get'
		test:     'items_test#test_returns_existing_item'
		cases:    ['found']
		level:    'http'
	}, fn (mut ctx drift_v.DriftContext) ! {
		payload := send(ctx.when_str('found', 'request')!)
		ctx.check_struct('found', payload)!
	}) or { panic(err) }
	assert res == 'passed'
}
```

Pass a V struct (including nested structs, arrays, and maps) to
`check_struct`, or pass `json2.Any` to `check_value`. Both check the same
projections as `check_projection`, which takes a JSON string. Observation
evidence keeps the fields needed by the contract, preserves wide integers,
and escapes application keys beginning with `$`. The projected wire payload
is capped at 4,096 bytes; `DRIFT_STRICT_OBS=1` makes omission an error.

For incoming seams, call
`ctx.check_seam_bounds(case_id, producer_id, producer_case, execute, '')!`.
The empty directory argument uses `DRIFT_RESOLVED`. The callback takes each
compiled producer stub as JSON and returns the actual consumer output as
JSON. Failures include the offending stub. During mutation replay a targeted
incoming fault is substituted for the control variants. Assert on the
consumer's handling of that reply, not on the stub alone.

With the Pro or Enterprise CLI, `drift run -- v test path/to/item_test.v`
checks statically resolvable case IDs and flat JSON literals before
launching the explicitly selected test file. Computed payloads and typed
structures still use runtime checks.

```bash
drift show .drift/contracts --as json --out .drift-work/resolved
DRIFT_RESOLVED=.drift-work/resolved DRIFT_EVENTS=.drift-work/events v -path "bridges/v|@vlib|@vmodules" test .
drift gate .drift/contracts --events .drift-work/events
```

---

## Native, Game & Simulation Bridges

- **C++20 (`bridges/drift_cpp.hpp`)**, **C# / .NET / Unity (`bridges/Drift.cs`)**, and **Godot 4 GDScript (`bridges/drift.gd`)** verify tuning-tolerant `series` invariants (`monotonic`, `sum_total`, `step_max_delta`), explicit numeric tolerances (`eq` with `tol.abs`/`tol.rel`), signed linear balances (`peer.balance`), scaled unit bounds (`convert_from`), nested `keys.forbid`, perimeter frame checks (`checkFrame`), counterexample replay (`replayCounterexamples`), multi-run proof shards (`emitProofBatch`/`emitProofShard`, plus typed `ObsScalar`/`ReturnedObservation`/`emitObservedProofBatch` for `drift.observation/1` with canonicalized sidecar inventory in C++20), and deterministic tick replay receipts (`drift.sim-receipt/1`).
- See **[Real-Time & Simulation Workflows](workflows/realtime-and-simulation.md)** for full contract and budget recipes.

---

## Legacy, PHP & Mainframe Bridges

- **Java 6–8 / JUnit 4 (`bridges/legacy/junit4/DriftJUnit4.java`)**: attach `DriftJUnit4.Listener` to record `.meta.json` inventories and `bound` proof events with zero JUnit 5 dependencies; call `DriftJUnit4.verify(contract, caseId, observations, frames)` to reach `verified` and `DriftJUnit4.replayCounterexamples(...)` for `*.cex.json` replay.
- **PHP 8.2+ (`bridges/Drift.php`)**: single-file bridge supporting RFC 6901 JSON Pointer projections, `keys.forbid`, `not_in`, `checkFrame`, `*.cex.json` replay, and atomic `.jsonl` / `.meta.json` shards.
- **COBOL 85 Batch / Copybook (`bridges/drift_cobol.py`)**: parses `PIC` copybook layouts, marshals `when` JSON into fixed-width records (`PIC X`, `PIC 9`, `COMP-3`, EBCDIC with DB2 `-1` null indicators), feeds raw observations to the kernel decoder, and emits `drift.parity-receipt/1` cutover receipts.
- See **[Legacy Carve-Outs & Cutover](workflows/legacy-cutover.md)** for migration workflows.

---

## Canonical Observation Protocol & Standalone Oracle (`drift eval`)

Bridges can emit lossless `drift.observation/1` (`ObsValue`: `int64`, `uint64`, exact `decimal`, `bytes`, `null` vs `absent` `presence`) and non-stdio `drift.bridge-session/1` supervisor records evaluated directly by the kernel (detecting swallowed runner verdicts via `bridge.verdict_swallowed`). Declarative `verify`/`check`/`check_projection` calls in the JVM, JS, Python, and Rust bridges automatically emit bounded `drift.observation/1` envelopes (`outcome = "returned"`, plus measured `frame.writes` when `checkFrame`/`check_frame` completes cleanly) for schema `0.3` contracts so `[policy].require_observations = true` works across all four stacks.

To test any observation envelope against one contract case without emitting a proof event, run:

```bash
drift eval item-get#found --observation observation.json
```

---

## Black-Box Adapter Certification (`drift bridge certify`, Free)

Any external or custom polyglot test bridge can be certified from a standalone Free installation—outside the DRIFT repository checkout and with zero Python or compiler dependencies on the default path—using `drift bridge certify`:

```bash
drift bridge certify --capabilities caps.json -- ./my-bridge-adapter
drift bridge certify --capabilities caps.json --as json --timeout-ms 10000 -- python3 adapter.py
drift bridge certify --capabilities caps.json --with-verifier -- ./my-bridge-adapter
```

### Capabilities Descriptor (`caps.json`)

The `--capabilities FILE` JSON file follows `drift.bridge-capabilities/1` (matching the manifest already exposed by all shipped bridges):

```json
{
  "schema": "drift.bridge-capabilities/1",
  "bridge": "my-bridge",
  "version": "1.0.0",
  "runtime_baseline": "node-24",
  "plan_only": true,
  "capabilities": ["L1", "L2", "strict_when", "plan_only"]
}
```

- **Capability tiers & scorecard (`drift.bridge-certification/1`):**
  - **`L0` (always required):** valid `.jsonl` proof event shards (bounded regular files, non-symlink), valid `.meta.json` discovery sidecars (preserving raw parameterized event test IDs while canonicalizing sidecar entries), honest pass/fail separation (current digest, `unit` level, non-zero exit rejected on positive probes, explicit `failed` event required on violations), fail-closed rejection of exit-0 runs that emit no shard, and negative `drift.bridge-plan/1` crash safety (when `plan_only` is declared, legacy `/1` plans must be rejected without view fallback; clean non-zero refusals without emitted shards report `refused_no_evidence`).
  - **`L1` (`observations`, `collapsed_not_in`, `obs_4k_cap`, `frame_writes`, or umbrella `"L1"`):** lossless `drift.observation/1` envelopes (`int64` precision above 2^53, `$`-escaped keys, UTF-8 codepoint lengths), exact vs collapsed-presence `not_in` (`null_collapsed` -> `inconclusive` when `null` is omitted, `violated` when `null` or a forbidden value is listed), aggregate `<= 4096`-byte compact UTF-8 projected `payload` cap suppression across multiple individually admissible (`<= 1024` code-point) strings, and `frame.writes` enforcement (`empty_writes`, forbidden writes, and `obs.frame_missing`).
  - **`L2` (`touched_symbols`, or umbrella `"L2"` which implies `"L1"`):** non-init `bind.code` entrypoint witnesses over the same bound symbol (`touched_symbols` vs `init_only_symbols`), rejecting fabricated witnesses when the symbol is classified init-only.
  - **`strict_when` (independent):** requires the adapter's raw event to fail closed when `DRIFT_STRICT_WHEN=1` and declared `when.*` keys are unread, and passes when all declared `when.*` keys are read.
- Declaring any capability whose probe fails exits `1` (usage/input errors exit `2`; full pass exits `0`). Minimal adapters can declare a subset (for example `["inventory_sidecar", "observations"]`) so undeclared capabilities report `skipped` / `unsupported` rather than failing. The scorecard records `corpus_digest`, `harness_digest` (hashing the adapter binary/script arguments, version, mode, and corpus), and the domain-separated `bridge_cert_ref` bound to that harness identity.

### Per-Probe Adapter Protocol & Guards

For each executed probe, `drift bridge certify` exclusively creates a private owner-only (`0700` on POSIX) temporary directory (never deleting or reusing a pre-existing path, and always removed after the probe) containing the canonical resolved view (`resolved/<id>.json`), the compiled `drift.bridge-plan/2` plan (`resolved/.plans/<id>.plan.json`, or legacy `drift.bridge-plan/1` on the negative probe), an empty `events/` directory, and `stimulus.json` (`schema = "drift.bridge-certify-stimulus/1"`).

`<adapter-cmd> [args...]` is invoked directly via `argv` (no shell interpolation) in its own process group with:
- **Sanitized environment:** strips `SSH_*`, `GITHUB_*`, `AWS_*`, `AZURE_*`, `GCP_*`, `NPM_*`, `DRIFT_*`, and `*_TOKEN`/`*_SECRET`/`*_KEY`/`*_PASSWORD`/`*_CREDENTIAL` variables before injecting only `DRIFT_RESOLVED`, `DRIFT_EVENTS`, `DRIFT_CERTIFY_STIMULUS`, `DRIFT_CERTIFY_PROBE`, `DRIFT_CERTIFY_PLAN`, `DRIFT_CERTIFY_VIEW` (plus `DRIFT_STRICT_WHEN=1` on strict-`when` probes and `DRIFT_PLAN_ONLY=1` for `plan_only` adapters).
- **Bounded execution & teardown:** enforces `--timeout-ms` (default `15000` ms) and a 256 KiB combined stdout/stderr cap through process-group teardown and pipe drain, and terminates any lingering background descendants in the adapter's process group when a probe ends.
- **Kernel & verifier rejudgment:** every emitted `.jsonl` shard and `.meta.json` sidecar (bounded regular non-symlink files) is parsed and rejudged directly by the V kernel (`prove`, `gate`, and the observation oracle). Passing `--with-verifier` resolves `DRIFT_VERIFIER` or the packaged `drift_verify.py` (never an untrusted arbitrary working directory), validates its complete JSON response and exit-code consistency on every probe with emitted evidence, and fails closed if `drift_verify.py` is unavailable, malformed, or disagrees with the kernel verdict.

## Vendored Bridge Provenance & CLI Compatibility Check (`drift bridge check`, Free)

Repositories that vendor a copy of a bridge (for example under `tools/drift/bridges/<bridge>/` with a `PROVENANCE.sha256` manifest and sibling `tools/drift/cli-version`) can verify integrity and CLI compatibility without modifying any files:

```sh
drift bridge check
drift bridge check path/to/repo --as json
drift bridge check tools/drift/bridges/drift_v --cli-version tools/drift/cli-version --json
```

`drift bridge check` is strictly read-only (no network access, no auto-updating). It rejects path traversal or symlinks in `PROVENANCE.sha256`, verifies every listed SHA-256 digest, flags missing, mismatched, or unlisted bridge files, and compares the pinned `cli-version` against the installed `drift` version (`exact` / `patch_drift` pass; `minor_mismatch`, `major_mismatch`, or `invalid` exit `1`). Output schema: `drift.bridge-check/1`.


