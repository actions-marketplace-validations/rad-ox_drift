#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Extended active evidence/1 profile validators (outside core TCB, 1:1 V parity)."""

from __future__ import annotations

import math
import re
from datetime import datetime

COUNTERGREEN_V2_PROFILE = "countergreen.replay@2"
COUNTERGREEN_V2_KEYS = (
    "base replay_status semantic_status head_result base_relation positive_control completion_state"
)
COUNTERGREEN_REPLAY_STATUSES = (
    "baseline_stable", "variant_survives", "candidate_passes", "candidate_assert_fails", "inconclusive",
)
COUNTERGREEN_SEMANTIC_STATUSES = (
    "gap_witness", "defect_witness", "behavioral_divergence", "unresolved_policy",
    "variant_already_caught", "candidate_non_discriminating", "invalid_oracle", "inconclusive",
)
COUNTERGREEN_HEAD_RESULTS = ("pass", "defect_observed", "inconclusive", "not_run")
COUNTERGREEN_BASE_RELATIONS = (
    "pass_on_base", "same_check_and_signature", "different_check_or_signature",
    "inventory_diverged", "symbol_absent_on_base", "base_runtime_error", "not_run",
)
COUNTERGREEN_POSITIVE_CONTROLS = ("passed", "failed", "not_provided")
COUNTERGREEN_COMPLETION_STATES = ("completed", "partial", "failed", "safely_aborted")
EFFECT_PROFILE = "drift.effect@1"
CONSERVATION_PROFILE = "drift.conservation@1"
RECOVERY_PROFILE = "drift.recovery@1"
EFFECT_KEYS = (
    "attempt_id authority_independent checked_at effect_commitment epoch observability_complete "
    "observed_at sink_accepted sink_at sink_id sink_sequence status target_snapshot test_id"
)
EFFECT_STATUSES = (
    "verified", "sink_denied", "duplicate_attempt", "out_of_order", "correlation_mismatch",
    "origin_not_independent", "observability_lost", "attempt_missing", "sink_missing",
    "signature_invalid",
)
CONSERVATION_KEYS = (
    "checked_at compensated_total consumed_total consumer_area counterparty_mismatch_count "
    "duplicate_count epoch exact_multiset infers_exactly_once infers_liveness infers_order "
    "missing_count namespace pact_id permitted_loss_total produced_total producer_area "
    "retries_deduplicated status target_snapshot unit unmatched_compensation_count"
)
CONSERVATION_STATUSES = (
    "balanced", "missing_item", "duplicate_item", "unmatched_compensation",
    "unit_mismatch", "epoch_mismatch", "counterparty_mismatch", "sketch_unverified",
)
RECOVERY_KEYS = (
    "acked_count backend_authorized backend_id checked_at domain_covered false_ack_count "
    "fault_model oracle_consistent oracle_independent persisted_acked_count recovery_completed "
    "sacrificial_fixture status target_snapshot unacked_dropped_count window_end window_start "
    "writes_attempted"
)
RECOVERY_FAULT_MODELS = ("power_loss", "process_crash", "disk_flush_reorder", "fs_torn_write")
RECOVERY_STATUSES = (
    "recovered", "false_ack", "recovery_interrupted", "uncovered_domain", "oracle_diverged",
    "oracle_not_independent", "backend_unauthorized", "non_sacrificial_target",
    "trace_missing", "oracle_missing", "signature_invalid",
)
BOUNDED_QUANTIFIERS = ("single", "tested_cases", "bounded")
RESERVED = ("claim.verdict@1", "evidence.change@1")
SHA = r"sha256:[0-9a-f]{64}"
GIT = r"git:(?:sha1:[0-9a-f]{40}|sha256:[0-9a-f]{64})"
UTC = r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z"


def _matches(pattern: str, value: object) -> bool:
    return isinstance(value, str) and re.fullmatch(pattern, value) is not None


def _nonempty(value: object) -> bool:
    return isinstance(value, str) and bool(value)


def _closed(value: object, required: str, optional=()) -> bool:
    keys = set(required.split())
    return isinstance(value, dict) and keys <= value.keys() <= keys.union(optional)


def _utc(value: object) -> str:
    if not _matches(UTC, value):
        raise ValueError("expected UTC YYYY-MM-DDThh:mm:ssZ")
    datetime.fromisoformat(value)
    return value


def _safe_int(val: object) -> int | None:
    if type(val) is int and -9007199254740991 <= val <= 9007199254740991:
        return val
    if type(val) is float and math.isfinite(val) and val.is_integer() and -9007199254740991 <= val <= 9007199254740991:
        return int(val)
    return None


def validate_extended_profile(receipt: dict) -> str:
    """Validate M7 extended profiles with exact 1:1 parity against evidence_v1_profiles_ext.v."""
    profile, result = receipt["profile"], receipt["result"]
    if profile == COUNTERGREEN_V2_PROFILE:
        execution = receipt["context"]["execution"]
        if not (
            _closed(result, COUNTERGREEN_V2_KEYS)
            and _matches(GIT, result["base"])
            and receipt["subject"]["snapshot"].startswith(result["base"].rsplit(":", 1)[0] + ":")
            and receipt["subject"]["scope"]["quantifier"] in BOUNDED_QUANTIFIERS
            and _matches(SHA, execution)
            and [item["role"] for item in receipt["native"]] == ["witness"]
            and all(item["media_type"] == "application/json" for item in receipt["native"])
            and result["replay_status"] in COUNTERGREEN_REPLAY_STATUSES
            and result["semantic_status"] in COUNTERGREEN_SEMANTIC_STATUSES
            and result["head_result"] in COUNTERGREEN_HEAD_RESULTS
            and result["base_relation"] in COUNTERGREEN_BASE_RELATIONS
            and result["positive_control"] in COUNTERGREEN_POSITIVE_CONTROLS
            and result["completion_state"] in COUNTERGREEN_COMPLETION_STATES
        ):
            return "schema_invalid"
        if not (
            result["completion_state"] == "completed"
            and result["replay_status"] == "candidate_assert_fails"
            and result["semantic_status"] in ("gap_witness", "defect_witness")
        ):
            return "non_positive_status"
        return ""
    if profile == EFFECT_PROFILE:
        execution = receipt["context"]["execution"]
        epoch = _safe_int(result.get("epoch"))
        sink_seq = _safe_int(result.get("sink_sequence"))
        try:
            ck_at = _utc(result.get("checked_at"))
            obs_at = _utc(result.get("observed_at"))
            sink_at = _utc(result.get("sink_at"))
        except ValueError:
            return "schema_invalid"
        if not (
            _closed(result, EFFECT_KEYS)
            and epoch is not None and sink_seq is not None
            and isinstance(result["authority_independent"], bool)
            and isinstance(result["observability_complete"], bool)
            and isinstance(result["sink_accepted"], bool)
            and receipt["subject"]["scope"]["quantifier"] in BOUNDED_QUANTIFIERS
            and _nonempty(result["attempt_id"]) and _nonempty(result["sink_id"])
            and _nonempty(result["test_id"])
            and _matches(f"(?:{GIT}|{SHA})", result["target_snapshot"])
            and _matches(SHA, result["effect_commitment"])
            and obs_at <= ck_at and sink_at <= ck_at
            and epoch >= 1 and sink_seq >= 1
            and (execution is None or _matches(SHA, execution))
            and [item["role"] for item in receipt["native"]] == ["attempt", "sink", "verdict"]
            and all(item["media_type"] == "application/json" for item in receipt["native"])
            and result["status"] in EFFECT_STATUSES
        ):
            return "schema_invalid"
        if not (
            execution is not None and result["status"] == "verified"
            and result["authority_independent"] is True
            and result["observability_complete"] is True
            and result["sink_accepted"] is True
            and obs_at <= sink_at
            and result["target_snapshot"] == receipt["subject"]["snapshot"]
            and len(receipt["origins"]) >= 2
        ):
            return "non_positive_status"
        return ""
    if profile == CONSERVATION_PROFILE:
        execution = receipt["context"]["execution"]
        iv = {k: _safe_int(result.get(k)) for k in (
            "epoch", "produced_total", "consumed_total", "compensated_total",
            "permitted_loss_total", "retries_deduplicated", "missing_count",
            "duplicate_count", "unmatched_compensation_count", "counterparty_mismatch_count",
        )}
        try:
            _utc(result.get("checked_at"))
        except ValueError:
            return "schema_invalid"
        if not (
            _closed(result, CONSERVATION_KEYS)
            and all(v is not None for v in iv.values())
            and isinstance(result["exact_multiset"], bool)
            and result["infers_order"] is False
            and result["infers_liveness"] is False
            and result["infers_exactly_once"] is False
            and receipt["subject"]["scope"]["quantifier"] in BOUNDED_QUANTIFIERS
            and all(_nonempty(result[k]) for k in ("pact_id", "namespace", "unit", "producer_area", "consumer_area"))
            and _matches(f"(?:{GIT}|{SHA})", result["target_snapshot"])
            and iv["epoch"] >= 1
            and all(iv[k] >= 0 for k in (
                "produced_total", "consumed_total", "compensated_total", "permitted_loss_total",
                "retries_deduplicated", "missing_count", "duplicate_count",
                "unmatched_compensation_count", "counterparty_mismatch_count",
            ))
            and (execution is None or _matches(SHA, execution))
            and [item["role"] for item in receipt["native"]] == ["left", "right", "verdict"]
            and all(item["media_type"] == "application/json" for item in receipt["native"])
            and result["status"] in CONSERVATION_STATUSES
        ):
            return "schema_invalid"
        if not (
            execution is not None and result["status"] == "balanced"
            and result["exact_multiset"] is True
            and iv["missing_count"] == 0 and iv["duplicate_count"] == 0
            and iv["unmatched_compensation_count"] == 0 and iv["counterparty_mismatch_count"] == 0
            and iv["produced_total"] == iv["consumed_total"] + iv["compensated_total"] + iv["permitted_loss_total"]
            and result["target_snapshot"] == receipt["subject"]["snapshot"]
            and len(receipt["origins"]) >= 2
        ):
            return "non_positive_status"
        return ""
    if profile == RECOVERY_PROFILE:
        execution = receipt["context"]["execution"]
        iv = {k: _safe_int(result.get(k)) for k in (
            "writes_attempted", "acked_count", "persisted_acked_count",
            "false_ack_count", "unacked_dropped_count",
        )}
        try:
            ck_at = _utc(result.get("checked_at"))
            w_st = _utc(result.get("window_start"))
            w_en = _utc(result.get("window_end"))
        except ValueError:
            return "schema_invalid"
        if not (
            _closed(result, RECOVERY_KEYS)
            and all(v is not None for v in iv.values())
            and all(isinstance(result[k], bool) for k in (
                "backend_authorized", "domain_covered", "oracle_consistent",
                "oracle_independent", "recovery_completed", "sacrificial_fixture",
            ))
            and receipt["subject"]["scope"]["quantifier"] in BOUNDED_QUANTIFIERS
            and _nonempty(result["backend_id"])
            and result["fault_model"] in RECOVERY_FAULT_MODELS
            and _matches(f"(?:{GIT}|{SHA})", result["target_snapshot"])
            and w_st <= w_en <= ck_at
            and all(v >= 0 for v in iv.values())
            and iv["acked_count"] <= iv["writes_attempted"]
            and iv["persisted_acked_count"] <= iv["acked_count"]
            and (execution is None or _matches(SHA, execution))
            and [item["role"] for item in receipt["native"]] == ["crash_trace", "oracle", "verdict"]
            and all(item["media_type"] == "application/json" for item in receipt["native"])
            and result["status"] in RECOVERY_STATUSES
        ):
            return "schema_invalid"
        if not (
            execution is not None and result["status"] == "recovered"
            and result["sacrificial_fixture"] is True
            and result["backend_authorized"] is True
            and result["domain_covered"] is True
            and result["recovery_completed"] is True
            and result["oracle_independent"] is True
            and result["oracle_consistent"] is True
            and iv["false_ack_count"] == 0
            and iv["persisted_acked_count"] == iv["acked_count"]
            and result["target_snapshot"] == receipt["subject"]["snapshot"]
            and len(receipt["origins"]) >= 2
        ):
            return "non_positive_status"
        return ""
    return "profile_reserved" if profile in RESERVED else "profile_unknown"
