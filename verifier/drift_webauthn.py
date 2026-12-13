#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Zero-dependency WebAuthn ES256 (NIST P-256) step-up approval verifier (D529)."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import secrets
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from drift_evidence import DuplicateKeyError, _unique_pairs, _utc as normalize_clock
from drift_verify_base import canonical_json

CHALLENGE_SCHEMA = "drift.webauthn-challenge/1"
RECEIPT_SCHEMA = "drift.webauthn-receipt/1"
CREDENTIALS_SCHEMA = "drift.webauthn-credentials/1"
MAX_BYTES = 1024 * 1024
SHA_RE = re.compile(r"^sha256:[0-9a-f]{64}\Z")
DR2B_RE = re.compile(r"^dr2b:sha256:[0-9a-f]{64}\Z")
DR2A_RE = re.compile(r"^dr2a:sha256:[0-9a-f]{64}\Z")
HEX64_RE = re.compile(r"^[0-9a-f]{64}\Z")
UP_FLAG = 0x01
UV_FLAG = 0x04

# FIPS 186-4 / SEC 2 NIST P-256 (secp256r1) curve constants
_P256_P = 0xFFFFFFFF00000001000000000000000000000000FFFFFFFFFFFFFFFFFFFFFFFF
_P256_A = _P256_P - 3
_P256_B = 0x5AC635D8AA3A93E7B3EBBD55769886BC651D06B0CC53B0F63BCE3C3E27D2604B
_P256_N = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551
_P256_GX = 0x6B17D1F2E12C4247F8BCE6E563A440F277037D812DEB33A0F4A13945D898C296
_P256_GY = 0x4FE342E2FE1A7F9B8EE7EB4A7C0F9E162BCE33576B315ECECBB6406837BF51F5


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(text: str) -> bytes:
    if not isinstance(text, str) or not text or not re.match(r"^[A-Za-z0-9_-]+\Z", text):
        raise ValueError("invalid base64url string")
    pad = "=" * ((4 - (len(text) % 4)) % 4)
    return base64.urlsafe_b64decode(text + pad)


def _sha256_prefixed(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def _parse_json_obj(raw: str) -> dict:
    def _bad(val: str):
        raise ValueError(f"invalid JSON constant {val}")

    doc = json.loads(raw, object_pairs_hook=_unique_pairs, parse_constant=_bad)
    if not isinstance(doc, dict):
        raise ValueError("JSON root must be an object")
    return doc


def _jdouble(pt: tuple[int, int, int] | None) -> tuple[int, int, int] | None:
    if pt is None:
        return None
    x1, y1, z1 = pt
    if y1 == 0 or z1 == 0:
        return None
    p = _P256_P
    s = (4 * x1 * y1 * y1) % p
    z2 = (z1 * z1) % p
    m = (3 * (x1 - z2) * (x1 + z2)) % p
    x3 = (m * m - 2 * s) % p
    y3 = (m * (s - x3) - 8 * pow(y1, 4, p)) % p
    z3 = (2 * y1 * z1) % p
    return (x3, y3, z3)


def _jadd(p1: tuple[int, int, int] | None, p2: tuple[int, int, int] | None) -> tuple[int, int, int] | None:
    if p1 is None:
        return p2
    if p2 is None:
        return p1
    p = _P256_P
    x1, y1, z1 = p1
    x2, y2, z2 = p2
    z1z1 = (z1 * z1) % p
    z2z2 = (z2 * z2) % p
    u1 = (x1 * z2z2) % p
    u2 = (x2 * z1z1) % p
    s1 = (y1 * z2 * z2z2) % p
    s2 = (y2 * z1 * z1z1) % p
    if u1 == u2:
        return _jdouble(p1) if s1 == s2 else None
    h = (u2 - u1) % p
    r = (s2 - s1) % p
    hh = (h * h) % p
    hhh = (h * hh) % p
    v = (u1 * hh) % p
    x3 = (r * r - hhh - 2 * v) % p
    y3 = (r * (v - x3) - s1 * hhh) % p
    z3 = (h * z1 * z2) % p
    return (x3, y3, z3)


def _jmul(k: int, affine: tuple[int, int]) -> tuple[int, int] | None:
    if k <= 0 or k >= _P256_N:
        return None
    acc: tuple[int, int, int] | None = None
    addend: tuple[int, int, int] | None = (affine[0], affine[1], 1)
    n = k
    while n:
        if n & 1:
            acc = _jadd(acc, addend)
        addend = _jdouble(addend)
        n >>= 1
    if acc is None or acc[2] == 0:
        return None
    p = _P256_P
    zi = pow(acc[2], -1, p)
    zi2 = (zi * zi) % p
    return ((acc[0] * zi2) % p, (acc[1] * zi2 * zi) % p)


def _on_p256(x: int, y: int) -> bool:
    p = _P256_P
    if not (0 <= x < p and 0 <= y < p):
        return False
    return (y * y - (x * x * x + _P256_A * x + _P256_B)) % p == 0


def parse_p256_public_key(spec: dict) -> tuple[int, int]:
    if not isinstance(spec, dict):
        raise ValueError("public key spec must be an object")
    if "sec1_hex" in spec:
        raw = bytes.fromhex(str(spec["sec1_hex"]))
        if len(raw) != 65 or raw[0] != 0x04:
            raise ValueError("sec1_hex must be 65-byte uncompressed P-256 point")
        x = int.from_bytes(raw[1:33], "big")
        y = int.from_bytes(raw[33:65], "big")
    elif spec.get("kty") == "EC" and spec.get("crv") == "P-256":
        xb = _b64url_decode(str(spec.get("x") or ""))
        yb = _b64url_decode(str(spec.get("y") or ""))
        if len(xb) != 32 or len(yb) != 32:
            raise ValueError("JWK P-256 coordinates must be 32 bytes each")
        x = int.from_bytes(xb, "big")
        y = int.from_bytes(yb, "big")
    else:
        raise ValueError("unsupported P-256 public key format")
    if not _on_p256(x, y):
        raise ValueError("public key point is not on NIST P-256")
    return (x, y)


def _parse_der_sig(sig: bytes) -> tuple[int, int]:
    if len(sig) < 8 or sig[0] != 0x30:
        raise ValueError("signature is not a DER SEQUENCE")
    seq_len = sig[1]
    pos = 2
    if seq_len & 0x80:
        nbytes = seq_len & 0x7F
        if nbytes == 0 or nbytes > 2 or pos + nbytes > len(sig):
            raise ValueError("invalid DER sequence length")
        if sig[pos] == 0x00:
            raise ValueError("non-minimal DER sequence length")
        seq_len = int.from_bytes(sig[pos:pos + nbytes], "big")
        if seq_len < 128:
            raise ValueError("non-canonical DER long-form sequence length")
        pos += nbytes
    if pos + seq_len != len(sig):
        raise ValueError("trailing bytes in DER signature")
    vals: list[int] = []
    for _ in range(2):
        if pos + 2 > len(sig) or sig[pos] != 0x02:
            raise ValueError("expected DER INTEGER")
        ilen = sig[pos + 1]
        pos += 2
        if ilen == 0 or pos + ilen > len(sig):
            raise ValueError("invalid DER integer length")
        raw_i = sig[pos:pos + ilen]
        pos += ilen
        if (raw_i[0] & 0x80) != 0:
            raise ValueError("negative DER integer")
        if ilen > 1 and raw_i[0] == 0x00 and (raw_i[1] & 0x80) == 0:
            raise ValueError("non-minimal DER integer padding")
        vals.append(int.from_bytes(raw_i, "big"))
    if pos != len(sig):
        raise ValueError("unexpected trailing DER data")
    r, s = vals
    if not (1 <= r < _P256_N and 1 <= s < _P256_N):
        raise ValueError("ECDSA (r, s) out of P-256 range")
    return r, s


def verify_es256(pub_xy: tuple[int, int], message: bytes, der_sig: bytes) -> bool:
    try:
        r, s = _parse_der_sig(der_sig)
    except ValueError:
        return False
    if not _on_p256(pub_xy[0], pub_xy[1]):
        return False
    z = int.from_bytes(hashlib.sha256(message).digest(), "big")
    w = pow(s, -1, _P256_N)
    u1 = (z * w) % _P256_N
    u2 = (r * w) % _P256_N
    p1 = _jmul(u1, (_P256_GX, _P256_GY))
    p2 = _jmul(u2, pub_xy)
    if p1 is None and p2 is None:
        return False
    res_j = _jadd(
        (p1[0], p1[1], 1) if p1 is not None else None,
        (p2[0], p2[1], 1) if p2 is not None else None,
    )
    if res_j is None or res_j[2] == 0:
        return False
    zi = pow(res_j[2], -1, _P256_P)
    x_coord = (res_j[0] * ((zi * zi) % _P256_P)) % _P256_P
    return (x_coord % _P256_N) == r


def parse_auth_data(raw: bytes) -> tuple[bytes, int, int]:
    if len(raw) < 37:
        raise ValueError("authenticatorData shorter than 37 bytes")
    return raw[:32], raw[32], int.from_bytes(raw[33:37], "big")


def canonical_targets(targets: list[dict]) -> list[dict]:
    out = []
    for item in targets:
        if not isinstance(item, dict):
            raise ValueError("target item must be an object")
        path = str(item.get("path") or "").strip()
        b_dig = str(item.get("behavior_digest") or item.get("digest") or "").strip()
        a_dig = str(item.get("assurance_digest") or "").strip()
        if not path or not DR2B_RE.match(b_dig) or not DR2A_RE.match(a_dig):
            raise ValueError("target requires path, dr2b:sha256, and dr2a:sha256 digests")
        out.append({"assurance_digest": a_dig, "behavior_digest": b_dig, "path": path})
    out.sort(key=lambda t: t["path"])
    return out


def decisions_shown_digest(cards: list[dict], selections: list[dict] | None = None, config_approval: dict | None = None) -> str:
    body = {
        "cards": sorted(
            [
                {
                    "ask": str(c.get("ask") or ""),
                    "card_id": str(c.get("card_id") or ""),
                    "contract_id": str(c.get("contract_id") or ""),
                    "proposed_pick": str(c.get("proposed_pick") or ""),
                }
                for c in (cards or [])
                if isinstance(c, dict)
            ],
            key=lambda x: (x["contract_id"], x["card_id"]),
        ),
        "selections": sorted(
            [
                {
                    "answer": str(s.get("answer") or ""),
                    "card_id": str(s.get("card_id") or ""),
                    "contract_id": str(s.get("contract_id") or ""),
                    "selected_pick": str(s.get("selected_pick") or ""),
                }
                for s in (selections or [])
                if isinstance(s, dict)
            ],
            key=lambda x: (x["contract_id"], x["card_id"]),
        ),
    }
    if config_approval:
        body["config_approval"] = config_approval
    return _sha256_prefixed(canonical_json(body).encode("utf-8"))


def make_challenge_payload(
    *,
    rp_id: str,
    origin: str,
    request_id: str,
    review_ref: str,
    packet_ref: str,
    targets: list[dict],
    confirmed_groups: list[str],
    decisions_digest: str,
    owner: str,
    ttl_s: int = 120,
    now_utc: str = "",
    nonce: str = "",
) -> dict:
    if not rp_id or not origin or not request_id or not owner:
        raise ValueError("rp_id, origin, request_id, and owner are required")
    if not SHA_RE.match(review_ref):
        raise ValueError("review_ref must be sha256:<64hex>")
    if packet_ref and not SHA_RE.match(packet_ref):
        raise ValueError("packet_ref must be empty or sha256:<64hex>")
    if not SHA_RE.match(decisions_digest):
        raise ValueError("decisions_shown_digest must be sha256:<64hex>")
    if type(ttl_s) is not int or not (1 <= ttl_s <= 900):
        raise ValueError("ttl_s must be an integer in 1..900")
    use_nonce = nonce or secrets.token_hex(32)
    if not HEX64_RE.match(use_nonce):
        raise ValueError("nonce must be 64 lowercase hex digits")
    base_dt = (
        datetime.strptime(normalize_clock(now_utc), "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        if now_utc
        else datetime.now(timezone.utc).replace(microsecond=0)
    )
    exp_s = (base_dt + timedelta(seconds=ttl_s)).strftime("%Y-%m-%dT%H:%M:%SZ")
    return {
        "schema": CHALLENGE_SCHEMA,
        "nonce": use_nonce,
        "expires_at": exp_s,
        "rp_id": rp_id,
        "origin": origin,
        "request_id": request_id,
        "review_ref": review_ref,
        "packet_ref": packet_ref,
        "confirmed_groups": sorted(set(str(g) for g in confirmed_groups if str(g))),
        "targets": canonical_targets(targets),
        "decisions_shown_digest": decisions_digest,
        "owner": owner,
    }


def challenge_bytes(challenge_payload: dict) -> bytes:
    msg = CHALLENGE_SCHEMA.encode("utf-8") + b"\x00" + canonical_json(challenge_payload).encode("utf-8")
    return hashlib.sha256(msg).digest()


def challenge_b64url(challenge_payload: dict) -> str:
    return _b64url_encode(challenge_bytes(challenge_payload))


def _load_nonce_ledger(path: Path) -> tuple[set[str], dict[str, int]]:
    nonces: set[str] = set()
    counts: dict[str, int] = {}
    if not path.exists():
        return nonces, counts
    if path.is_symlink() or not path.is_file():
        raise ValueError("nonce ledger must be a regular file")
    for line in path.read_text("utf-8").splitlines():
        if not line.strip():
            continue
        row = _parse_json_obj(line)
        n = str(row.get("nonce") or "")
        if n:
            nonces.add(n)
        cid = str(row.get("credential_id") or "")
        sc = row.get("sign_count")
        if cid and type(sc) is int and sc >= counts.get(cid, 0):
            counts[cid] = sc
    return nonces, counts


def _append_nonce_ledger(path: Path, nonce: str, cred_id: str, sign_count: int, review_ref: str, recorded_at: str) -> None:
    if path.is_symlink():
        raise ValueError("refusing symlinked nonce ledger")
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    row = canonical_json({
        "credential_id": cred_id,
        "nonce": nonce,
        "recorded_at": recorded_at,
        "review_ref": review_ref,
        "sign_count": sign_count,
    })
    fd = os.open(str(path), os.O_CREAT | os.O_APPEND | os.O_WRONLY, 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as fh:
        fh.write(row + "\n")


def _lookup_credential(creds_doc: dict, owner: str, cred_id: str) -> dict | None:
    if creds_doc.get("schema") != CREDENTIALS_SCHEMA or not isinstance(creds_doc.get("credentials"), list):
        return None
    for entry in creds_doc["credentials"]:
        if (
            isinstance(entry, dict)
            and str(entry.get("owner") or "") == owner
            and str(entry.get("credential_id") or "") == cred_id
            and entry.get("alg", -7) == -7
        ):
            return entry
    return None


def _origin_matches_rp_id(origin: str, rp_id: str) -> bool:
    if not isinstance(origin, str) or not isinstance(rp_id, str) or not origin or not rp_id:
        return False
    m_http = re.match(r"^http://(127\.0\.0\.1|localhost)(?::([1-9][0-9]{0,4}))?\Z", origin)
    if m_http:
        host, port_s = m_http.group(1), m_http.group(2)
        return host == rp_id and (port_s is None or int(port_s) <= 65535)
    m_https = re.match(r"^https://([A-Za-z0-9.-]+)(?::([1-9][0-9]{0,4}))?\Z", origin)
    if not m_https:
        return False
    host, port_s = m_https.group(1).lower(), m_https.group(2)
    rp_l = rp_id.lower()
    if port_s is not None and int(port_s) > 65535:
        return False
    return host == rp_l or host.endswith("." + rp_l)


def verify_stepup_assertion(
    *,
    challenge_payload: dict,
    assertion: dict,
    credentials_doc: dict,
    verify_time: str = "",
    nonce_ledger: Path | None = None,
    expected_request_id: str = "",
    expected_review_ref: str = "",
    expected_packet_ref: str = "",
    expected_targets: list[dict] | None = None,
    expected_groups: list[str] | None = None,
    expected_decisions_digest: str = "",
    expected_owner: str = "",
    expected_rp_id: str = "",
    expected_origin: str = "",
    record_consumption: bool = True,
) -> tuple[bool, str, dict | None]:
    if not isinstance(challenge_payload, dict) or challenge_payload.get("schema") != CHALLENGE_SCHEMA:
        return False, "webauthn.challenge_invalid", None
    if not isinstance(assertion, dict):
        return False, "webauthn.assertion_invalid", None
    try:
        expires_at = normalize_clock(challenge_payload.get("expires_at"))
        now_s = normalize_clock(verify_time) if verify_time else datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        norm_targets = canonical_targets(challenge_payload.get("targets") or [])
    except (TypeError, ValueError):
        return False, "webauthn.challenge_invalid", None
    nonce = str(challenge_payload.get("nonce") or "")
    rp_id = str(challenge_payload.get("rp_id") or "")
    origin = str(challenge_payload.get("origin") or "")
    request_id = str(challenge_payload.get("request_id") or "")
    review_ref = str(challenge_payload.get("review_ref") or "")
    packet_ref = str(challenge_payload.get("packet_ref") or "")
    owner = str(challenge_payload.get("owner") or "")
    dec_dig = str(challenge_payload.get("decisions_shown_digest") or "")
    groups = sorted(set(str(g) for g in (challenge_payload.get("confirmed_groups") or []) if str(g)))
    if not (HEX64_RE.match(nonce) and rp_id and origin and request_id and SHA_RE.match(review_ref) and SHA_RE.match(dec_dig) and owner and norm_targets):
        return False, "webauthn.challenge_invalid", None
    if expected_request_id and request_id != expected_request_id:
        return False, "webauthn.binding_mismatch", None
    if expected_review_ref and review_ref != expected_review_ref:
        return False, "webauthn.binding_mismatch", None
    if expected_packet_ref and packet_ref != expected_packet_ref:
        return False, "webauthn.binding_mismatch", None
    if expected_targets is not None and norm_targets != canonical_targets(expected_targets):
        return False, "webauthn.binding_mismatch", None
    if expected_groups is not None and groups != sorted(set(str(g) for g in expected_groups if str(g))):
        return False, "webauthn.binding_mismatch", None
    if expected_decisions_digest and dec_dig != expected_decisions_digest:
        return False, "webauthn.binding_mismatch", None
    if expected_owner and owner != expected_owner:
        return False, "webauthn.binding_mismatch", None
    if expected_rp_id and rp_id != expected_rp_id:
        return False, "webauthn.rp_id_mismatch", None
    if not _origin_matches_rp_id(origin, rp_id):
        return False, "webauthn.origin_mismatch", None
    if expected_origin and origin != expected_origin:
        return False, "webauthn.origin_mismatch", None
    if now_s >= expires_at:
        return False, "webauthn.challenge_expired", None

    cred_id = str(assertion.get("credential_id") or "")
    cred = _lookup_credential(credentials_doc, owner, cred_id)
    if cred is None:
        return False, "webauthn.credential_unauthorized", None
    try:
        pub_xy = parse_p256_public_key(cred.get("public_key") or {})
        cd_raw = _b64url_decode(str(assertion.get("client_data_json") or ""))
        ad_raw = _b64url_decode(str(assertion.get("authenticator_data") or ""))
        sig_raw = _b64url_decode(str(assertion.get("signature") or ""))
        client_data = _parse_json_obj(cd_raw.decode("utf-8"))
        rp_hash, flags, sign_count = parse_auth_data(ad_raw)
    except (DuplicateKeyError, UnicodeDecodeError, ValueError):
        return False, "webauthn.assertion_invalid", None

    if client_data.get("type") != "webauthn.get":
        return False, "webauthn.client_data_invalid", None
    if client_data.get("crossOrigin") is True:
        return False, "webauthn.cross_origin_forbidden", None
    if client_data.get("origin") != origin:
        return False, "webauthn.origin_mismatch", None
    want_chg = challenge_b64url(challenge_payload)
    if client_data.get("challenge") != want_chg:
        return False, "webauthn.challenge_mismatch", None
    if rp_hash != hashlib.sha256(rp_id.encode("utf-8")).digest():
        return False, "webauthn.rp_id_mismatch", None
    if (flags & UP_FLAG) == 0 or (flags & UV_FLAG) == 0:
        return False, "webauthn.user_verification_required", None

    seen_nonces: set[str] = set()
    prev_counts: dict[str, int] = {}
    if nonce_ledger is not None:
        try:
            seen_nonces, prev_counts = _load_nonce_ledger(nonce_ledger)
        except (DuplicateKeyError, OSError, ValueError):
            return False, "webauthn.ledger_invalid", None
        if nonce in seen_nonces:
            return False, "webauthn.nonce_replayed", None
    prev_sc = prev_counts.get(cred_id, int(cred.get("initial_sign_count") or 0))
    if (prev_sc > 0 or sign_count > 0) and sign_count <= prev_sc:
        return False, "webauthn.sign_count_rollback", None

    signed_payload = ad_raw + hashlib.sha256(cd_raw).digest()
    if not verify_es256(pub_xy, signed_payload, sig_raw):
        return False, "webauthn.signature_invalid", None

    if nonce_ledger is not None and record_consumption:
        _append_nonce_ledger(nonce_ledger, nonce, cred_id, sign_count, review_ref, now_s)

    # Detached assurance evidence: binds review_ref + dr2b + dr2a without mutating dr2b/dr2a.
    receipt = {
        "schema": RECEIPT_SCHEMA,
        "verified_at": now_s,
        "owner": owner,
        "credential_id": cred_id,
        "alg": "ES256",
        "rp_id": rp_id,
        "origin": origin,
        "up": True,
        "uv": True,
        "sign_count": sign_count,
        "challenge_digest": _sha256_prefixed(challenge_bytes(challenge_payload)),
        "challenge": challenge_payload,
        "assertion": {
            "authenticator_data": str(assertion["authenticator_data"]),
            "client_data_json": str(assertion["client_data_json"]),
            "signature": str(assertion["signature"]),
        },
    }
    return True, "", receipt


def issue_deck_passkey_challenge(req_doc: dict, req_body: dict, port: int) -> tuple[dict, bytes]:
    pk = req_doc.get("passkey") or {}
    if not pk.get("enabled"):
        raise ValueError("passkey step-up disabled")
    owner_s = str(req_body.get("owner") or req_doc.get("owner") or "").strip()
    groups = [str(g) for g in (req_body.get("confirmed_groups") or []) if str(g)]
    dec_dig = decisions_shown_digest(req_doc.get("cards") or [], req_body.get("selections") or [], req_doc.get("config_approval"))
    chg = make_challenge_payload(
        rp_id=str(pk.get("rp_id") or "127.0.0.1"),
        origin=f"http://127.0.0.1:{port}",
        request_id=str(req_doc.get("request_id") or ""),
        review_ref=str(req_doc.get("review_ref") or ""),
        packet_ref=str(req_doc.get("packet_ref") or ""),
        targets=req_doc.get("target_items") or [],
        confirmed_groups=groups,
        decisions_digest=dec_dig,
        owner=owner_s,
        ttl_s=int(pk.get("ttl_s") or 120),
    )
    resp = json.dumps({
        "challenge_b64url": challenge_b64url(chg),
        "rp_id": chg["rp_id"],
        "nonce": chg["nonce"],
        "expires_at": chg["expires_at"],
        "allow_credentials": pk.get("allow_credentials") or [],
    }).encode("utf-8")
    return chg, resp


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="drift_webauthn.py", description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    pv = sub.add_parser("verify", help="Verify a detached WebAuthn step-up approval receipt or assertion.")
    pv.add_argument("--receipt", type=Path, default=None, help="Detached drift.webauthn-receipt/1 JSON file")
    pv.add_argument("--challenge", type=Path, default=None)
    pv.add_argument("--assertion", type=Path, default=None)
    pv.add_argument("--credentials", type=Path, required=True)
    pv.add_argument("--nonce-ledger", type=Path, default=None)
    pv.add_argument("--verify-time", default="")
    pv.add_argument("--expect-request-id", default="")
    pv.add_argument("--expect-review", default="")
    pv.add_argument("--expect-owner", default="")
    pv.add_argument("--expect-origin", default="")
    pv.add_argument("--expect-rp-id", default="")
    pv.add_argument("--no-record", action="store_true")
    pv.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    try:
        creds = _parse_json_obj(args.credentials.read_text("utf-8"))
        if args.receipt is not None:
            rec = _parse_json_obj(args.receipt.read_text("utf-8"))
            if rec.get("schema") != RECEIPT_SCHEMA:
                raise ValueError("unexpected receipt schema")
            chg = rec["challenge"]
            ass = {**rec["assertion"], "credential_id": rec["credential_id"]}
        elif args.challenge is not None and args.assertion is not None:
            chg = _parse_json_obj(args.challenge.read_text("utf-8"))
            ass = _parse_json_obj(args.assertion.read_text("utf-8"))
        else:
            raise ValueError("pass --receipt OR both --challenge and --assertion")
    except (DuplicateKeyError, KeyError, OSError, ValueError) as exc:
        print(f"drift_webauthn.py: {exc}", file=sys.stderr)
        return 2
    ok, reason, out_rec = verify_stepup_assertion(
        challenge_payload=chg,
        assertion=ass,
        credentials_doc=creds,
        verify_time=args.verify_time,
        nonce_ledger=args.nonce_ledger,
        expected_request_id=args.expect_request_id,
        expected_review_ref=args.expect_review,
        expected_owner=args.expect_owner,
        expected_origin=args.expect_origin,
        expected_rp_id=args.expect_rp_id,
        record_consumption=not args.no_record,
    )
    if args.json:
        print(json.dumps({"ok": ok, "reason": reason, "receipt": out_rec}, indent=2, sort_keys=True))
    else:
        print(f"webauthn step-up: {'ok' if ok else reason}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
