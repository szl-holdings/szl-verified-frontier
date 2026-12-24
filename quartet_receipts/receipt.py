"""Receipt build, semantic validation, and status derivation (fail-closed)."""
import uuid
from datetime import datetime, timezone
import re

SCHEMA_ID = "szl.quartet.receipt.v1"

HEX64 = "^[0-9a-f]{64}$"


def _now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def new_id():
    return str(uuid.uuid4())


def build(actor, delegation, authorization, source, inputs, environment, stages,
           metrics=None, parity=None, trace_id=None, parent_trace_id=None,
           disclosure=None, status=None):
    """Assemble a receipt dict. No defaults that could fake evidence:
    every required field must be supplied by the caller."""
    receipt = {
        "schema": SCHEMA_ID,
        "receipt_id": new_id(),
        "trace_id": trace_id or new_id(),
        "parent_trace_id": parent_trace_id,
        "actor": actor,
        "delegation": delegation,
        "authorization": authorization,
        "source": source,
        "inputs": inputs,
        "environment": environment,
        "stages": stages,
        "metrics": metrics if metrics is not None else {},
        "parity": parity if parity is not None else {"semantic": "UNKNOWN", "numeric_tolerance": 0.0},
        "signature": None,  # filled by signing.sign_receipt
        "disclosure": disclosure if disclosure is not None else {"public_fields": [], "redacted_fields": []},
        "status": status or "NOT_READY",
    }
    return receipt


def validate_semantics(receipt):
    """Fail-closed semantic checks beyond the JSON Schema. Returns (ok, reasons)."""
    reasons = []
    r = receipt
    if r.get("schema") != SCHEMA_ID:
        reasons.append("BAD_SCHEMA_ID")
        return False, reasons

    def is_dt(s):
        if not isinstance(s, str) or not s.endswith("Z"):
            return False
        try:
            datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ")
            return True
        except ValueError:
            return False

    d = r.get("delegation", {})
    if not (is_dt(d.get("issued_at")) and is_dt(d.get("expires_at"))):
        reasons.append("BAD_DELEGATION_TIME_FORMAT")
    elif d["expires_at"] <= d["issued_at"]:
        reasons.append("DELEGATION_EXPIRES_BEFORE_ISSUED")

    a = r.get("authorization", {})
    if a.get("decision") not in ("ALLOW", "DENY"):
        reasons.append("BAD_AUTHORIZATION_DECISION")
    if not a.get("reason"):
        reasons.append("AUTHORIZATION_REASON_ABSENT")
    pol = a.get("policy_sha256")
    import re
    if not isinstance(pol, str) or re.match(HEX64, pol) is None:
        reasons.append("BAD_POLICY_SHA256")

    s = r.get("source", {})
    if s.get("dirty") is True:
        reasons.append("SOURCE_DIRTY")

    for i, inp in enumerate(r.get("inputs", [])):
        lic = inp.get("license")
        if lic in (None, "", "UNKNOWN"):
            reasons.append("INPUT_LICENSE_UNKNOWN:%d" % i)

    for st in r.get("stages", []):
        if st.get("status") == "NOT_RUN" and st.get("output_sha256") is not None:
            reasons.append("NOT_RUN_WITH_OUTPUT:%s" % st.get("name"))
        if st.get("status") != "NOT_RUN" and not (is_dt(st.get("started_at")) and is_dt(st.get("ended_at"))):
            reasons.append("BAD_STAGE_TIME:%s" % st.get("name"))

    # delegation must still be valid when the last stage ended
    stage_starts = [st.get("started_at") for st in r.get("stages", [])
                    if isinstance(st.get("started_at"), str)]
    issued = r.get("delegation", {}).get("issued_at")
    if stage_starts and isinstance(issued, str) and min(stage_starts) < issued:
        reasons.append("DELEGATION_NOT_YET_VALID_AT_EXECUTION")
    stage_ends = [st.get("ended_at") for st in r.get("stages", [])
                  if isinstance(st.get("ended_at"), str)]
    if stage_ends and isinstance(d.get("expires_at"), str):
        if max(stage_ends) > d["expires_at"]:
            reasons.append("DELEGATION_EXPIRED_AT_EXECUTION")

    m = r.get("metrics", {})
    for k, v in m.items():
        if isinstance(v, float) and (v != v or v in (float("inf"), float("-inf"))):
            reasons.append("NONFINITE_METRIC:%s" % k)

    return (not reasons), reasons


def _pass_stage_evidence(stages):
    """A vacuous or unbound execution cannot support PASS."""
    if not isinstance(stages, list) or not stages:
        return ["NO_STAGE_EVIDENCE"]
    reasons = []
    names = set()
    for stage in stages:
        if not isinstance(stage, dict):
            reasons.append("MALFORMED_STAGE")
            continue
        name = stage.get("name")
        if not isinstance(name, str) or not name or name in names:
            reasons.append("STAGE_NAME_INVALID_OR_DUPLICATE")
        else:
            names.add(name)
        if stage.get("status") != "PASS":
            continue
        digest = stage.get("output_sha256")
        if not isinstance(digest, str) or re.fullmatch(HEX64, digest) is None:
            reasons.append("PASS_STAGE_WITHOUT_OUTPUT_HASH:" + str(name))
        try:
            start = datetime.strptime(stage.get("started_at"), "%Y-%m-%dT%H:%M:%SZ")
            end = datetime.strptime(stage.get("ended_at"), "%Y-%m-%dT%H:%M:%SZ")
            if end < start:
                reasons.append("PASS_STAGE_TIME_REVERSED:" + str(name))
        except (ValueError, TypeError):
            reasons.append("PASS_STAGE_TIME_INVALID:" + str(name))
    return reasons


def derive_status(receipt):
    """Derive the honest status from the evidence. PASS requires:
    authorization ALLOW, clean source, all input licenses known, every stage PASS,
    and parity.semantic PASS. Anything else is HOLD (or FAIL if a stage failed).
    UNKNOWN is never converted to PASS."""
    stages = receipt.get("stages")
    reasons = _pass_stage_evidence(stages)
    # The producer must not derive PASS beyond the delegated time window.
    delegation = receipt.get("delegation", {})
    expires = delegation.get("expires_at")
    issued = delegation.get("issued_at")
    for stage in stages if isinstance(stages, list) else []:
        if not isinstance(stage, dict) or stage.get("status") != "PASS":
            continue
        start, end = stage.get("started_at"), stage.get("ended_at")
        if isinstance(start, str) and isinstance(issued, str) and start < issued:
            reasons.append("DELEGATION_NOT_YET_VALID_AT_EXECUTION")
        if isinstance(end, str) and isinstance(expires, str) and end > expires:
            reasons.append("DELEGATION_EXPIRED_AT_EXECUTION")
    if receipt.get("authorization", {}).get("decision") != "ALLOW":
        reasons.append("AUTHORIZATION_NOT_ALLOW")
    if receipt.get("source", {}).get("dirty") is True:
        reasons.append("SOURCE_DIRTY")
    for i, inp in enumerate(receipt.get("inputs", [])):
        if inp.get("license") in (None, "", "UNKNOWN"):
            reasons.append("INPUT_LICENSE_UNKNOWN:%d" % i)
    for st in stages if isinstance(stages, list) else []:
        if not isinstance(st, dict):
            continue
        if st.get("status") == "FAIL":
            return "FAIL", ["STAGE_FAILED:%s" % st.get("name")]
        if st.get("status") != "PASS":
            reasons.append("STAGE_NOT_PASS:%s" % st.get("name"))
    if receipt.get("parity", {}).get("semantic") != "PASS":
        reasons.append("PARITY_SEMANTIC_NOT_PASS")
    if reasons:
        return "HOLD", reasons
    return "PASS", []
