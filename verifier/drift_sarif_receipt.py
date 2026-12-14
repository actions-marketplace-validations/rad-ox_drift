#!/usr/bin/env python3
"""Correctness receipt Markdown renderer extracted from drift_sarif.py (MIT, stdlib-only)."""
from __future__ import annotations

import json
from typing import Any, Callable


def validate_base_replay_report(report: dict[str, Any]) -> None:
    if report.get("schema") != "drift.base-replay/1":
        raise ValueError("replay JSON must have schema 'drift.base-replay/1'")
    if report.get("state") not in ("green", "broken_base_tests", "uncomparable"):
        raise ValueError("replay JSON has invalid 'state'")
    if not isinstance(report.get("ok"), bool):
        raise ValueError("replay JSON missing boolean 'ok'")


def replay_meta(report: dict[str, Any], base_override: str = "") -> dict[str, Any]:
    validate_base_replay_report(report)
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


def format_replay_row(label: str, meta: dict[str, Any], code_cell: Callable[[str], str]) -> str:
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
        parts.append(f"base {code_cell(meta['short_base'])}")
    if meta["candidates"] == 0:
        parts.append("0 eligible test files (no replay executed)")
    elif meta["exhausted"] > 0:
        parts.append(f"{meta['replayed']} of {meta['candidates']} — incomplete comparison")
    else:
        parts.append(f"{meta['replayed']} of {meta['candidates']} files replayed")
    if meta["reasons"]:
        parts.append(", ".join(code_cell(r) for r in meta["reasons"]))
    elif meta["broken"]:
        parts.append(f"{len(meta['broken'])} broken")
    elif meta["candidates"] > 0:
        parts.append("0 broken")
    return f"| {label} | **{badge}** | {' · '.join(parts)} |"


def format_witness_kv(mapping: Any) -> str:
    if not isinstance(mapping, dict) or not mapping:
        return "{}"
    return ", ".join(f"{k}={json.dumps(mapping[k], sort_keys=True)}" for k in sorted(mapping))


def extract_relaxation_witnesses(doc: dict[str, Any]) -> list[dict[str, str]]:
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
                when_s = format_witness_kv(w.get("when"))
                adm_s = json.dumps(w.get("admitted_after"), sort_keys=True)
                detail = f"when {when_s} now admits {adm_s}"
            elif kind in ("when.narrowed", "when.shifted"):
                uncov_s = format_witness_kv(w.get("uncovered_when"))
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
    code_cell: Callable[[str], str],
    count_contract_proofs: Callable[[dict[str, Any]], tuple[int, int, int]],
    validate_junit_ratchet_report: Callable[[dict[str, Any]], bool],
    format_contract_row: Callable[[dict[str, Any]], str],
    render_junit_summary: Callable[[dict[str, Any]], str],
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
            v, b, t = count_contract_proofs(c)
            ver_total += v
            bnd_total += b
            case_total += t
        gate_ok = len(failed_contracts) == 0 and bool(gate_report.get("ok", len(failed_contracts) == 0))

    junit_ok = True
    junit_vanished = junit_skipped = junit_failed = 0
    if junit_report is not None:
        junit_ok = validate_junit_ratchet_report(junit_report)
        junit_vanished = len(junit_report.get("vanished") or [])
        junit_skipped = len(junit_report.get("newly_skipped") or [])
        junit_failed = len(junit_report.get("head_failures") or [])

    r_meta = replay_meta(replay_report) if replay_report is not None else None
    rel_meta = (
        replay_meta(release_replay_report, release_base_sha)
        if release_replay_report is not None
        else None
    )
    witnesses = extract_relaxation_witnesses(review_delta_report) if review_delta_report is not None else []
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
    sha_suffix = f" · {code_cell(short_sha)}" if short_sha else ""

    lines: list[str] = []
    if gate_error or parity_note:
        lines.append(f"**DRIFT ✗ Blocked** · verification error{sha_suffix}")
        if gate_error:
            lines.extend(["", f"> {code_cell(gate_error)}"])
        if parity_note:
            lines.extend(["", parity_note.strip()])
    elif active_broken is not None:
        broken_list = active_broken["broken"]
        n_brk = len(broken_list) or 1
        c_summary = f"{len(green_contracts)}/{len(contracts)} contracts green" if gate_report is not None else "contracts: none yet"
        base_tag = f" (base {code_cell(active_broken['short_base'])})" if active_broken["short_base"] else ""
        lines.append(f"**DRIFT ✗ Blocked** · {n_brk} base test(s) failed on this PR's code{base_tag} · {c_summary}{sha_suffix}")
        lines.append("")
        for bt in broken_list[:5]:
            node = code_cell(str(bt.get("node") or bt.get("file") or "base-test"))
            exp = code_cell(str(bt.get("expectation") or bt.get("snippet") or "assertion failed"))
            lines.append(f"- **Failed base test:** {node} — {exp}")
        first_node = str((broken_list[0].get("node") if broken_list else "") or "test_case")
        lines.extend(
            [
                "",
                "- **Intended change?** Request a non-author approving review or bind `.drift/replay-ack.toml` to this `head_sha`.",
                f"- **Not intended?** Pin this behaviour with {code_cell(f'drift start <owner> --pin {first_node}')}.",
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
        rsn_str = ", ".join(code_cell(r) for r in active_uncomp["reasons"]) or "`baseline_unknown`"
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
                b_tag = f", base {code_cell(r_meta['short_base'])}" if r_meta["short_base"] else ""
                parts.append(f"0 base tests broken ({r_meta['replayed']} of {r_meta['candidates']} files replayed{b_tag})")
            elif r_meta["has_overlaid_key"]:
                parts.append("0 eligible base test files (no replay executed)")
            else:
                parts.append("0 base tests broken (0 eligible test files)")
        if rel_meta is not None:
            b_tag = f" {code_cell(rel_meta['short_base'])}" if rel_meta["short_base"] else ""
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
            own_s = f" *(owner: {code_cell(w['owners'])})*" if w["owners"] else ""
            lines.append(
                f"- {code_cell(w['contract'])} · {code_cell(rule)} "
                f"({code_cell(w['kind'])}): {code_cell(w['detail'])}{own_s}"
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
            lines.append(format_contract_row(c))

    if junit_report is not None and not junit_ok:
        lines.extend(["", render_junit_summary(junit_report).strip()])

    summary_label = f"Receipt ({len(green_contracts)} green contract(s))" if green_contracts else "Receipt"
    lines.extend(["", "<details>", f"<summary>{summary_label}</summary>", "", "| Check | Status | Detail |", "|---|---|---|"])
    if gate_report is not None:
        g_st = "PASS" if gate_ok else "FAIL"
        lines.append(
            f"| Contracts | **{g_st}** | {len(green_contracts)}/{len(contracts)} green · {ver_total} verified · {bnd_total} bound · {case_total} total cases |"
        )
    if r_meta is not None:
        lines.append(format_replay_row("Base-Tests Replay", r_meta, code_cell))
    if rel_meta is not None:
        lines.append(format_replay_row("Release Base Replay", rel_meta, code_cell))
    elif release_base_sha.strip():
        rel_short = release_base_sha.strip()[:7]
        lines.append(f"| Release Base Replay | **NOT RUN** | base {code_cell(rel_short)} · no release replay report supplied |")
    if junit_report is not None:
        j_st = "PASS" if junit_ok else "FAIL"
        lines.append(
            f"| JUnit Ratchet | **{j_st}** | base={int(junit_report.get('base_total') or 0)} · head={int(junit_report.get('head_total') or 0)} · vanished={junit_vanished} · skipped={junit_skipped} |"
        )
    if review_delta_report is not None:
        w_st = "RELAXED" if witnesses else "PASS"
        lines.append(f"| Review Delta | **{w_st}** | {len(witnesses)} relaxation witness(es) |")
    if parity_note:
        lines.append(f"| Cross-Verify | **FAIL** | {code_cell(parity_note.strip())} |")
    if cross_verify_note and not parity_note:
        lines.append(f"| Cross-Verify | **NOT RUN** | {code_cell(cross_verify_note.strip())} |")

    if green_contracts:
        lines.extend(["", "| Contract | Verdict | Verified / Bound | Gone | Blocking Reasons |", "|---|---:|---:|---:|---|"])
        for c in green_contracts:
            lines.append(format_contract_row(c))

    lines.extend(["", "</details>"])

    if failed_contracts or not junit_ok or active_broken is not None:
        lines.extend(
            [
                "",
                "> Inspect error causes and fixes in [`docs/errors.md`](https://github.com/rad-ox/drift/blob/main/docs/errors.md) or run `drift explain <CODE>`.",
            ]
        )
    return "\n".join(lines) + "\n"
