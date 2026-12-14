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


def build_sarif(report: dict[str, Any], version: str = "0.16.2") -> dict[str, Any]:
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


def build_junit_ratchet_sarif(diff: dict[str, Any], version: str = "0.16.2") -> dict[str, Any]:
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


def _import_receipt_renderer():
    try:
        import drift_sarif_receipt
    except ImportError:
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
        import drift_sarif_receipt
    return drift_sarif_receipt


def _validate_base_replay_report(report: dict[str, Any]) -> None:
    _import_receipt_renderer().validate_base_replay_report(report)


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
    return _import_receipt_renderer().render_correctness_receipt(
        gate_report=gate_report,
        junit_report=junit_report,
        replay_report=replay_report,
        release_replay_report=release_replay_report,
        release_base_sha=release_base_sha,
        review_delta_report=review_delta_report,
        gate_error=gate_error,
        parity_note=parity_note,
        cross_verify_note=cross_verify_note,
        commit_sha=commit_sha,
        code_cell=_format_md_code_cell,
        count_contract_proofs=_count_contract_proofs,
        validate_junit_ratchet_report=_validate_junit_ratchet_report,
        format_contract_row=_format_contract_row,
        render_junit_summary=lambda rep: _import_drift_junit_ratchet().render_summary(rep),
    )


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
