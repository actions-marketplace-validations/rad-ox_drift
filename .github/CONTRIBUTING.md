# Contributing to DRIFT

Thank you for your interest in contributing to DRIFT.

## Dual-Surface Repository Model

DRIFT is distributed under a dual-surface license model (see [`LICENSE`](../LICENSE) and [`LICENSE-BINARY`](../LICENSE-BINARY)):

1. **Open Integration Surface (MIT License)** — All polyglot test bridges (`bridges/`), the independent reference proof verifier and CI companions (`verifier/`), agent and Git hooks (`hooks/`), local review and flow UIs (`ui/`, `map-ui/`), release verification helpers and trust roots (`release/`, `release-component.sh`, `configure-pi.py`), JSON Schemas (`schemas/`), conformance fixtures (`conformance/`), starter profiles (`profiles/`), the Free agent skills (`skill/drift/`, `skill/drift-review/`, `skills/drift/`, `skills/drift-review/`), the synthetic example service (`example/`), standalone AI-agent benchmark fixtures (`benchmarks/`), CI and governance templates (`templates/`), Codespaces configuration (`.devcontainer/`), GitHub Action and its helpers (`action.yml`, `action/`), Python packaging (`pyproject.toml`), live showcase wrapper (`drift-demo`), installers (`install.sh`, `install.ps1`, `install.cmd`, `uninstall.cmd`), visual assets (`assets/`), and documentation (`*.md`, `docs/`).
2. **DRIFT CLI Engine (`drift` / `drift.exe`)** — The precompiled CLI binary is proprietary software governed by [`LICENSE-BINARY`](../LICENSE-BINARY).

## Release Mirror & Contribution Workflow

> **Pull requests welcome!** Submit PRs directly to [`rad-ox/drift`](https://github.com/rad-ox/drift/pulls) across the entire MIT Open Integration Surface, including `bridges/`, `verifier/`, `docs/`, `hooks/`, and `schemas/`. We port accepted changes upstream with full author attribution; you do not need to resubmit them.

`rad-ox/drift` is a **generated public release mirror** of the DRIFT Free distribution and Open Integration Surface:

- `main` and `v*` release tags are protected against deletion and force-pushes; each release is exported cleanly from the canonical upstream source repository.
- Commits merged directly into `rad-ox/drift` without upstream integration would be overwritten on the next release export.
- Public pull requests run pre-merge CI checks on the verifier, TUF guard, and bridges. Accepted changes ship in the next release export after upstream integration.

Community contributions are welcome across the entire **Open Integration Surface**, including:

- Bug fixes, diagnostics, and runtime hardening for language bridges (JVM/JUnit 5, Legacy JUnit 4, Scala/MUnit, JavaScript/TypeScript, Python, Rust, V, PHP, COBOL, C++20, C#/.NET, and GDScript).
- Improvements and parity tests for the independent reference verifier (`verifier/drift_verify*.py`).
- Agent hook compatibility (`hooks/drift-hook.sh`, `hooks/drift-notify-wsl.sh`, `hooks/drift-hook.ps1`, `hooks/drift-pi.ts`) across coding assistants.
- JSON Schema refinements (`schemas/*.schema.json`) and documentation improvements in English (`docs/GUIDE.md`, `docs/INSTALL.md`) and Italian (`docs/GUIDE.it.md`, `docs/INSTALL.it.md`).

## Engineering Standards

When submitting a pull request to the Open Integration Surface:

1. **Zero External Runtime Dependencies**: Bridges and `verifier/drift_verify.py` must remain standalone and rely only on the target language's standard library (or JUnit Platform / JUnit 4 for JVM bridges).
2. **Fail-Closed Verification**: Bridges and verifiers must never silently ignore malformed JSON, missing `then` projections, uninspected assertions, or tampered `.meta.json` sidecars.
3. **CLI & Verifier Parity (Slice-Closure Rule)**: Any change to gate, policy, proof, receipt evaluation, or `verifier/drift_verify*.py` must preserve field-by-field JSON and exit-code parity with `drift gate` (`--compare-gate`), add matching positive and negative parity cases to the differential verifier suite, and keep the verifier readable (avoid semicolon-compressed multi-statement lines).
4. **Bilingual Documentation**: User-facing installation or workflow changes should keep `docs/GUIDE.md` / `docs/GUIDE.it.md` and `docs/INSTALL.md` / `docs/INSTALL.it.md` synchronized.

## Running Local Validation

Before opening a pull request against [`rad-ox/drift`](https://github.com/rad-ox/drift), run the local verification suite:

```bash
# 1. Run the independent reference verifier self-test suite
python3 verifier/drift_verify.py --self-test

# 2. Validate the example area with the CLI and open verifier
drift check example/.drift
drift status example/.drift/contracts
drift review example/.drift/contracts --brief
```

## Reporting Bugs and Feature Requests

- **Bug Reports**: Open an issue on [`rad-ox/drift`](https://github.com/rad-ox/drift/issues) with the output of `drift version`, your OS/architecture, and a minimal `.drift/contracts/*.toml` or bridge snippet that reproduces the problem.
- **Security Issues**: Follow [`SECURITY.md`](SECURITY.md) for private disclosure.

## License of Contributions

By submitting a pull request or patch to the Open Integration Surface, you agree that your contribution is licensed under the **MIT License** as set forth in Part I of [`LICENSE`](../LICENSE).
