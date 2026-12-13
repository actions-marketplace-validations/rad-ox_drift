# Incremental Selection, `@recall`, Wave Scheduling & Mutation Proofs

> **Tier:** Pro (Selection, `--base` proof reuse, `impact`, `recall`, `plan`, `merge`, spec scaffolding, `review --base`) · Enterprise (`mutants`, `sweep --flow --simplify --promote`, `stats`)

As a repository grows from one slice to hundreds, DRIFT keeps feedback sub-second through causal graphs, symbolic context capsules, wave scheduling, and mutation campaigns.

---

## 1. Causal Test & Budget Selection (`Pro`)

`drift select` traces `bind.code`, `<path>#<symbol>` anchors, `policy.ignore` helper reverse-imports, coupled resources, and optional Cargo/Maven build graphs (`verifier/drift_build_graph.py`)—widening safely whenever ownership is uncertain:

```bash
# Emit affected test files, a structured drift.test-plan/1 JSON, or a ready-to-run shell command
drift select HEAD .drift/contracts --events .drift/events --changed src/items.js --files
drift select HEAD .drift/contracts --events .drift/events --changed src/items.js --plan --json
drift select HEAD .drift/contracts --events .drift/events --changed src/items.js --cmd

# Reuse passing proofs and security locks on untouched slices
drift gate .drift/contracts --events .drift/events --base HEAD --changed src/items.js
```

In Maven builds, `-Ddrift.changed=auto` snapshots the Git tree during `prepare` and reuses unchanged test shards automatically while enforcing the gate.

### Rust Multi-Crate Workspace (Incremental Selection + Gate)

Run from the root of your Cargo workspace and DRIFT area. This example assumes a clean HEAD checkout, a fetched `origin/main`, and trusted proof events (with their sidecars) from a successful full run at `origin/main` restored to `.drift-work/events`. Without suitable baseline evidence, run the full suite. `drift select` and `drift gate --base` require Pro; `drift run` and its `--gate` flag are Free.

1. Add this runner to `.drift/config.toml` and obtain current owner approval for the config. Bind contract cases to the Rust tests and scope each contract's code to its workspace crate paths.

   ```toml
   [runners.cargo]
   argv = ["cargo", "test", "--workspace"]
   widen_argv = ["cargo", "test", "--workspace", "--", "--include-ignored"]
   filter_mode = "rust_test_exact"
   compile_scope = "runtime_filter_only"
   ```

2. Generate both graphs with the same adapter and toolchain. Set `adapter` to the absolute path to the released `verifier/drift_build_graph.py` (or `scripts/drift_build_graph.py` in a DRIFT source checkout). `--cargo` takes a workspace directory, not the manifest file.

   ```bash
   adapter=/absolute/path/to/verifier/drift_build_graph.py
   mkdir -p .drift-work
   git worktree add --detach .drift-work/cargo-base origin/main
   python3 "$adapter" --cargo .drift-work/cargo-base --out .drift-work/cargo-base.json
   python3 "$adapter" --cargo . --out .drift-work/cargo-head.json
   git worktree remove .drift-work/cargo-base
   ```

3. Pass `--build-graph-base` and `--build-graph` **together**. Inspect the JSON plan before running tests:

   ```bash
   rc=0
   drift select --base origin/main --changed auto \
     --build-graph-base .drift-work/cargo-base.json \
     --build-graph .drift-work/cargo-head.json \
     --plan .drift/contracts --events .drift-work/events > .drift-work/cargo-plan.json || rc=$?
   if [ "$rc" -gt 1 ]; then exit "$rc"; fi
   cat .drift-work/cargo-plan.json
   ```

   Graph-based manifest narrowing is declined if the tracked manifest lists differ, an opaque dependency is added, removed, or changes fingerprint (for Cargo, `links` and external `-sys` dependencies), or a contract lacks code scope covered by workspace modules. These changes remain subject to normal conservative selection rather than being marked covered by the graph. Changed module fingerprints that can be mapped to contract scope select the affected contracts.

   Exit `1` with an explicit `"all": true` / `"action": "widened"` plan means run the full suite, not that the command crashed. If there is no usable plan, stop and investigate. Never count skipped tests or an uncovered or partial plan as green.

4. On widening (or when starting without baseline proofs), run the full suite and the standard proof gate. Use a fresh output directory for each candidate run:

   ```bash
   drift run --events .drift-work/head-events --gate -- cargo test --workspace -- --include-ignored
   ```

   With a complete narrowed plan, run its Cargo test invocations through `drift run` to collect fresh candidate proofs. For example, for one selected test in the `catalog` crate:

   ```bash
   drift run --events .drift-work/head-events -- \
     cargo test -p catalog tests::returns_existing_item -- --exact --include-ignored
   drift gate .drift/contracts --base origin/main --changed auto \
     --events .drift-work/events --events .drift-work/head-events
   ```

   The plain `drift run --gate` does not forward `--base`; use the explicit incremental gate after narrowed runs. It can reuse eligible baseline proofs for untouched slices and must still pass before the build is green. If the gate requires fresh proofs for tests the plan did not run, fall back to the full-suite command with a fresh events directory.

---

## 2. Blast Radius, `@recall` Capsules & Wave Planning (`Pro`)

```bash
# Transitive resource blast radius
drift impact .drift --writes items --transitive

# L0–L2 hierarchical domain tree and token-budgeted symbolic recall capsules
# (add --max-degraded-lenses N to fail closed on over-compression; --lens-diagnostics for per-clause accounting)
drift recall query "@tree" .drift
drift recall query "item lookup #getItem /800t" .drift --max-degraded-lenses 0 --lens-diagnostics

# Record standing or anchor-triggered negative analysis findings (surfaced as [due] on drift)
drift recall record item-get --dead-end "Keep lookup stateless" --revisit-if src/items/handler.js#getItem --shared

# Compute conflict-free parallel execution waves, compile-edge stages, and fenced worker packs
# (pass --pack-base <prior-pack.json> to emit a content-addressed backscatter delta, or --certificates <file> for replayable proof bundles)
drift plan .drift/contracts --events .drift/events --pack ready --active --compile-edges

# Pure-read pre-review slice verification against base Git contract/profile closure & frozen paths
drift plan --verify-slice .drift-work/pack.json --base HEAD --frozen .drift/config.toml --json

# Independently replay drift.certificate/1 proof bundles emitted by sweep/plan --certificates
python3 verifier/drift_verify.py --certificates .drift-work/certs.json
```

---

## 3. Multi-Source Scaffolding, 3-Way Merge & Semantic Baseline Review (`Pro`)

In DRIFT Assurance (`rad-ox/drift`), `--openapi` drafts schema `0.3` contracts for owner approval. It does not passively monitor API drift like Pact's Drift ([provider API drift checker, May 22, 2026](https://docs.pact.io/blog/2026/05/22/pact-open-source-update-may-2026)).

```bash
# Scaffold profiles and contracts from OpenAPI 3.x (incl. 3.2 QUERY), AsyncAPI, or recorded traces
drift new .drift/profiles/items-api@1.toml --openapi openapi.json
drift new .drift/profiles/items-events@1.toml --asyncapi asyncapi.json
drift new .drift/contracts/item-legacy.toml --from-upstream .drift-work/observed.jsonl --profile http-json@1

# Semantic baseline diff: detects renames, moved cases, contravariant when.narrowed, then.widened,
# relaxation witnesses, budget referent shifts, budget-at-risk on unchanged current slices, and undiscriminated added cases
# (Enterprise: add --explain-conflicts for area conflict cores and relief witnesses)
drift review .drift/contracts --brief --base HEAD --delta --as md

# Cluster attention digest with owner-load backpressure (drift.cluster-digest/1)
drift review .drift/contracts --as digest --max-items 20 --rho 0.8

# Three-way structural and semantic TOML merge (usable as a Git merge driver)
drift merge base.toml ours.toml theirs.toml --out -
```

---

## 4. Mutation Proofs, Fleet Flow Audits & Churn Radar (`Enterprise`)

Upgrade `[policy]` in `.drift/config.toml` to `pack = "core@1"` and `proof = "killed"` for high-criticality areas:

```bash
# Audit ownership, cross-contract dataflow, L0–L3 causal coupling, FSM/Saga protocols,
# write duplicates, exact symbol clones, and AsyncAPI multi-epoch compatibility
drift sweep check .drift/contracts --root . --flow --simplify

# Generate contract and incoming-seam mutants prioritized by risk and [policy].priority_weights
# (add --pairs to append bounded 2nd-order compatible mutant pairs per case)
drift mutants .drift/contracts --out .drift-work/mutants.json --budget 50 --events .drift/events
DRIFT_MUTANTS=.drift-work/mutants.json DRIFT_MUTATION_EVENTS=.drift-work/mutation-events node --test

# Verify killed proof floor and emit JUnit XML + OpenSSH-signed attestation
drift gate .drift/contracts --events .drift/events \
  --mutants .drift-work/mutants.json --mutation-events .drift-work/mutation-events \
  --attest target/drift/attestation.json --ssh-sign ~/.ssh/id_ed25519 \
  --trust-root ci/allowed_signers --verify-time 2026-11-10T09:00:00Z \
  --as junit > target/drift/junit.xml

# Rank uncontracted Git churn hotspots, co-change coupled contracts, and C/U obligation density (--density --ops)
drift stats .drift/contracts --root . --churn-list git-log.txt --top 10 --detail summary
```
