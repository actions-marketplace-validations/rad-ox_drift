#!/usr/bin/env python3
"""Generate or check the MIT verifier's import and trust-role inventory."""

from __future__ import annotations

import argparse
import ast
import json
import sys
from pathlib import Path

SCHEMA = "drift.verifier-manifest/1"
ENTRYPOINT = "drift_verify"
PRIMITIVE = "drift_verify_base"
SELFTEST = "drift_verify_selftest"
COMPANIONS = (
    "drift_base_authority", "drift_base_replay", "drift_blackbox_observer",
    "drift_blackout", "drift_build_graph", "drift_challenge", "drift_demo", "drift_evidence", "drift_evidence_profiles",
    "drift_junit_ratchet", "drift_profile_lock",
    "drift_sarif", "drift_sarif_receipt", "drift_sarif_ingest", "drift_shadow_junit", "drift_predict", "drift_tombstone",
    "drift_webauthn", "drift_witness", "proves_bindings",
)


def _imports(path: Path) -> set[str]:
    imports = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"), filename=str(path))):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            names = [node.module] if node.module else [alias.name for alias in node.names]
        else:
            continue
        for name in names:
            root = name.split(".", 1)[0]
            if root.startswith("drift_verify") or root in ("drift_evidence", "drift_evidence_profiles", "drift_shadow_junit", "proves_bindings"):
                imports.add(root)
    return imports


def _inspect(scripts_dir: Path) -> tuple[dict, list[str]]:
    files = {path.stem: path for path in scripts_dir.glob("drift_verify*.py") if path.is_file()}
    errors = [f"missing required verifier module: {name}" for name in (ENTRYPOINT, PRIMITIVE, SELFTEST)
              if name not in files]
    companions = {name for name in COMPANIONS if (scripts_dir / f"{name}.py").is_file()}
    edges = {}
    for name in sorted(files.keys() | companions | {"drift_shadow_junit", "proves_bindings"}):
        path = scripts_dir / f"{name}.py"
        try:
            edges[name] = _imports(path)
        except (OSError, SyntaxError, UnicodeError) as exc:
            errors.append(f"{name}: cannot inspect imports: {exc}")
            edges[name] = set()
    tiers: dict[str, int] = {}
    pending = dict(edges)
    for name, imports in edges.items():
        if name == PRIMITIVE and imports:
            errors.append(f"DAG violation: {PRIMITIVE} must not import siblings")
        if SELFTEST in imports and name != ENTRYPOINT:
            errors.append(f"DAG violation: {name} must not import {SELFTEST}")
        for sibling in sorted(imports - edges.keys()):
            errors.append(f"{name}: sibling import has no module: {sibling}")
    while pending:
        ready = [name for name, imports in pending.items() if imports <= tiers.keys()]
        if not ready:
            errors.append(f"DAG violation: cycle or unresolved dependency among {', '.join(pending)}")
            break
        for name in ready:
            tiers[name] = 1 + max((tiers[dep] for dep in pending.pop(name)), default=-1)

    def row(name: str, role: str) -> dict:
        return {"module": name, "role": role, "tier": tiers.get(name),
                "sibling_imports": sorted(edges.get(name, ()))}

    roles = {ENTRYPOINT: "entrypoint", PRIMITIVE: "primitive"}
    return {
        "schema": SCHEMA,
        "trusted_core": [row(name, roles.get(name, "verdict")) for name in sorted(files) if name != SELFTEST],
        "selftest": row(SELFTEST, "selftest"),
        "companions": [{"module": name, "role": "companion", "in_tcb": False} for name in COMPANIONS],
    }, errors


def verify_manifest(scripts_dir: Path, manifest_doc: dict) -> list[str]:
    """Return structural, inventory, edge and tier discrepancies against live ASTs."""
    expected, errors = _inspect(scripts_dir)
    if not isinstance(manifest_doc, dict):
        return errors + ["manifest must be a JSON object"]
    if manifest_doc.get("schema") != SCHEMA or manifest_doc.keys() != expected.keys():
        errors.append("manifest schema or top-level keys do not match")
    companions = manifest_doc.get("companions")
    if companions != expected["companions"] or any(row["in_tcb"] is not False for row in companions):
        errors.append("companion inventory or role mismatch")

    core = manifest_doc.get("trusted_core")
    if not isinstance(core, list):
        return errors + ["trusted_core must be a list"]
    actual_core = {}
    for row in core:
        if not isinstance(row, dict) or not isinstance(row.get("module"), str):
            errors.append("trusted_core row must name a module")
            continue
        name = row["module"]
        if name in actual_core:
            errors.append(f"duplicate listed verifier module: {name}")
        actual_core[name] = row

    live_core = {row["module"]: row for row in expected["trusted_core"]}
    errors.extend(f"unlisted verifier module: {name}" for name in sorted(live_core.keys() - actual_core.keys()))
    errors.extend(f"missing listed verifier module: {name}" for name in sorted(actual_core.keys() - live_core.keys()))
    if list(actual_core) != sorted(actual_core):
        errors.append("trusted_core must be sorted by module")
    pairs = [(live_core[name], actual_core[name]) for name in sorted(live_core.keys() & actual_core.keys())]
    pairs.append((expected["selftest"], manifest_doc.get("selftest")))
    for live, listed in pairs:
        name = live["module"]
        if not isinstance(listed, dict) or listed.get("module") != name or listed.get("role") != live["role"]:
            errors.append(f"{name}: module or role mismatch")
        if not isinstance(listed, dict):
            continue
        if listed.keys() != live.keys():
            errors.append(f"{name}: manifest fields do not match")
        if type(listed.get("tier")) is not int or listed["tier"] != live["tier"]:
            errors.append(f"{name}: DAG tier mismatch (expected {live['tier']})")
        if listed.get("sibling_imports") != live["sibling_imports"]:
            errors.append(f"{name}: undeclared sibling import or stale edge (expected {live['sibling_imports']})")
    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true")
    mode.add_argument("--check", action="store_true")
    parser.add_argument("--manifest", type=Path, help="Override the manifest path")
    args = parser.parse_args()
    scripts = Path(__file__).resolve().parent
    path = args.manifest
    if path is None:
        path = scripts / "verifier_manifest.json"
        if args.check and not path.exists():
            path = scripts / "manifest.json"
    expected, errors = _inspect(scripts)
    canonical = json.dumps(expected, indent=2) + "\n"
    if args.check:
        try:
            text = path.read_text(encoding="utf-8")
            if text != canonical:
                errors.extend(verify_manifest(scripts, json.loads(text)))
                errors.append(f"{path.name} differs from deterministic output")
        except (OSError, ValueError) as exc:
            errors.append(f"cannot read {path.name}: {exc}")
    if errors:
        print("\n".join(dict.fromkeys(errors)), file=sys.stderr)
        return 1
    if args.write:
        path.write_text(canonical, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
