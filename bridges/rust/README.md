# drift_rust

Zero-dependency, compile-once Rust test bridge for [DRIFT](https://github.com/rad-ox/drift) behaviour contracts.

- **Zero runtime dependencies**: standard library only.
- **Memory safe**: `#![forbid(unsafe_code)]` enforced across the crate.
- **Rust 1.80+ (Edition 2021)**: broad MSRV compatibility for Edition 2021 and Edition 2024 crates on crates.io.
- **Compile-once evaluation**: reads compiled contract views/plans from `DRIFT_RESOLVED` at test runtime and emits per-process `.jsonl` proof shards, `.meta.json` discovery sidecars, and bounded `drift.observation/1` projection envelopes into `DRIFT_EVENTS`.

## Installation

Add `drift_rust` to `[dev-dependencies]` in your `Cargo.toml` (or run `cargo add --dev drift_rust`):

```toml
[dev-dependencies]
drift_rust = "<version>" # see https://crates.io/crates/drift_rust
```

## Usage

Bind a Rust test to a DRIFT contract case with `run_drift_case`:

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
            strict_when: true,
            ..Default::default()
        },
        |ctx| {
            let payload = send(ctx.when_str("found", "request")?);
            ctx.check_projection("found", &payload)
        },
    )
    .expect("drift case verified");
}
```

Export resolved contract views, run your test suite, and verify the proof gate:

```bash
drift show .drift/contracts --as json --out target/drift/resolved
DRIFT_RESOLVED=target/drift/resolved DRIFT_EVENTS=target/drift/events cargo test
drift gate .drift/contracts --events target/drift/events
```

Or run directly through `drift run`:

```bash
DRIFT_STRICT_WHEN=1 drift run --gate -- cargo test -- --test-threads=4
```

For multi-crate workspaces, the [Rust incremental selection and gate recipe](https://github.com/rad-ox/drift/blob/main/docs/workflows/incremental-and-waves.md#rust-multi-crate-workspace-incremental-selection--gate) pairs base and candidate Cargo graphs with Pro `drift select`. Free `drift run --gate -- cargo test --workspace -- --include-ignored` runs and gates the full workspace on its own.

## Documentation

- [DRIFT Repository](https://github.com/rad-ox/drift)
- [Polyglot Bridges & Observation Protocol](https://github.com/rad-ox/drift/blob/main/docs/bridges.md)
- [DRIFT Guide](https://github.com/rad-ox/drift/blob/main/docs/GUIDE.md)
- [Installation Guide](https://github.com/rad-ox/drift/blob/main/docs/INSTALL.md)

## License

Licensed under the [MIT License](https://github.com/rad-ox/drift/blob/main/LICENSE).
