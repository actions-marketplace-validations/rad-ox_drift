#!/usr/bin/env python3
"""Project DRIFT gate or offline-verifier JSON verdicts to SARIF 2.1.0 and GitHub Step Summary Markdown."""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import re
import sys
from typing import Any

SARIF_SCHEMA = "https://json.schemastore.org/sarif-2.1.0.json"
ERROR_DOC_BASE = "https://github.com/rad-ox/drift/blob/main/docs/errors.md"


def _rule_meta(reason: str) -> tuple[str, str, str]:
    clean = reason.strip() or "proof.not_green"
    if clean.startswith("DR-E"):
        anchor = clean.lower()
        return (
            clean,
            f"DRIFT diagnostic {clean}",
            f"{ERROR_DOC_BASE}#{anchor}",
        )
    rule_id = f"drift/{clean}"
    descriptions = {
        "proof.not_green": "One or more declared contract requirements lack verified passing test evidence.",
        "contract.approval.stale": "Contract behaviour or assurance changed without a fresh owner approval seal (DR-E601).",
        "contract.approval.absent": "Contract has not been sealed by an authorized owner.",
        "oracle.self_stubbed": "Test fed a contract-generated stub output directly back into its own assertion.",
        "obs.frame_missing": "Case restricts permitted writes but test emitted no write-frame observation.",
    }
    desc = descriptions.get(clean, f"DRIFT release gate blocked on reason '{clean}'.")
    return rule_id, desc, ERROR_DOC_BASE


def build_sarif(report: dict[str, Any], version: str = "0.15.0") -> dict[str, Any]:
    contracts = report.get("contracts")
    if not isinstance(contracts, list):
        raise ValueError("input JSON must contain a 'contracts' list")

    rules_by_id: dict[str, dict[str, Any]] = {}
    results: list[dict[str, Any]] = []

    for entry in contracts:
        if not isinstance(entry, dict) or entry.get("ok") is True:
            continue
        cid = str(entry.get("id") or entry.get("contract") or "unknown-contract")
        cfile = str(entry.get("file") or f".drift/contracts/{cid}.toml").replace("\\", "/")
        if cfile.startswith("./"):
            cfile = cfile[2:]
        reasons = entry.get("reasons")
        if not isinstance(reasons, list) or not reasons:
            reasons = ["proof.not_green"]

        failing_reqs: list[str] = []
        for req in entry.get("results") or []:
            if isinstance(req, dict) and req.get("state") not in ("verified", "killed", "bound"):
                failing_reqs.append(f"{req.get('case', '?')}[{req.get('level', '?')}]={req.get('state', 'missing')}")

        gone = int(entry.get("gone") or 0)
        detail_suffix = ""
        if failing_reqs:
            detail_suffix += f" Unmet requirements: {', '.join(failing_reqs)}."
        if gone > 0:
            detail_suffix += f" Discarded orphaned/deleted test events (gone={gone})."

        for reason in reasons:
            r_str = str(reason)
            rule_id, short_desc, help_uri = _rule_meta(r_str)
            if rule_id not in rules_by_id:
                rules_by_id[rule_id] = {
                    "id": rule_id,
                    "shortDescription": {"text": short_desc},
                    "helpUri": help_uri,
                    "properties": {"tags": ["test-integrity", "release-gate", "drift"]},
                }
            fp_seed = f"{cfile}:{cid}:{r_str}".encode("utf-8")
            fp = hashlib.sha256(fp_seed).hexdigest()[:24]
            msg = f"Contract '{cid}' failed release gate ({r_str}).{detail_suffix}"
            results.append(
                {
                    "ruleId": rule_id,
                    "level": "error",
                    "message": {"text": msg},
                    "locations": [
                        {
                            "physicalLocation": {
                                "artifactLocation": {"uri": cfile, "uriBaseId": "%SRCROOT%"},
                                "region": {"startLine": 1},
                            }
                        }
                    ],
                    "partialFingerprints": {"driftContractReasonHash/v1": fp},
                }
            )

    return {
        "$schema": SARIF_SCHEMA,
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "DRIFT Release Gate",
                        "version": str(report.get("drift") or version),
                        "informationUri": "https://github.com/rad-ox/drift",
                        "rules": [rules_by_id[k] for k in sorted(rules_by_id)],
                    }
                },
                "results": results,
            }
        ],
    }


def _format_md_code_cell(val: str) -> str:
    clean = val.replace("\r", " ").replace("\n", " ").replace("|", r"\|")
    max_bt = max((len(m.group(0)) for m in re.finditer(r"`+", clean)), default=0)
    fence = "`" * (max_bt + 1)
    needs_pad = bool(clean) and (
        clean.startswith("`")
        or clean.endswith("`")
        or (clean.startswith(" ") and clean.endswith(" ") and clean.strip() != "")
    )
    return f"{fence} {clean} {fence}" if needs_pad else f"{fence}{clean}{fence}"


JUNIT_RATCHET_RULES: dict[str, tuple[str, str]] = {
    "drift/junit.tests_vanished": (
        "error",
        "Previously passing test vanished from head JUnit XML inventory.",
    ),
    "drift/junit.tests_newly_skipped": (
        "error",
        "Previously passing test turned skipped in head JUnit XML inventory.",
    ),
    "drift/junit.tests_failed": (
        "error",
        "Test failed or errored in head JUnit XML inventory.",
    ),
    "drift/junit.waiver_unmet": (
        "error",
        "Declared JUnit waiver requirement was not satisfied in head JUnit XML inventory.",
    ),
    "drift/junit.tests_added_skipped": (
        "note",
        "Advisory: newly added test is skipped in head JUnit XML inventory.",
    ),
}


_JUNIT_REQUIRED_BLOCKING_KEYS = ("vanished", "newly_skipped", "head_failures")
_JUNIT_BLOCKING_KEYS = _JUNIT_REQUIRED_BLOCKING_KEYS + ("waiver_errors",)
_JUNIT_OPTIONAL_LIST_KEYS = ("waiver_errors", "added_skipped", "added_passing", "waived")
_JUNIT_REASON_TO_KEY = {
    "junit.tests_vanished": "vanished",
    "junit.tests_newly_skipped": "newly_skipped",
    "junit.tests_failed": "head_failures",
    "junit.waiver_unmet": "waiver_errors",
}


def _import_drift_junit_ratchet():
    try:
        import drift_junit_ratchet
    except ImportError:
        here = str(pathlib.Path(__file__).resolve().parent)
        if here not in sys.path:
            sys.path.insert(0, here)
        import drift_junit_ratchet
    return drift_junit_ratchet


def _validate_junit_ratchet_report(diff: dict[str, Any]) -> bool:
    if not isinstance(diff, dict) or diff.get("schema") != "drift.junit-ratchet/1":
        raise ValueError("input JSON must be a 'drift.junit-ratchet/1' report")
    ok = diff.get("ok")
    if not isinstance(ok, bool):
        raise ValueError("drift.junit-ratchet/1 report 'ok' must be a boolean")
    for key in _JUNIT_REQUIRED_BLOCKING_KEYS:
        if key not in diff or not isinstance(diff[key], list):
            raise ValueError(f"drift.junit-ratchet/1 report must include list '{key}'")
    for key in _JUNIT_OPTIONAL_LIST_KEYS:
        if key in diff and not isinstance(diff[key], list):
            raise ValueError(f"drift.junit-ratchet/1 report '{key}' must be a list")
    has_blocking = any(bool(diff.get(key)) for key in _JUNIT_BLOCKING_KEYS)
    if ok is has_blocking:
        raise ValueError(
            f"inconsistent drift.junit-ratchet/1 verdict: ok={ok!r} contradicts blocking findings"
        )
    if "reasons" in diff:
        reasons = diff["reasons"]
        if not isinstance(reasons, list) or any(not isinstance(r, str) for r in reasons):
            raise ValueError("drift.junit-ratchet/1 report 'reasons' must be a list of strings")
        if ok and reasons:
            raise ValueError("inconsistent drift.junit-ratchet/1 verdict: ok=True with non-empty reasons")
        for reason_code, key in _JUNIT_REASON_TO_KEY.items():
            if (reason_code in reasons) != bool(diff.get(key)):
                raise ValueError(
                    f"inconsistent drift.junit-ratchet/1 reasons: '{reason_code}' contradicts '{key}'"
                )
    return ok


def build_junit_ratchet_sarif(diff: dict[str, Any], version: str = "0.15.0") -> dict[str, Any]:
    _validate_junit_ratchet_report(diff)

    rules_by_id: dict[str, dict[str, Any]] = {}
    results: list[dict[str, Any]] = []

    def _add_result(rule_id: str, fq_name: str, msg: str, fp_seed: str) -> None:
        level, short_desc = JUNIT_RATCHET_RULES[rule_id]
        if rule_id not in rules_by_id:
            rules_by_id[rule_id] = {
                "id": rule_id,
                "shortDescription": {"text": short_desc},
                "defaultConfiguration": {"level": level},
                "helpUri": ERROR_DOC_BASE,
                "properties": {"tags": ["test-integrity", "junit-ratchet", "drift"]},
            }
        fp = hashlib.sha256(fp_seed.encode("utf-8")).hexdigest()[:24]
        results.append(
            {
                "ruleId": rule_id,
                "level": level,
                "message": {"text": msg},
                "locations": [
                    {
                        "logicalLocations": [
                            {
                                "fullyQualifiedName": fq_name,
                                "kind": "function",
                            }
                        ]
                    }
                ],
                "partialFingerprints": {"driftJunitRatchetHash/v1": fp},
            }
        )

    for tid in diff.get("vanished") or []:
        t_str = str(tid)
        _add_result(
            "drift/junit.tests_vanished",
            t_str,
            f"Previously passing test '{t_str}' vanished from head JUnit XML inventory.",
            f"vanished:{t_str}",
        )
    for tid in diff.get("newly_skipped") or []:
        t_str = str(tid)
        _add_result(
            "drift/junit.tests_newly_skipped",
            t_str,
            f"Previously passing test '{t_str}' is now skipped in head JUnit XML inventory.",
            f"newly_skipped:{t_str}",
        )
    for tid in diff.get("head_failures") or []:
        t_str = str(tid)
        _add_result(
            "drift/junit.tests_failed",
            t_str,
            f"Test '{t_str}' failed in head JUnit XML inventory.",
            f"head_failures:{t_str}",
        )
    for item in diff.get("waiver_errors") or []:
        if isinstance(item, dict):
            old_id = str(item.get("old_id") or "")
            new_id = str(item.get("new_id") or "")
            err = str(item.get("error") or f"waiver for '{old_id}' unmet")
            fq = old_id or new_id or "waiver"
            msg = f"Unmet JUnit waiver for '{old_id}' -> '{new_id}': {err}" if new_id else f"Unmet JUnit waiver for '{old_id}': {err}"
            fp_seed = f"waiver_errors:{old_id}:{new_id}"
        else:
            fq = str(item)
            msg = f"Unmet JUnit waiver: {fq}"
            fp_seed = f"waiver_errors:{fq}"
        _add_result("drift/junit.waiver_unmet", fq, msg, fp_seed)
    for tid in diff.get("added_skipped") or []:
        t_str = str(tid)
        _add_result(
            "drift/junit.tests_added_skipped",
            t_str,
            f"Advisory: newly added test '{t_str}' is skipped in head JUnit XML inventory.",
            f"added_skipped:{t_str}",
        )

    return {
        "$schema": SARIF_SCHEMA,
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "DRIFT JUnit Ratchet",
                        "version": str(version),
                        "informationUri": "https://github.com/rad-ox/drift",
                        "rules": [rules_by_id[k] for k in sorted(rules_by_id)],
                    }
                },
                "results": results,
            }
        ],
    }


def _count_contract_proofs(contract: dict[str, Any]) -> tuple[int, int, int]:
    reqs = [r for r in (contract.get("results") or []) if isinstance(r, dict)]
    verified = sum(1 for r in reqs if r.get("state") in ("verified", "killed"))
    bound = sum(1 for r in reqs if r.get("state") == "bound")
    return verified, bound, len(reqs)


def _format_contract_row(c: dict[str, Any]) -> str:
    cid_cell = _format_md_code_cell(str(c.get("id") or c.get("contract") or "unknown"))
    ok = bool(c.get("ok", False))
    ver_cnt, bnd_cnt, tot_cnt = _count_contract_proofs(c)
    gone = int(c.get("gone") or 0)
    reasons = ", ".join(_format_md_code_cell(str(r)) for r in (c.get("reasons") or [])) or "—"
    verdict_str = "PASS" if ok else "FAIL"
    return f"| {cid_cell} | **{verdict_str}** | {ver_cnt}v / {bnd_cnt}b ({tot_cnt}) | {gone} | {reasons} |"


def render_step_summary(report: dict[str, Any]) -> str:
    contracts = report.get("contracts")
    if not isinstance(contracts, list):
        raise ValueError("input JSON must contain a 'contracts' list")

    total = len(contracts)
    failed = [c for c in contracts if isinstance(c, dict) and not c.get("ok", False)]
    all_ok = len(failed) == 0 and bool(report.get("ok", len(failed) == 0))
    badge = "Passed" if all_ok else "Blocked"
    lines = [
        f"## DRIFT Release Gate — {badge} ({total - len(failed)}/{total} contracts green)",
        "",
        "| Contract | Verdict | Verified / Bound | Gone | Blocking Reasons |",
        "|---|---:|---:|---:|---|",
    ]
    for c in contracts:
        if not isinstance(c, dict):
            continue
        lines.append(_format_contract_row(c))

    if failed:
        lines.extend(
            [
                "",
                "> Inspect error causes and fixes in [`docs/errors.md`](https://github.com/rad-ox/drift/blob/main/docs/errors.md) or run `drift explain <CODE>`.",
            ]
        )
    return "\n".join(lines) + "\n"


def _validate_base_replay_report(report: dict[str, Any]) -> None:
    if report.get("schema") != "drift.base-replay/1":
        raise ValueError("replay JSON must have schema 'drift.base-replay/1'")
    if report.get("state") not in ("green", "broken_base_tests", "uncomparable"):
        raise ValueError("replay JSON has invalid 'state'")
    if not isinstance(report.get("ok"), bool):
        raise ValueError("replay JSON missing boolean 'ok'")


def _replay_meta(report: dict[str, Any], base_override: str = "") -> dict[str, Any]:
    _validate_base_replay_report(report)
    overlaid = report.get("overlaid_blobs")
    has_overlaid_key = "overlaid_blobs" in report and isinstance(overlaid, dict)
    replayed = len(overlaid) if isinstance(overlaid, dict) else 0
    exhausted_raw = report.get("budget_exhausted_targets")
    exhausted = len(exhausted_raw) if isinstance(exhausted_raw, list) else 0
    candidates = replayed + exhausted
    base_sha = str(report.get("base_sha") or base_override or "").strip()
    broken = [x for x in (report.get("broken_tests") or []) if isinstance(x, dict)]
    reasons = [str(r) for r in (report.get("reasons") or [])]
    return {
        "state": str(report["state"]),
        "base_sha": base_sha,
        "short_base": base_sha[:7] if base_sha else "",
        "replayed": replayed,
        "exhausted": exhausted,
        "candidates": candidates,
        "has_overlaid_key": has_overlaid_key,
        "broken": broken,
        "reasons": reasons,
    }


def _format_replay_row(label: str, meta: dict[str, Any]) -> str:
    st = meta["state"]
    if st == "broken_base_tests":
        badge = "FAIL"
    elif st == "uncomparable":
        badge = "UNCOMPARABLE"
    elif meta["candidates"] == 0:
        badge = "NO ELIGIBLE TESTS"
    else:
        badge = "PASS"
    parts: list[str] = []
    if meta["short_base"]:
        parts.append(f"base {_format_md_code_cell(meta['short_base'])}")
    if meta["candidates"] == 0:
        parts.append("0 eligible test files (no replay executed)")
    elif meta["exhausted"] > 0:
        parts.append(f"{meta['replayed']} of {meta['candidates']} — incomplete comparison")
    else:
        parts.append(f"{meta['replayed']} of {meta['candidates']} files replayed")
    if meta["reasons"]:
        parts.append(", ".join(_format_md_code_cell(r) for r in meta["reasons"]))
    elif meta["broken"]:
        parts.append(f"{len(meta['broken'])} broken")
    elif meta["candidates"] > 0:
        parts.append("0 broken")
    return f"| {label} | **{badge}** | {' · '.join(parts)} |"


def _format_witness_kv(mapping: Any) -> str:
    if not isinstance(mapping, dict) or not mapping:
        return "{}"
    return ", ".join(f"{k}={json.dumps(mapping[k], sort_keys=True)}" for k in sorted(mapping))


def _extract_relaxation_witnesses(doc: dict[str, Any]) -> list[dict[str, str]]:
    entries: list[dict[str, Any]] = []
    if isinstance(doc.get("contracts"), list):
        entries.extend(c for c in doc["contracts"] if isinstance(c, dict))
    elif isinstance(doc.get("behavior_deltas"), list):
        entries.extend(c for c in doc["behavior_deltas"] if isinstance(c, dict))
    else:
        entries.append(doc)
    out: list[dict[str, str]] = []
    for entry in entries:
        raw_w = entry.get("relaxation_witnesses")
        if not isinstance(raw_w, list) or not raw_w:
            continue
        cm = entry.get("contract") if isinstance(entry.get("contract"), dict) else {}
        cid = str(cm.get("id") or entry.get("id") or entry.get("contract_id") or entry.get("file") or "contract")
        raw_owners = entry.get("notify_owners")
        owners = [str(o) for o in raw_owners if isinstance(o, str) and o.strip()] if isinstance(raw_owners, list) else []
        if not owners:
            own = str(entry.get("owner") or entry.get("approver") or "").strip()
            if own:
                owners = [own]
        for w in raw_w:
            if not isinstance(w, dict):
                continue
            case_id = str(w.get("case") or "case")
            kind = str(w.get("kind") or "")
            pred = str(w.get("predicate") or "")
            if kind in ("then.widened", "writes.widened"):
                when_s = _format_witness_kv(w.get("when"))
                adm_s = json.dumps(w.get("admitted_after"), sort_keys=True)
                detail = f"when {when_s} now admits {adm_s}"
            elif kind in ("when.narrowed", "when.shifted"):
                uncov_s = _format_witness_kv(w.get("uncovered_when"))
                detail = f"drops when {uncov_s}"
            else:
                detail = str(w.get("witness") or json.dumps(w, sort_keys=True))
            out.append({
                "contract": cid,
                "case": case_id,
                "predicate": pred,
                "kind": kind or "relaxed",
                "detail": detail,
                "owners": ", ".join(owners),
            })
    return out


def render_correctness_receipt(
    gate_report: dict[str, Any] | None = None,
    junit_report: dict[str, Any] | None = None,
    replay_report: dict[str, Any] | None = None,
    *,
    release_replay_report: dict[str, Any] | None = None,
    release_base_sha: str = "",
    review_delta_report: dict[str, Any] | None = None,
    gate_error: str = "",
    parity_note: str = "",
    cross_verify_note: str = "",
    commit_sha: str = "",
) -> str:
    if (
        gate_report is None
        and junit_report is None
        and replay_report is None
        and release_replay_report is None
        and review_delta_report is None
        and not gate_error
        and not parity_note
    ):
        raise ValueError("correctness receipt requires at least one report or error")

    contracts: list[dict[str, Any]] = []
    failed_contracts: list[dict[str, Any]] = []
    green_contracts: list[dict[str, Any]] = []
    ver_total = bnd_total = case_total = 0
    gate_ok = True
    if gate_report is not None:
        raw_c = gate_report.get("contracts")
        if not isinstance(raw_c, list):
            raise ValueError("gate JSON must contain a 'contracts' list")
        contracts = [c for c in raw_c if isinstance(c, dict)]
        failed_contracts = [c for c in contracts if not c.get("ok", False)]
        green_contracts = [c for c in contracts if c.get("ok", False)]
        for c in contracts:
            v, b, t = _count_contract_proofs(c)
            ver_total += v
            bnd_total += b
            case_total += t
        gate_ok = len(failed_contracts) == 0 and bool(gate_report.get("ok", len(failed_contracts) == 0))

    junit_ok = True
    junit_vanished = junit_skipped = junit_failed = 0
    if junit_report is not None:
        junit_ok = _validate_junit_ratchet_report(junit_report)
        junit_vanished = len(junit_report.get("vanished") or [])
        junit_skipped = len(junit_report.get("newly_skipped") or [])
        junit_failed = len(junit_report.get("head_failures") or [])

    r_meta = _replay_meta(replay_report) if replay_report is not None else None
    rel_meta = (
        _replay_meta(release_replay_report, release_base_sha)
        if release_replay_report is not None
        else None
    )
    witnesses = _extract_relaxation_witnesses(review_delta_report) if review_delta_report is not None else []
    active_broken = (
        r_meta
        if (r_meta and r_meta["state"] == "broken_base_tests")
        else (rel_meta if (rel_meta and rel_meta["state"] == "broken_base_tests") else None)
    )
    active_uncomp = (
        r_meta
        if (r_meta and r_meta["state"] == "uncomparable")
        else (rel_meta if (rel_meta and rel_meta["state"] == "uncomparable") else None)
    )

    short_sha = commit_sha.strip()[:7] if commit_sha.strip() else ""
    sha_suffix = f" · {_format_md_code_cell(short_sha)}" if short_sha else ""

    lines: list[str] = []
    if gate_error or parity_note:
        lines.append(f"**DRIFT ✗ Blocked** · verification error{sha_suffix}")
        if gate_error:
            lines.extend(["", f"> {_format_md_code_cell(gate_error)}"])
        if parity_note:
            lines.extend(["", parity_note.strip()])
    elif active_broken is not None:
        broken_list = active_broken["broken"]
        n_brk = len(broken_list) or 1
        c_summary = f"{len(green_contracts)}/{len(contracts)} contracts green" if gate_report is not None else "contracts: none yet"
        base_tag = f" (base {_format_md_code_cell(active_broken['short_base'])})" if active_broken["short_base"] else ""
        lines.append(f"**DRIFT ✗ Blocked** · {n_brk} base test(s) failed on this PR's code{base_tag} · {c_summary}{sha_suffix}")
        lines.append("")
        for bt in broken_list[:5]:
            node = _format_md_code_cell(str(bt.get("node") or bt.get("file") or "base-test"))
            exp = _format_md_code_cell(str(bt.get("expectation") or bt.get("snippet") or "assertion failed"))
            lines.append(f"- **Failed base test:** {node} — {exp}")
        first_node = str((broken_list[0].get("node") if broken_list else "") or "test_case")
        lines.extend(
            [
                "",
                "- **Intended change?** Request a non-author approving review or bind `.drift/replay-ack.toml` to this `head_sha`.",
                f"- **Not intended?** Pin this behaviour with {_format_md_code_cell(f'drift start <owner> --pin {first_node}')}.",
            ]
        )
    elif not gate_ok or not junit_ok:
        parts: list[str] = []
        if gate_report is not None and not gate_ok:
            parts.append(f"{len(failed_contracts)}/{len(contracts)} contract(s) failing ({ver_total} verified, {bnd_total} bound)")
        if junit_report is not None and not junit_ok:
            parts.append(f"JUnit ratchet: {junit_vanished} vanished, {junit_skipped} newly skipped, {junit_failed} failed")
        lines.append(f"**DRIFT ✗ Blocked** · {' · '.join(parts)}{sha_suffix}")
    elif active_uncomp is not None:
        rsn_str = ", ".join(_format_md_code_cell(r) for r in active_uncomp["reasons"]) or "`baseline_unknown`"
        cmp_part = (
            f" · {active_uncomp['replayed']} of {active_uncomp['candidates']} — incomplete comparison"
            if active_uncomp["exhausted"] > 0
            else ""
        )
        lines.append(f"**DRIFT ◌ Not Comparable**{cmp_part} · no verdict on test erosion for this run ({rsn_str}){sha_suffix}")
    else:
        parts = []
        if gate_report is not None:
            parts.append(f"{len(contracts)} contract(s) green ({ver_total} verified, {bnd_total} bound)")
        if r_meta is not None:
            if r_meta["candidates"] > 0:
                b_tag = f", base {_format_md_code_cell(r_meta['short_base'])}" if r_meta["short_base"] else ""
                parts.append(f"0 base tests broken ({r_meta['replayed']} of {r_meta['candidates']} files replayed{b_tag})")
            elif r_meta["has_overlaid_key"]:
                parts.append("0 eligible base test files (no replay executed)")
            else:
                parts.append("0 base tests broken (0 eligible test files)")
        if rel_meta is not None:
            b_tag = f" {_format_md_code_cell(rel_meta['short_base'])}" if rel_meta["short_base"] else ""
            if rel_meta["candidates"] > 0:
                parts.append(f"release base{b_tag}: {rel_meta['replayed']} of {rel_meta['candidates']} files replayed")
            else:
                parts.append(f"release base{b_tag}: 0 eligible test files")
        if junit_report is not None:
            parts.append(f"0 tests vanished ({int(junit_report.get('head_total') or 0)} JUnit)")
        if witnesses:
            parts.append(f"{len(witnesses)} behaviour relaxation witness(es)")
        lines.append(f"**DRIFT ✓ Passed** · {' · '.join(parts)}{sha_suffix}")

    if witnesses:
        lines.extend(["", "**Behaviour Relaxations (`review --delta`):**"])
        for w in witnesses[:10]:
            rule = f"{w['case']}.{w['predicate']}" if w["predicate"] else w["case"]
            own_s = f" *(owner: {_format_md_code_cell(w['owners'])})*" if w["owners"] else ""
            lines.append(
                f"- {_format_md_code_cell(w['contract'])} · {_format_md_code_cell(rule)} "
                f"({_format_md_code_cell(w['kind'])}): {_format_md_code_cell(w['detail'])}{own_s}"
            )

    if failed_contracts:
        lines.extend(
            [
                "",
                "| Contract | Verdict | Verified / Bound | Gone | Blocking Reasons |",
                "|---|---:|---:|---:|---|",
            ]
        )
        for c in failed_contracts:
            lines.append(_format_contract_row(c))

    if junit_report is not None and not junit_ok:
        lines.extend(["", _import_drift_junit_ratchet().render_summary(junit_report).strip()])

    summary_label = f"Receipt ({len(green_contracts)} green contract(s))" if green_contracts else "Receipt"
    lines.extend(["", "<details>", f"<summary>{summary_label}</summary>", "", "| Check | Status | Detail |", "|---|---|---|"])
    if gate_report is not None:
        g_st = "PASS" if gate_ok else "FAIL"
        lines.append(
            f"| Contracts | **{g_st}** | {len(green_contracts)}/{len(contracts)} green · {ver_total} verified · {bnd_total} bound · {case_total} total cases |"
        )
    if r_meta is not None:
        lines.append(_format_replay_row("Base-Tests Replay", r_meta))
    if rel_meta is not None:
        lines.append(_format_replay_row("Release Base Replay", rel_meta))
    elif release_base_sha.strip():
        rel_short = release_base_sha.strip()[:7]
        lines.append(f"| Release Base Replay | **NOT RUN** | base {_format_md_code_cell(rel_short)} · no release replay report supplied |")
    if junit_report is not None:
        j_st = "PASS" if junit_ok else "FAIL"
        lines.append(
            f"| JUnit Ratchet | **{j_st}** | base={int(junit_report.get('base_total') or 0)} · head={int(junit_report.get('head_total') or 0)} · vanished={junit_vanished} · skipped={junit_skipped} |"
        )
    if review_delta_report is not None:
        w_st = "RELAXED" if witnesses else "PASS"
        lines.append(f"| Review Delta | **{w_st}** | {len(witnesses)} relaxation witness(es) |")
    if parity_note:
        lines.append(f"| Cross-Verify | **FAIL** | {_format_md_code_cell(parity_note.strip())} |")
    if cross_verify_note and not parity_note:
        lines.append(f"| Cross-Verify | **NOT RUN** | {_format_md_code_cell(cross_verify_note.strip())} |")

    if green_contracts:
        lines.extend(["", "| Contract | Verdict | Verified / Bound | Gone | Blocking Reasons |", "|---|---:|---:|---:|---|"])
        for c in green_contracts:
            lines.append(_format_contract_row(c))

    lines.extend(["", "</details>"])

    if failed_contracts or not junit_ok or active_broken is not None:
        lines.extend(
            [
                "",
                "> Inspect error causes and fixes in [`docs/errors.md`](https://github.com/rad-ox/drift/blob/main/docs/errors.md) or run `drift explain <CODE>`.",
            ]
        )
    return "\n".join(lines) + "\n"


def _write_target(target: str, text: str) -> None:
    if target == "-":
        sys.stdout.write(text)
        return
    p = pathlib.Path(target)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def _load_json_obj(path_str: str, label: str) -> dict[str, Any]:
    raw = pathlib.Path(path_str).read_text(encoding="utf-8")
    if not raw.strip():
        raise ValueError(f"empty {label} JSON input")
    doc = json.loads(raw)
    if not isinstance(doc, dict):
        raise ValueError(f"{label} JSON top-level value must be an object")
    return doc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", default="-", help="Gate or drift_verify.py JSON path ('-' for stdin)")
    parser.add_argument("--sarif", default="", help="Output path for SARIF 2.1.0 JSON ('-' for stdout)")
    parser.add_argument("--summary", default="", help="Output path for GitHub Step Summary Markdown ('-' for stdout)")
    parser.add_argument("--fail-on-not-green", action="store_true", help="Exit 1 when report is not green")
    parser.add_argument("--compose", action="store_true", help="Compose a unified Correctness Receipt from step artifacts")
    parser.add_argument("--gate-json", default="", help="Optional normalized gate JSON path for --compose")
    parser.add_argument("--gate-error", default="", help="Optional gate error message for --compose")
    parser.add_argument("--parity-note", default="", help="Optional cross-verify note for --compose")
    parser.add_argument("--cross-verify-note", default="", help="Optional cross-verify not-run note for --compose")
    parser.add_argument("--junit-json", default="", help="Optional JUnit ratchet JSON path for --compose")
    parser.add_argument("--replay-json", default="", help="Optional Base-Tests Replay JSON path for --compose")
    parser.add_argument("--release-replay-json", default="", help="Optional second Base-Tests Replay JSON against validated release base")
    parser.add_argument("--release-base-sha", default="", help="Optional validated release base SHA for second replay row")
    parser.add_argument("--review-delta-json", default="", help="Optional drift review --delta JSON path for relaxation witnesses")
    parser.add_argument("--commit-sha", default="", help="Optional commit SHA for --compose header")
    args = parser.parse_args(argv)

    if args.compose:
        try:
            gate_doc = _load_json_obj(args.gate_json, "gate") if args.gate_json else None
            junit_doc = _load_json_obj(args.junit_json, "junit") if args.junit_json else None
            replay_doc = _load_json_obj(args.replay_json, "replay") if args.replay_json else None
            rel_replay_doc = (
                _load_json_obj(args.release_replay_json, "release-replay")
                if args.release_replay_json
                else None
            )
            review_delta_doc = (
                _load_json_obj(args.review_delta_json, "review-delta")
                if args.review_delta_json
                else None
            )
            receipt_md = render_correctness_receipt(
                gate_report=gate_doc,
                junit_report=junit_doc,
                replay_report=replay_doc,
                release_replay_report=rel_replay_doc,
                release_base_sha=args.release_base_sha,
                review_delta_report=review_delta_doc,
                gate_error=args.gate_error,
                parity_note=args.parity_note,
                cross_verify_note=args.cross_verify_note,
                commit_sha=args.commit_sha,
            )
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            print(f"drift_sarif: {exc}", file=sys.stderr)
            return 2
        _write_target(args.summary or "-", receipt_md)
        return 0

    try:
        raw = sys.stdin.read() if args.input == "-" else pathlib.Path(args.input).read_text(encoding="utf-8")
        if not raw.strip():
            raise ValueError("empty gate/verifier JSON input")
        report = json.loads(raw)
        if not isinstance(report, dict):
            raise ValueError("top-level JSON value must be an object")
        if report.get("schema") == "drift.junit-ratchet/1":
            all_ok = _validate_junit_ratchet_report(report)
            sarif_doc = build_junit_ratchet_sarif(report)
            summary_md = _import_drift_junit_ratchet().render_summary(report) if args.summary else ""
        else:
            sarif_doc = build_sarif(report)
            summary_md = render_step_summary(report)
            all_ok = bool(report.get("ok", True)) and all(
                bool(c.get("ok", False)) for c in report.get("contracts", []) if isinstance(c, dict)
            )
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"drift_sarif: {exc}", file=sys.stderr)
        return 2

    sarif_out = args.sarif or ("-" if not args.summary else "")
    if sarif_out:
        _write_target(sarif_out, json.dumps(sarif_doc, indent=2, sort_keys=True) + "\n")
    if args.summary:
        _write_target(args.summary, summary_md)

    if args.fail_on_not_green and not all_ok:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
