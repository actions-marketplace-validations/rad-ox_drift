#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Zero-dependency MIT pre-reveal PREDICT companion and exportable case drafter (D530)."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from drift_evidence import DuplicateKeyError, _profile as validate_profile, _unique_pairs, _utc as normalize_clock, _valid_envelope as valid_envelope
from drift_verify_base import canonical_json
from drift_verify_obs import _cl as eval_clause_03

PROMPT_SCHEMA = "drift.predict-prompt/1"
REVEAL_SCHEMA = "drift.predict-reveal/1"
DRAFT_SCHEMA = "drift.predict-draft/1"
MAX_BYTES = 1024 * 1024
WITNESS_SEMANTICS = ("gap_witness", "defect_witness", "unresolved_policy")
SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}\Z")
SHA_RE = re.compile(r"^sha256:[0-9a-f]{64}\Z")


def _sha256_bytes(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def _read_confined_bytes(path: Path) -> bytes:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"must be a regular non-symlink file: {path}")
    raw = path.read_bytes()
    if len(raw) > MAX_BYTES:
        raise ValueError(f"file exceeds {MAX_BYTES} bytes: {path}")
    return raw


def _parse_json_obj(raw_bytes: bytes) -> dict[str, Any]:
    def _bad(val: str) -> None:
        raise ValueError(f"invalid JSON constant: {val}")

    doc = json.loads(raw_bytes.decode("utf-8"), object_pairs_hook=_unique_pairs, parse_constant=_bad)
    if not isinstance(doc, dict):
        raise ValueError("JSON root must be an object")
    return doc


def _slugify(raw: str, fallback: str = "predicted-case") -> str:
    s = re.sub(r"[^a-z0-9_-]+", "-", str(raw or "").strip().lower()).strip("-_")
    if not s:
        s = fallback
    if not s[0].isalnum():
        s = "c-" + s
    return s[:64]


def _toml_key(key: Any) -> str:
    s = str(key)
    if not s or any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in s):
        raise ValueError("invalid TOML key")
    if re.match(r"^[A-Za-z0-9_-]+\Z", s):
        return s
    return json.dumps(s, ensure_ascii=False)


def _toml_val(val: Any) -> str:
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, int):
        return str(val)
    if isinstance(val, float):
        return repr(val)
    if isinstance(val, str):
        return json.dumps(val, ensure_ascii=False)
    if isinstance(val, list):
        return "[" + ", ".join(_toml_val(x) for x in val) + "]"
    if isinstance(val, dict):
        items = [f"{_toml_key(k)} = {_toml_val(val[k])}" for k in sorted(val.keys())]
        return "{ " + ", ".join(items) + " }"
    return json.dumps(str(val), ensure_ascii=False)


def render_case_toml(case_id: str, when_map: dict[str, Any], then_map: dict[str, Any], writes: list[str] | None = None) -> str:
    cid = _slugify(case_id)
    lines = [f"[cases.{cid}]", 'at = ["unit"]']
    if writes is not None:
        lines.append(f"writes = {_toml_val(writes)}")
    for k in sorted(when_map.keys()):
        lines.append(f"when.{_toml_key(k)} = {_toml_val(when_map[k])}")
    for k in sorted(then_map.keys()):
        lines.append(f"then.{_toml_key(k)} = {_toml_val(then_map[k])}")
    return "\n".join(lines) + "\n"


def load_verified_countergreen_inputs(
    receipt_path: Path,
    record_path: Path | None = None,
    *,
    verify_time: str = "",
) -> tuple[dict[str, Any], str, dict[str, Any] | None, str]:
    rec_bytes = _read_confined_bytes(receipt_path)
    rec_digest = _sha256_bytes(rec_bytes)
    envelope = _parse_json_obj(rec_bytes)
    if not valid_envelope(envelope):
        raise ValueError("invalid evidence/1 envelope")
    prof_err = validate_profile(envelope)
    if prof_err not in ("", "non_positive_status"):
        raise ValueError(f"invalid countergreen.replay profile: {prof_err}")
    profile = envelope.get("profile")
    if profile not in ("countergreen.replay@1", "countergreen.replay@2"):
        raise ValueError("receipt profile must be countergreen.replay@1 or countergreen.replay@2")
    vt = normalize_clock(verify_time) if verify_time else datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    vu = normalize_clock(envelope.get("valid_until"))
    if vt >= vu:
        raise ValueError("predict.receipt_expired")
    native_by_role = {
        str(n.get("role")): str(n.get("digest"))
        for n in (envelope.get("native") or [])
        if isinstance(n, dict)
    }
    native_record: dict[str, Any] | None = None
    native_record_digest = ""
    if record_path is not None:
        nr_bytes = _read_confined_bytes(record_path)
        nr_dig = _sha256_bytes(nr_bytes)
        expected_role = "witness" if profile == "countergreen.replay@2" else "record"
        expected_dig = native_by_role.get(expected_role, "")
        if not expected_dig or nr_dig != expected_dig:
            raise ValueError("predict.native_digest_mismatch")
        native_record = _parse_json_obj(nr_bytes)
        native_record_digest = nr_dig
    return envelope, rec_digest, native_record, native_record_digest


def _choices_from_countergreen(
    envelope: dict[str, Any],
    native_record: dict[str, Any] | None,
) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any]]:
    subj = envelope.get("subject") or {}
    scope = subj.get("scope") or {}
    res = envelope.get("result") or {}
    sem = str(res.get("semantic_status") or "")
    when_map: dict[str, Any] = {
        "domain": str(scope.get("domain") or "unknown"),
        "subject": str(subj.get("id") or "unknown"),
    }
    if isinstance(native_record, dict) and isinstance(native_record.get("scenario"), dict):
        sc = native_record["scenario"]
        if isinstance(sc.get("when"), dict) and sc["when"]:
            when_map = dict(sc["when"])
        raw_opts = sc.get("outcomes") if isinstance(sc.get("outcomes"), list) else []
        if len(raw_opts) >= 2:
            choices = []
            for idx, opt in enumerate(raw_opts[:4]):
                if not isinstance(opt, dict):
                    continue
                oid = _slugify(str(opt.get("id") or f"outcome-{idx + 1}"))
                lbl = str(opt.get("label") or oid).strip()
                then_m = opt.get("then") if isinstance(opt.get("then"), dict) and opt["then"] else {"outcome": oid}
                choices.append({"id": oid, "label": lbl, "expected_then": then_m})
            if len(choices) >= 2:
                obs_id = str(sc.get("observed_head_outcome_id") or "")
                wit_id = str(sc.get("witness_expected_outcome_id") or "")
                contrast = {
                    "head_claim": str(sc.get("head_claim") or f"Observed on HEAD ({obs_id or choices[0]['id']})"),
                    "witness_observation": str(sc.get("witness_observation") or f"Witness contrast ({wit_id or choices[1]['id']})"),
                    "observed_choice_id": obs_id or choices[0]["id"],
                    "witness_choice_id": wit_id or choices[1]["id"],
                    "expected_source": str(sc.get("expected_source") or "external countergreen.replay@1 receipt"),
                }
                return when_map, choices, contrast

    prof_name = str(envelope.get("profile") or "countergreen.replay@1")
    pq = (native_record.get("oracle") or {}).get("policy_question") if isinstance(native_record, dict) and native_record.get("schema") == "countergreen.witness/2" else None
    opts = [o for o in (pq.get("options") or []) if isinstance(o, dict)] if isinstance(pq, dict) else []
    if len(opts) >= 2:
        choices = [{"id": _slugify(str(o.get("label") or f"option-{i + 1}")), "label": f"{o.get('label')} — {o.get('acceptance_criterion')}", "expected_then": {"policy_outcome": _slugify(str(o.get("label") or f"option-{i + 1}"))}} for i, o in enumerate(opts[:4])]
        return when_map, choices, {"head_claim": str(pq.get("question") or "Countergreen policy question (owner_decision: null)."), "witness_observation": "No automated winner; owner must settle or leave undetermined.", "observed_choice_id": "", "witness_choice_id": "", "expected_source": f"{prof_name} (unresolved_policy)"}

    if sem == "unresolved_policy":
        choices = [
            {"id": "policy-a", "label": "Option A — preserve strict boundary invariant", "expected_then": {"policy_outcome": "option_a"}},
            {"id": "policy-b", "label": "Option B — accept relaxed behavior on changed surface", "expected_then": {"policy_outcome": "option_b"}},
        ]
        contrast = {"head_claim": "Countergreen flagged an unresolved policy fork (owner_decision: null).", "witness_observation": "No automated winner; owner must settle Option A vs Option B or leave undetermined.", "observed_choice_id": "", "witness_choice_id": "", "expected_source": f"{prof_name} (unresolved_policy)"}
        return when_map, choices, contrast

    choices = [
        {"id": "behavior-expected", "label": "Enforce independent oracle expectation (reject mismatch)", "expected_then": {"verdict": "oracle_expected", "mismatch_rejected": True}},
        {"id": "behavior-head", "label": "Preserve current HEAD behavior (accept observed output)", "expected_then": {"verdict": "head_observed", "mismatch_rejected": False}},
    ]
    contrast = {"head_claim": f"HEAD suite passed without catching {sem}.", "witness_observation": f"Countergreen replay recorded {sem} ({res.get('replay_status')}) on {subj.get('id')}.", "observed_choice_id": "behavior-head", "witness_choice_id": "behavior-expected", "expected_source": f"{prof_name} ({sem})"}
    return when_map, choices, contrast


def build_predict_session(
    *,
    review_ref: str,
    target_items: list[dict[str, Any]],
    cards: list[dict[str, Any]] | None = None,
    receipt_path: Path | None = None,
    record_path: Path | None = None,
    verify_time: str = "",
) -> tuple[dict[str, Any], dict[str, Any]]:
    first_t = target_items[0] if target_items else {}
    t_path = str(first_t.get("path") or "")
    t_dr2b = str(first_t.get("behavior_digest") or first_t.get("digest") or "")
    t_dr2a = str(first_t.get("assurance_digest") or "")

    if receipt_path is not None:
        env, rec_dig, nat_rec, nat_dig = load_verified_countergreen_inputs(
            receipt_path, record_path, verify_time=verify_time,
        )
        subj = env.get("subject") or {}
        scope_d = subj.get("scope") or {}
        res = env.get("result") or {}
        comp = str(res.get("completion_state") or "")
        sem = str(res.get("semantic_status") or "")
        rstat = str(res.get("replay_status") or "")
        src_meta = {
            "kind": str(env.get("profile") or "countergreen.replay@1"),
            "issuer": str(env.get("issuer") or ""),
            "origins": list(env.get("origins") or []),
            "snapshot": str(subj.get("snapshot") or ""),
            "base": str(res.get("base") or ""),
            "receipt_digest": rec_dig,
            "native_record_digest": nat_dig,
            "limitations": list(env.get("limitations") or []),
        }
        scope_meta = {
            "subject_id": str(subj.get("id") or ""),
            "domain": str(scope_d.get("domain") or ""),
            "environment": str(scope_d.get("environment") or ""),
            "quantifier": str(scope_d.get("quantifier") or ""),
            "contract_file": t_path,
            "behavior_digest": t_dr2b,
            "assurance_digest": t_dr2a,
        }
        sid = _sha256_bytes(canonical_json({"review_ref": review_ref, "receipt": rec_dig, "record": nat_dig}).encode("utf-8"))
        if comp != "completed" or sem not in WITNESS_SEMANTICS:
            prompt = {
                "schema": PROMPT_SCHEMA,
                "session_id": sid,
                "mode": "no_witness",
                "review_ref": review_ref,
                "scope": scope_meta,
                "source": src_meta,
                "question": "No admissible witness is present in this receipt; inspect scope and limitations neutrally.",
                "when": {},
                "choices": [],
                "allow_undetermined": True,
                "allow_cancel": True,
                "reveal_locked": False,
            }
            reveal = {
                "schema": REVEAL_SCHEMA,
                "session_id": sid,
                "mode": "no_witness",
                "source_status": {
                    "completion_state": comp,
                    "replay_status": rstat,
                    "semantic_status": sem,
                    "owner_decision": None,
                },
                "contrast": {
                    "head_claim": "No witness contrast available.",
                    "witness_observation": f"Receipt status is completion_state={comp}, semantic_status={sem}.",
                    "observed_choice_id": "",
                    "witness_choice_id": "",
                    "expected_source": "countergreen.replay@1",
                },
                "provenance": src_meta,
            }
            return prompt, reveal

        when_map, choices, contrast = _choices_from_countergreen(env, nat_rec)
        q_text = (
            str((nat_rec or {}).get("scenario", {}).get("question") or "").strip()
            if isinstance(nat_rec, dict) else ""
        ) or f"Before seeing the witness or HEAD verdict for {scope_meta['subject_id']} ({scope_meta['domain']}), which observable outcome should hold?"
        prompt = {
            "schema": PROMPT_SCHEMA,
            "session_id": sid,
            "mode": "countergreen_receipt",
            "review_ref": review_ref,
            "scope": scope_meta,
            "source": src_meta,
            "question": q_text,
            "when": when_map,
            "choices": choices,
            "allow_undetermined": True,
            "allow_cancel": True,
            "reveal_locked": True,
        }
        reveal = {
            "schema": REVEAL_SCHEMA,
            "session_id": sid,
            "mode": "countergreen_receipt",
            "source_status": {
                "completion_state": comp,
                "replay_status": rstat,
                "semantic_status": sem,
                "owner_decision": None,
            },
            "contrast": contrast,
            "provenance": src_meta,
        }
        return prompt, reveal

    # Fallback: explicit owner question from reviewed contract cards (no fabricated witness!)
    q_cards = [c for c in (cards or []) if isinstance(c, dict) and c.get("options")]
    sid = _sha256_bytes(canonical_json({"review_ref": review_ref, "target": t_path, "n_cards": len(q_cards)}).encode("utf-8"))
    if q_cards:
        c0 = q_cards[0]
        choices = []
        for opt in (c0.get("options") or [])[:4]:
            if isinstance(opt, dict) and opt.get("id"):
                oid = _slugify(str(opt["id"]))
                choices.append({
                    "id": oid,
                    "label": f"{opt['id']} — {str(opt.get('does') or '').strip()}",
                    "expected_then": {"selected_option": str(opt["id"])},
                })
        if len(choices) >= 2:
            src_meta = {
                "kind": "owner_question",
                "contract_id": str(c0.get("contract_id") or ""),
                "card_id": str(c0.get("card_id") or ""),
                "source": str(c0.get("source") or t_path),
                "limitations": ["Owner question prompt without external execution witness."],
            }
            scope_meta = {
                "subject_id": f"{c0.get('contract_id', '')}#{c0.get('card_id', '')}",
                "contract_file": t_path,
                "behavior_digest": t_dr2b,
                "assurance_digest": t_dr2a,
            }
            prompt = {
                "schema": PROMPT_SCHEMA,
                "session_id": sid,
                "mode": "owner_question",
                "review_ref": review_ref,
                "scope": scope_meta,
                "source": src_meta,
                "question": str(c0.get("ask") or "Predict the expected behavior before seeing the current pick."),
                "when": {"decision_card": str(c0.get("card_id") or ""), "contract_id": str(c0.get("contract_id") or "")},
                "choices": choices,
                "allow_undetermined": True,
                "allow_cancel": True,
                "reveal_locked": True,
            }
            proposed = _slugify(str(c0.get("proposed_pick") or ""))
            reveal = {
                "schema": REVEAL_SCHEMA,
                "session_id": sid,
                "mode": "owner_question",
                "source_status": {
                    "completion_state": "owner_question",
                    "replay_status": "none",
                    "semantic_status": "owner_question",
                    "owner_decision": None,
                },
                "contrast": {
                    "head_claim": f"Current contract draft proposes pick '{c0.get('proposed_pick') or 'unset'}'.",
                    "witness_observation": "No external witness supplied; compare your prediction against the draft pick.",
                    "observed_choice_id": proposed,
                    "witness_choice_id": "",
                    "expected_source": src_meta["source"],
                },
                "provenance": src_meta,
            }
            return prompt, reveal

    # Neither receipt nor multi-option owner question -> clean no_witness
    scope_meta = {
        "subject_id": t_path or "review-target",
        "contract_file": t_path,
        "behavior_digest": t_dr2b,
        "assurance_digest": t_dr2a,
    }
    src_meta = {
        "kind": "none",
        "limitations": ["No Countergreen witness receipt or multi-option owner question configured."],
    }
    prompt = {
        "schema": PROMPT_SCHEMA,
        "session_id": sid,
        "mode": "no_witness",
        "review_ref": review_ref,
        "scope": scope_meta,
        "source": src_meta,
        "question": "No external witness or prediction fork is attached to this review.",
        "when": {},
        "choices": [],
        "allow_undetermined": True,
        "allow_cancel": True,
        "reveal_locked": False,
    }
    reveal = {
        "schema": REVEAL_SCHEMA,
        "session_id": sid,
        "mode": "no_witness",
        "source_status": {"completion_state": "none", "replay_status": "none", "semantic_status": "no_witness", "owner_decision": None},
        "contrast": {"head_claim": "", "witness_observation": "No witness attached.", "observed_choice_id": "", "witness_choice_id": "", "expected_source": "none"},
        "provenance": src_meta,
    }
    return prompt, reveal


def evaluate_draft_discrimination(
    draft: dict[str, Any],
    predicted_obs: dict[str, Any],
    contrasting_obs: dict[str, Any],
) -> dict[str, Any]:
    then_map = draft.get("then") if isinstance(draft.get("then"), dict) else {}
    if not then_map:
        return {"discriminates": False, "passes_predicted": False, "fails_contrasting": False, "predicted_failures": ["empty_then"], "contrasting_failures": []}

    def _check_obs(obs: dict[str, Any]) -> list[str]:
        fails: list[str] = []
        for pred_k in sorted(then_map.keys()):
            if pred_k not in obs:
                fails.append(f"{pred_k}:missing")
                continue
            want = then_map[pred_k]
            node = want if isinstance(want, dict) else {"eq": want}
            msg = eval_clause_03(node, obs[pred_k], pred_k, {}, {}, "", lambda _p: (False, None))
            if msg != "passed":
                fails.append(f"{pred_k}:{msg}")
        return fails

    pred_fails = _check_obs(predicted_obs)
    cont_fails = _check_obs(contrasting_obs)
    ok_pred = len(pred_fails) == 0
    ok_cont = len(cont_fails) > 0
    return {
        "discriminates": ok_pred and ok_cont,
        "passes_predicted": ok_pred,
        "fails_contrasting": ok_cont,
        "predicted_failures": pred_fails,
        "contrasting_failures": cont_fails,
    }


def answer_prediction(
    prompt: dict[str, Any],
    sealed_reveal: dict[str, Any],
    *,
    choice_id: str,
    note: str = "",
    now_utc: str = "",
) -> dict[str, Any]:
    if prompt.get("schema") != PROMPT_SCHEMA or sealed_reveal.get("schema") != REVEAL_SCHEMA:
        raise ValueError("invalid predict session schemas")
    if prompt.get("session_id") != sealed_reveal.get("session_id"):
        raise ValueError("predict session_id mismatch")
    cid = str(choice_id or "").strip()
    choices = {str(c["id"]): c for c in (prompt.get("choices") or []) if isinstance(c, dict) and c.get("id")}
    if cid not in choices and cid not in ("undetermined", "cancel"):
        raise ValueError(f"unknown prediction choice '{cid}'")
    rec_at = normalize_clock(now_utc) if now_utc else datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    mode = str(prompt.get("mode") or "no_witness")
    contrast = sealed_reveal.get("contrast") or {}
    obs_id = str(contrast.get("observed_choice_id") or "")

    if cid == "cancel":
        return {
            "session_id": prompt["session_id"],
            "question_preceded_reveal": True,
            "recorded_at": rec_at,
            "prediction": "cancel",
            "note": note.strip(),
            "alignment": "cancelled",
            "reveal": None,
            "draft": None,
        }
    if mode == "no_witness":
        return {
            "session_id": prompt["session_id"],
            "question_preceded_reveal": True,
            "recorded_at": rec_at,
            "prediction": cid,
            "note": note.strip(),
            "alignment": "no_witness",
            "reveal": sealed_reveal,
            "draft": None,
        }
    if cid == "undetermined":
        return {
            "session_id": prompt["session_id"],
            "question_preceded_reveal": True,
            "recorded_at": rec_at,
            "prediction": "undetermined",
            "note": note.strip(),
            "alignment": "undetermined",
            "reveal": sealed_reveal,
            "draft": None,
        }

    picked = choices[cid]
    alignment = "matched" if (obs_id and cid == obs_id) else ("diverged" if obs_id else "owner_settled")
    other_choices = [c for k, c in choices.items() if k != cid]
    scope = prompt.get("scope") or {}
    case_slug = _slugify(f"predict-{scope.get('subject_id') or 'case'}-{cid}")
    when_map = dict(prompt.get("when") or {"scenario": case_slug})
    then_map = dict(picked.get("expected_then") or {"outcome": cid})
    draft: dict[str, Any] = {
        "schema": DRAFT_SCHEMA,
        "session_id": prompt["session_id"],
        "recorded_at": rec_at,
        "review_ref": str(prompt.get("review_ref") or ""),
        "target_contract": str(scope.get("contract_file") or ""),
        "target_behavior_digest": str(scope.get("behavior_digest") or ""),
        "target_assurance_digest": str(scope.get("assurance_digest") or ""),
        "predicted_choice_id": cid,
        "alignment": alignment,
        "case_id": case_slug,
        "when": when_map,
        "then": then_map,
        "toml_snippet": render_case_toml(case_slug, when_map, then_map, writes=[]),
        "mutated_contracts": False,
        "emitted_events": False,
        "approval_writes": 0,
        "handoff": {
            "skill": "drift",
            "requires_separate_approval": True,
            "next_steps": [
                "Inspect the exported [cases.*] draft and merge into a draft contract via the drift skill",
                "drift fmt <contract> --sync-vocab",
                "drift check <contract> --json",
                "drift review <contract> --brief (separate owner consent required)",
            ],
        },
        "source": sealed_reveal.get("provenance") or {},
    }
    disc_res = None
    out_draft: dict[str, Any] | None = draft
    if other_choices:
        alt_then = dict(other_choices[0].get("expected_then") or {})
        disc_res = evaluate_draft_discrimination(draft, then_map, alt_then)
        draft["discrimination_check"] = disc_res
        if not disc_res.get("discriminates"):
            out_draft = None
    return {
        "session_id": prompt["session_id"],
        "question_preceded_reveal": True,
        "recorded_at": rec_at,
        "prediction": cid,
        "note": note.strip(),
        "alignment": alignment,
        "reveal": sealed_reveal,
        "discrimination_check": disc_res,
        "draft": out_draft,
    }


def write_draft_proposal(draft: dict[str, Any], out_dir: Path) -> tuple[Path, Path]:
    if draft.get("schema") != DRAFT_SCHEMA:
        raise ValueError("invalid drift.predict-draft/1 payload")
    resolved_dir = out_dir.resolve()
    parts = set(resolved_dir.parts)
    if ".drift" in parts or ".drift-work" in parts:
        raise ValueError("refusing to write predict draft inside .drift/ or .drift-work/")
    if out_dir.is_symlink():
        raise ValueError("refusing symlinked predict draft directory")
    out_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    slug = _slugify(str(draft.get("case_id") or "predict-case"))
    sid_short = str(draft.get("session_id") or "").split(":", 1)[-1][:12] or "draft"
    json_path = out_dir / f"{slug}-{sid_short}.predict-draft.json"
    toml_path = out_dir / f"{slug}-{sid_short}.case.toml.draft"
    for p, content in (
        (json_path, json.dumps(draft, indent=2, sort_keys=True) + "\n"),
        (toml_path, str(draft.get("toml_snippet") or "")),
    ):
        if p.is_symlink():
            raise ValueError(f"refusing symlinked draft target: {p}")
        fd = os.open(str(p), os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(content)
    return json_path, toml_path


def answer_deck_prediction(req_doc: dict[str, Any], sealed_reveal: dict[str, Any] | None, req_body: dict[str, Any]) -> tuple[dict[str, Any], bytes]:
    prompt = req_doc.get("predict_prompt")
    if not isinstance(prompt, dict) or not isinstance(sealed_reveal, dict):
        raise ValueError("no active predict prompt")
    res = answer_prediction(prompt, sealed_reveal, choice_id=str(req_body.get("choice_id") or ""), note=str(req_body.get("note") or ""))
    resp = json.dumps({
        "session_id": res["session_id"], "question_preceded_reveal": res["question_preceded_reveal"],
        "prediction": res["prediction"], "alignment": res["alignment"], "reveal": res["reveal"],
        "draft_available": res["draft"] is not None, "draft_toml": (res["draft"] or {}).get("toml_snippet", ""),
        "discrimination_check": res.get("discrimination_check"),
    }).encode("utf-8")
    return res, resp


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="drift_predict.py", description=__doc__.splitlines()[0])
    pe = parser.add_subparsers(dest="cmd", required=True).add_parser("evaluate-draft")
    for flag in ("--draft", "--predicted-obs", "--contrasting-obs"):
        pe.add_argument(flag, type=Path, required=True)
    pe.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        draft, pred_o, cont_o = (_parse_json_obj(_read_confined_bytes(p)) for p in (args.draft, args.predicted_obs, args.contrasting_obs))
    except (DuplicateKeyError, OSError, ValueError) as exc:
        print(f"drift_predict.py: {exc}", file=sys.stderr)
        return 2
    res = evaluate_draft_discrimination(draft, pred_o, cont_o)
    print(json.dumps(res, indent=2, sort_keys=True) if args.json else f"predict draft discrimination: {'ok' if res['discriminates'] else 'failed'}")
    return 0 if res["discriminates"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
