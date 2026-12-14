"""Zero-dependency COBOL batch/CICS copybook marshaling and parity bridge."""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import Any, Callable


def _load_sibling(mod_name: str, filename: str) -> Any:
    spec = importlib.util.spec_from_file_location(mod_name, Path(__file__).with_name(filename))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules.setdefault(mod_name, mod)
    spec.loader.exec_module(mod)
    return mod


try:
    from . import drift_cobol_copybook as _copybook
except ImportError:
    _copybook = _load_sibling("drift_cobol_copybook", "drift_cobol_copybook.py")

try:
    from . import drift_cobol_checks as _checks
except ImportError:
    _checks = _load_sibling("drift_cobol_checks", "drift_cobol_checks.py")

VERSION = "drift_cobol.py@0.16.2"
BRIDGE_RUNTIME_BASELINE = "cobol-85-batch"
CAPABILITIES = [
    "predicates", "projections", "forbid_keys", "not_in", "case_frames",
    "counterexample_replay", "copybook_marshal", "parity_receipt", "php_bridge_verifier",
]

_to_snake = _copybook._to_snake
_parse_pic_spec = _copybook._parse_pic_spec
parse_copybook_layout = _copybook.parse_copybook_layout
marshal_record = _copybook.marshal_record
unmarshal_record = _copybook.unmarshal_record

SUPPORTED_REL_KEYS = _checks.SUPPORTED_REL_KEYS
_resolve_pointer = _checks._resolve_pointer
_values_equal = _checks._values_equal
_resolve_peer = _checks._resolve_peer
_has_key_recursive = _checks._has_key_recursive
check_value = _checks.check_value
_verify_cobol_single_frame = _checks._verify_cobol_single_frame


def bridge_capabilities() -> dict[str, Any]:
    return {
        "schema": "drift.bridge-capabilities/1",
        "bridge": "drift_cobol.py",
        "version": VERSION,
        "runtime_baseline": BRIDGE_RUNTIME_BASELINE,
        "capabilities": list(CAPABILITIES),
    }


def require_capabilities(required: list[str]) -> None:
    for cap in required:
        if cap not in CAPABILITIES:
            raise RuntimeError(f"bridge.capability_unsupported:{cap}")


_BAD = object()


def _s(v, d):
    if d > 6: return _BAD
    if v is None or isinstance(v, (bool, int)): return v
    if isinstance(v, float): return v if v == v and abs(v) != float("inf") else _BAD
    if isinstance(v, str): return v if len(v) <= 1024 else _BAD
    if isinstance(v, (list, tuple)):
        o = [_s(x, d + 1) for x in v]
        return _BAD if any(x is _BAD for x in o) else o
    if not isinstance(v, dict): return _BAD
    o = {}
    for k in sorted(v):
        ks = str(k)
        if d == 0 and ks in ("_frame", "_when_env"): continue
        y = _s(v[k], d + 1)
        if y is _BAD: return _BAD
        o[f"${ks}" if ks.startswith("$") else ks] = y
    return o


def _obs(pc, obs, fr, ef):
    ks = set()
    for cl in pc.get("clauses", []):
        if isinstance(cl.get("pred"), str): ks.add(cl["pred"])
        for p in [cl.get("pointer", ""), *(cl.get("peer_pointers") or {}).values()]:
            s = str(p or "").split(":/", 1)[-1].lstrip("/").split("/", 1)[0].replace("~1", "/").replace("~0", "~")
            if s: ks.add(s)
    pay = _s({k: v for k, v in obs.items() if str(k) in ks}, 0)
    if pay is _BAD: return None
    e = {"schema": "drift.observation/1", "outcome": "returned", "payload": pay}
    if ef:
        e["frame"] = {"writes": [
            str(k) for k, o in sorted((fr or {}).items())
            if (isinstance(o, int) and not isinstance(o, bool) and o > 0)
            or (isinstance(o, dict) and ((isinstance(o.get("writes"), int) and o["writes"] > 0) or (isinstance(o.get("writes"), list) and o["writes"]) or ("before" in o and "after" in o and not _values_equal(o["before"], o["after"]))))
        ]}
    return e if len(json.dumps(pay, ensure_ascii=False, separators=(",", ":")).encode("utf-8")) <= 4096 else None


def verify_plan_case(plan_doc, case_id, observed, frames=None):
    pc = plan_doc.get("cases", {}).get(case_id)
    if not isinstance(pc, dict): raise RuntimeError(f"unknown case {case_id}")
    rk = []
    for cl in pc.get("clauses", []):
        pred, ptr, exp = str(cl.get("pred", "")), str(cl.get("pointer", "")), cl.get("rel")
        if not isinstance(exp, dict): raise RuntimeError(f"missing precompiled rel in drift.bridge-plan/2 clause {pred}")
        rp = cl.get("peer_pointers") or {}
        pp = {str(k[5:] if str(k).startswith("then.") else k): str(v) for k, v in rp.items()} | {str(k): str(v) for k, v in rp.items()}
        we = {str(k[5:] if str(k).startswith("when.") else k): v for k, v in {**(pc.get("when") or {}), **(cl.get("when_peers") or {})}.items()}
        ok, act = _checks.resolve_observed_field(observed, pred, ptr, exp)
        check_value(pred, act, exp, ok, observed, pp, we)
        if str(cl.get("clause", "")).startswith("then.") and pred not in rk: rk.append(pred)
    sw = [str(x) for x in plan_doc.get("scope_writes", [])]
    ef = bool(pc.get("enforces_frame"))
    cw = list(pc.get("permitted_writes", [])) if ef else None
    _checks.verify_case_write_frames(sw, cw, frames, rk)
    ver = cw is None or all(f"@frame:{r}" in rk for r in sw)
    res = {"verified": ver, "read": rk}
    if ver and (oe := _obs(pc, observed, frames, ef)) is not None: res["observation"] = oe
    return res


def verify_case_observation(plan_doc, case_id, observed, frames=None):
    s = str(plan_doc.get("schema", ""))
    if s != "drift.bridge-plan/2": raise RuntimeError(f"unsupported bridge-plan schema {s!r} (expected drift.bridge-plan/2)")
    return verify_plan_case(plan_doc, case_id, observed, frames)


verify_case = verify_case_observation


def replay_counterexamples(cv, case_id, fixtures, runner, frames=None):
    cid, n = cv.get("id", ""), 0
    for fx in fixtures:
        if fx.get("contract") == cid and fx.get("case") == case_id:
            verify_case_observation(cv, case_id, runner(fx.get("witness", {}).get("when", {})), frames); n += 1
    return n


def emit_cobol_proof_shard(events_path, cv, runs, src_in, env_meta=None):
    p, lines, tests, classes, in_map = Path(events_path), [], [], [], {}
    for r in runs:
        tid = str(r["test"]); tests.append(tid)
        cls = tid.split("#", 1)[0]
        if cls not in classes: classes.append(cls)
        in_map[tid] = dict(src_in)
        ev = {"contract": cv["id"], "digest": cv["digest"], "cases": list(r["cases"]), "level": r.get("level", "unit"), "test": tid, "outcome": r["outcome"]}
        if r.get("read"): ev["read"] = list(r["read"])
        if cv.get("drift") == "0.3":
            ev.update({"schema": "0.3", "capabilities": ["rel-keys-guard/1", "rel-peer-sum/1", "rel-series/1", "rel-tol/1"]})
            if ev["outcome"] == "passed":
                if isinstance(r.get("observations"), dict) and r["observations"]: ev["observations"] = dict(r["observations"])
                elif isinstance(r.get("observation"), dict) and len(ev["cases"]) == 1: ev["observations"] = {ev["cases"][0]: r["observation"]}
        lines.append(json.dumps(ev, separators=(",", ":")))
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    env = {"toolchain": BRIDGE_RUNTIME_BASELINE, "deps": "copybook-lock-1", "config": "cobc-batch-1", "runner": "drift-cobol", "drift": "0.16.2", "adapter": VERSION, "policy": "core@1", **(env_meta or {})}
    p.with_suffix(".meta.json").write_text(json.dumps({"version": 1, "classes": classes, "tests": tests, "inputs": in_map, "env": env}, separators=(",", ":")) + "\n", encoding="utf-8")


def generate_cutover_parity_receipt(
    cv: dict[str, Any], req_ref: str, leg_t: str, cand_t: str,
    leg_s: str, cand_s: str, norm_ref: str, corp_ref: str,
    layout: list[dict[str, Any]], cases: list[dict[str, Any]],
    leg_fn: Callable[[str], str], cand_fn: Callable[[dict[str, Any]], dict[str, Any]],
    diffs: list[str] | None = None,
) -> dict[str, Any]:
    allow, leg_c, cand_c, div, eff, rb_ok = set(diffs or []), [], [], [], [], True
    for item in cases:
        cid, w = str(item["case"]), item.get("when", {})
        lo, co = unmarshal_record(layout, leg_fn(marshal_record(layout, w))), cand_fn(w)
        leg_c.append(cid); cand_c.append(cid)
        crt = unmarshal_record(layout, marshal_record(layout, co))
        for fld in layout:
            k, ptr = fld["key"], f"/record/{fld['key']}"
            if crt.get(k) != co.get(k):
                rb_ok = False
            if lo.get(k) != co.get(k) and ptr not in allow:
                div.append(f"{cid}:{ptr}")
    return {
        "schema": "drift.parity-receipt/1", "contract": cv["id"], "digest": cv["digest"],
        "requirement_ref": req_ref, "legacy_target": leg_t, "candidate_target": cand_t,
        "legacy_subject_ref": leg_s, "candidate_subject_ref": cand_s,
        "normalization_ref": norm_ref, "corpus_ref": corp_ref,
        "legacy_cases": sorted(set(leg_c)), "candidate_cases": sorted(set(cand_c)),
        "diverged_observations": sorted(set(div)), "effect_violations": eff,
        "frame_verified": True, "rollback_readback": "verified" if rb_ok else "failed",
        "outcome": "passed" if (not div and not eff and rb_ok) else "failed",
    }
