#!/usr/bin/env python
"""Independent verifier for szl.quartet.receipt.v1.

INDEPENDENCE CONTRACT (enforced by test_quartet_verifier.py):
  - This tool MUST NOT import quartet_receipts. It re-implements the normative
    canonical serialization and every check from the schema and runbooks.
  - It reads only public artifacts: the receipt JSON, the key registry JSON,
    and its own pinned copy of the schema (verifier/receipt-v1.schema.json,
    byte-identical to schemas/receipt-v1.json; a hash mismatch is a hard failure
    until reviewed).
  - Missing data is a named HOLD/INVALID reason, never best-effort.

Usage:
  python verifier/verify.py RECEIPT.json REGISTRY.json [--at-time 2026-12-22T00:00:00Z]
Emits a machine-readable verdict JSON and exits 0 only when the verdict is VALID.
"""
import argparse
import base64
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
SCHEMA_PATH = os.path.join(HERE, "receipt-v1.schema.json")
CANONICAL_SCHEMA_PATH = os.path.join(os.path.dirname(HERE), "schemas", "receipt-v1.json")

SCHEMA_ID = "szl.quartet.receipt.v1"
HEX64 = re.compile(r"^[0-9a-f]{64}$")
UUID4 = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")
B64URL = re.compile(r"^[A-Za-z0-9_-]{86}$")

# --- normative canonicalization, re-implemented independently ---
def canonical_bytes(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("utf-8")


def signed_message(receipt):
    sig = receipt.get("signature")
    if not isinstance(sig, dict) or "algorithm" not in sig or "key_id" not in sig:
        raise ValueError("signature block missing algorithm/key_id")
    payload = dict(receipt)
    payload["signature"] = {k: v for k, v in sig.items() if k != "value"}
    return SCHEMA_ID.encode("ascii") + b"\x00" + canonical_bytes(payload)


def _dt_ok(s):
    if not isinstance(s, str) or not s.endswith("Z"):
        return False
    try:
        datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ")
        return True
    except ValueError:
        return False


def check_schema_pinned():
    reasons = []
    if not os.path.exists(SCHEMA_PATH):
        return ["VERIFIER_SCHEMA_COPY_MISSING"]
    a = open(SCHEMA_PATH, "rb").read()
    if os.path.exists(CANONICAL_SCHEMA_PATH):
        b = open(CANONICAL_SCHEMA_PATH, "rb").read()
        if hashlib.sha256(a).hexdigest() != hashlib.sha256(b).hexdigest():
            reasons.append("SCHEMA_COPY_DRIFT")
    else:
        reasons.append("CANONICAL_SCHEMA_ABSENT_OFFLINE_OK")
    return reasons


def check_well_formed(r):
    reasons = []
    required = ["schema", "receipt_id", "trace_id", "parent_trace_id", "actor", "delegation",
                "authorization", "source", "inputs", "environment", "stages", "metrics",
                "parity", "signature", "disclosure", "status"]
    for k in required:
        if k not in r:
            reasons.append("MISSING_FIELD:" + k)
    if reasons:
        return reasons
    if r["schema"] != SCHEMA_ID:
        reasons.append("BAD_SCHEMA_ID")
    for k in ("receipt_id", "trace_id"):
        if not UUID4.match(r[k] or ""):
            reasons.append("BAD_UUID:" + k)
    pt = r["parent_trace_id"]
    if pt is not None and not UUID4.match(pt):
        reasons.append("BAD_UUID:parent_trace_id")
    act = r["actor"]
    if act.get("kind") not in ("human", "agent", "service") or not act.get("id") or not act.get("version"):
        reasons.append("BAD_ACTOR")
    d = r["delegation"]
    if not (d.get("granted_by") and d.get("scope")):
        reasons.append("BAD_DELEGATION")
    if not (_dt_ok(d.get("issued_at")) and _dt_ok(d.get("expires_at"))):
        reasons.append("BAD_DELEGATION_TIME_FORMAT")
    elif d["expires_at"] <= d["issued_at"]:
        reasons.append("DELEGATION_EXPIRES_BEFORE_ISSUED")
    a = r["authorization"]
    if a.get("decision") not in ("ALLOW", "DENY") or not a.get("reason"):
        reasons.append("BAD_AUTHORIZATION")
    if not HEX64.match(a.get("policy_sha256") or ""):
        reasons.append("BAD_POLICY_SHA256")
    s = r["source"]
    if not re.match(r"^szl-holdings/[a-z0-9-]+$", s.get("repo") or ""):
        reasons.append("BAD_SOURCE_REPO")
    if not re.match(r"^[0-9a-f]{40}$", s.get("commit") or ""):
        reasons.append("BAD_SOURCE_COMMIT")
    if not isinstance(s.get("dirty"), bool):
        reasons.append("BAD_SOURCE_DIRTY")
    for i, inp in enumerate(r["inputs"]):
        if not inp.get("uri") or not HEX64.match(inp.get("sha256") or ""):
            reasons.append("BAD_INPUT:%d" % i)
        if not isinstance(inp.get("bytes"), int) or inp["bytes"] < 0:
            reasons.append("BAD_INPUT_BYTES:%d" % i)
        if not inp.get("license"):
            reasons.append("INPUT_LICENSE_ABSENT:%d" % i)
    for st in r["stages"]:
        if st.get("status") not in ("PASS", "HOLD", "FAIL", "NOT_RUN"):
            reasons.append("BAD_STAGE_STATUS:" + str(st.get("name")))
        o = st.get("output_sha256")
        if o is not None and not HEX64.match(o):
            reasons.append("BAD_STAGE_OUTPUT:" + str(st.get("name")))
    if r["parity"].get("semantic") not in ("PASS", "FAIL", "UNKNOWN"):
        reasons.append("BAD_PARITY")
    sig = r["signature"]
    if sig.get("algorithm") != "Ed25519":
        reasons.append("BAD_SIGNATURE_ALGORITHM")
    if not HEX64.match(sig.get("key_id") or "") and not re.match(r"^[0-9a-f]{16,64}$", sig.get("key_id") or ""):
        reasons.append("BAD_KEY_ID")
    if not B64URL.match(sig.get("value") or ""):
        reasons.append("BAD_SIGNATURE_VALUE")
    if r["status"] not in ("PASS", "HOLD", "FAIL", "NOT_READY"):
        reasons.append("BAD_STATUS")
    return reasons


def check_semantics(r):
    reasons = []
    if r.get("source", {}).get("dirty") is True:
        reasons.append("SOURCE_DIRTY")
    for i, inp in enumerate(r.get("inputs", [])):
        if inp.get("license") == "UNKNOWN":
            reasons.append("INPUT_LICENSE_UNKNOWN:%d" % i)
    for st in r.get("stages", []):
        if st.get("status") == "NOT_RUN" and st.get("output_sha256") is not None:
            reasons.append("NOT_RUN_WITH_OUTPUT:" + str(st.get("name")))
    stage_starts = [st.get("started_at") for st in r.get("stages", [])
                    if isinstance(st.get("started_at"), str)]
    issued = r.get("delegation", {}).get("issued_at")
    if stage_starts and isinstance(issued, str) and min(stage_starts) < issued:
        reasons.append("DELEGATION_NOT_YET_VALID_AT_EXECUTION")
    stage_ends = [st.get("ended_at") for st in r.get("stages", [])
                  if isinstance(st.get("ended_at"), str)]
    if stage_ends and isinstance(r.get("delegation", {}).get("expires_at"), str):
        if max(stage_ends) > r["delegation"]["expires_at"]:
            reasons.append("DELEGATION_EXPIRED_AT_EXECUTION")

    for k, v in r.get("metrics", {}).items():
        if isinstance(v, float) and (v != v or v in (float("inf"), float("-inf"))):
            reasons.append("NONFINITE_METRIC:" + k)
    return reasons


def check_signature(r, registry, at_time):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    reasons = []
    sig = r["signature"]
    entry = None
    for k in registry.get("keys", []):
        if k.get("key_id") == sig.get("key_id"):
            entry = k
            break
    if entry is None:
        return ["KEY_NOT_IN_REGISTRY"]
    if entry.get("revoked"):
        reasons.append("KEY_REVOKED")
    if at_time is not None:
        if at_time < entry.get("valid_from", ""):
            reasons.append("KEY_NOT_YET_VALID")
        if at_time > entry.get("valid_to", "9999"):
            reasons.append("KEY_EXPIRED")
    pub = serialization.load_pem_public_key(base64.b64decode(entry["public_key_pem_b64"]))
    if not isinstance(pub, Ed25519PublicKey):
        return reasons + ["KEY_NOT_ED25519"]
    der = pub.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    if hashlib.sha256(der).hexdigest() != sig.get("key_id"):
        reasons.append("KEY_ID_MISMATCH")
    try:
        raw = base64.urlsafe_b64decode(sig["value"] + "=" * (-len(sig["value"]) % 4))
        pub.verify(raw, signed_message(r))
    except Exception:
        reasons.append("SIGNATURE_INVALID")
    return reasons


def check_status_honesty(r):
    """The declared status must match the evidence. UNKNOWN never becomes PASS."""
    reasons = []
    if r["status"] == "PASS":
        if r["authorization"].get("decision") != "ALLOW":
            reasons.append("PASS_WITHOUT_ALLOW")
        if r["source"].get("dirty") is True:
            reasons.append("PASS_WITH_DIRTY_SOURCE")
        stages = r.get("stages")
        if not isinstance(stages, list) or not stages:
            reasons.append("PASS_WITHOUT_STAGE_EVIDENCE")
        else:
            names = set()
            for st in stages:
                if not isinstance(st, dict):
                    reasons.append("PASS_WITH_MALFORMED_STAGE")
                    continue
                name = st.get("name")
                if not isinstance(name, str) or not name or name in names:
                    reasons.append("PASS_WITH_INVALID_OR_DUPLICATE_STAGE_NAME")
                else:
                    names.add(name)
                if st.get("status") != "PASS":
                    reasons.append("PASS_WITH_NONPASS_STAGE:" + str(name))
                    continue
                digest = st.get("output_sha256")
                if not isinstance(digest, str) or not HEX64.fullmatch(digest):
                    reasons.append("PASS_STAGE_WITHOUT_OUTPUT_HASH:" + str(name))
                start, end = st.get("started_at"), st.get("ended_at")
                if not (_dt_ok(start) and _dt_ok(end)):
                    reasons.append("PASS_STAGE_TIME_INVALID:" + str(name))
                elif end < start:
                    reasons.append("PASS_STAGE_TIME_REVERSED:" + str(name))
        if r["parity"].get("semantic") != "PASS":
            reasons.append("PASS_WITHOUT_PARITY")
    return reasons


def verify(receipt_path, registry_path, at_time=None):
    verdict = {"schema": "szl.quartet.verifier-verdict.v1",
               "receipt": os.path.basename(receipt_path)}
    reasons = []
    try:
        with open(receipt_path, "r", encoding="utf-8") as f:
            r = json.load(f)
        with open(registry_path, "r", encoding="utf-8") as f:
            registry = json.load(f)
    except Exception as e:
        verdict.update({"decision": "INVALID", "reasons": ["UNREADABLE_INPUT:%s" % type(e).__name__]})
        return verdict
    reasons += check_schema_pinned()
    if not isinstance(r, dict) or not isinstance(registry, dict):
        verdict.update({"decision": "INVALID", "reasons": ["INPUT_NOT_OBJECT"]})
        return verdict
    try:
        reasons += check_well_formed(r)
        if "MISSING_FIELD:signature" not in reasons and "BAD_SIGNATURE_ALGORITHM" not in reasons:
            try:
                reasons += check_signature(r, registry, at_time)
            except Exception as e:
                reasons.append("SIGNATURE_CHECK_CRASHED:%s" % type(e).__name__)
        reasons += check_semantics(r)
        reasons += check_status_honesty(r)
    except (TypeError, KeyError, AttributeError, ValueError) as e:
        reasons.append("MALFORMED_RECEIPT:" + type(e).__name__)
    reasons = sorted(set(reasons))
    decision = "VALID" if not reasons else "INVALID"
    # a VALID signature on an honest HOLD receipt is a valid artifact reporting HOLD
    verdict.update({
        "decision": decision,
        "reasons": reasons,
        "reported_status": r.get("status"),
        "well_formed": not [x for x in reasons if x.startswith(("MISSING_FIELD", "BAD_"))],
        "signature_checks": not [x for x in reasons if x.startswith(("KEY_", "SIGNATURE_"))],
    })
    return verdict


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("receipt")
    ap.add_argument("registry")
    ap.add_argument("--at-time", default=None)
    args = ap.parse_args(argv)
    verdict = verify(args.receipt, args.registry, args.at_time)
    print(json.dumps(verdict, indent=2))
    return 0 if verdict["decision"] == "VALID" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
