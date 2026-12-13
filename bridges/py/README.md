# rad-ox-drift-bridge

Zero-dependency MIT Python 3 test bridge for [DRIFT](https://github.com/rad-ox/drift) 0.3 behaviour contracts.

- **Zero runtime dependencies**: Python 3.11+ standard library only (Python 3.14 supported).
- **Lean test dependency**: published separately from `rad-ox-drift-verify` so test suites do not pull in CLI/SARIF/verifier tooling.
- **Compatible imports**: use `from drift_bridge import run_drift_case` (recommended) or the top-level compatibility module `import drift` — both share the same runtime state and caches without colliding with `rad-ox-drift-verify`.
- **Framework agnostic**: works with `pytest` and standard-library `unittest`.

## Installation

Install as a test dependency from PyPI:

```bash
pip install rad-ox-drift-bridge
```

To also verify proof events in CI using the zero-binary MIT verifier:

```bash
pip install rad-ox-drift-verify
```

## Usage

### pytest

```python
from drift_bridge import run_drift_case


def test_returns_existing_item():
    def verify(d):
        res = send(d.when("found", "request"))
        d.check("found", {"status": res.status, "name": res.name})

    run_drift_case(
        contract="item-get",
        test="test_items.py#test_returns_existing_item",
        cases=["found"],
        level="http",
        fn=verify,
        strict_when=True,
    )
```

### unittest (with `import drift` compatibility shim)

```python
import unittest
import drift


class ItemContractTest(unittest.TestCase):
    def test_returns_existing_item(self):
        def verify(d):
            res = send(d.when("found", "request"))
            d.check("found", {"status": res.status, "name": res.name})

        drift.run_drift_case(
            contract="item-get",
            test="ItemContractTest#test_returns_existing_item",
            cases=["found"],
            level="http",
            fn=verify,
        )
```

## Running the Proof Gate

Export resolved contract views, run your tests, and verify the proof gate:

```bash
drift show .drift/contracts --as json --out .drift/resolved
DRIFT_RESOLVED=.drift/resolved DRIFT_EVENTS=.drift/events pytest
drift gate .drift/contracts --events .drift/events
```

Or cross-verify emitted proof events using the standalone MIT verifier:

```bash
drift-verify .drift/contracts --config .drift/config.toml --events .drift/events
```

## Documentation

- [DRIFT Repository](https://github.com/rad-ox/drift)
- [Polyglot Bridges & Observation Protocol](https://github.com/rad-ox/drift/blob/main/docs/bridges.md)
- [DRIFT Practical Guide](https://github.com/rad-ox/drift/blob/main/docs/GUIDE.md)
- [Installation Guide](https://github.com/rad-ox/drift/blob/main/docs/INSTALL.md)
- [Issue Tracker](https://github.com/rad-ox/drift/issues)

## License

Licensed under the [MIT License](https://github.com/rad-ox/drift/blob/main/LICENSE).
