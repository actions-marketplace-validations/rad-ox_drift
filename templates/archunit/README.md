# ArchUnit + DRIFT

Copy this directory into your project (including `.drift`). The sample uses
JDK 25, `com.tngtech.archunit:archunit-junit5:1.5.1`,
`org.junit.jupiter:junit-jupiter:5.14.4`, and `io.github.rad-ox:drift-junit:0.16.2`.
From the project directory, with DRIFT and Maven installed:

```sh
drift check .drift
mvn clean
drift show .drift/contracts --out target/drift/resolved
mvn test
drift gate .drift/contracts --events target/drift/events
```

Keep `mvn clean` before `drift show`: cleaning afterward removes the resolved
views. When adapting the example, update the contract's `base_package` and
the allowlisted rules together, then format and have the appropriate owner
approve the changed DRIFT files.

## What this proves

`strictWhen = true` requires both contract inputs to be read. The rule-ID
allowlist rejects unknown IDs; each rule counts only eligible production
classes. `rule.evaluate(...)` returns violation details instead of throwing on
a rule failure like `rule.check(...)`. Pass the eligible count and violation
count to `c.verify(...)`: it checks the predicates and records a
`drift.observation/1` payload on success. A zero-class scan fails even with no
violations. A JUnit pass using the Consumer-based `c.check(...)` is only `bound`:
it records no observation payload, so it cannot satisfy the default
`require_observations = true` under this policy.

The policy requires `proof = "verified"`, not `killed`: application logic
mutants rarely change a bytecode dependency or package-cycle rule. Default
`block_redundancy_erosion` needs a provenance-verified baseline supplied via
`--base` or `--baseline-verdict` to detect the loss of overlapping tests that
prove the same case. A stateless run cannot see that shrinkage. Loss of the
last proof still fails (`missing` or `gone`, depending on the available evidence).

## Scope and trust

Bind `[bind].code` to the ArchUnit governance suite, not a broad production
glob that overlaps feature contracts and triggers `glob_overlap`. Use ArchUnit
cases for executable Java bytecode invariants with measured observations. Use
`drift_sarif_ingest.py` with `category = "policy"` for policy-linter SARIF
receipts; those are not case observations.

**Hostile PRs (A11):** In-process PR tests cannot prevent a contributor from
weakening the Java rule code or forging evidence. For enforcement, run
protected base-ref ArchUnit rules against candidate compiled bytecode **as
data**, without loading or executing candidate classes or tests, and write
proof events under protected runner control. Adapt the isolation pattern in
[`templates/workflows/drift-blackbox-acceptance.yml`](../workflows/drift-blackbox-acceptance.yml);
the template here does not establish that trust boundary.
