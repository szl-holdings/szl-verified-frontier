"""Read-only mapping from quartet receipt fields to W3C PROV-DM terms (issue #71).

Source read 2026-12-26:
  PROV-DM, W3C Recommendation 30 April 2013,
  https://www.w3.org/TR/2013/REC-prov-dm-20130430/
  PROV-CONSTRAINTS, W3C Recommendation 30 April 2013,
  https://www.w3.org/TR/2013/REC-prov-constraints-20130430/

This mapping does not change any historical receipt schema and does not claim
PROV compliance. It keeps three things distinct:
  declared input  != actual read (usage)  != evidence of derivation.
A declared input that was not read is never reported as used or derived.
Derivation requires distinct influence evidence. Generation must precede
downstream use (PROV-CONSTRAINTS Constraint 37). Delegation labels are not
permission.
"""
from __future__ import annotations

MAPPING = {
    "receipt": "prov:Entity (a provenance record; a bundle only if it contains provenance statements)",
    "stage": "prov:Activity",
    "actor": "prov:Agent",
    "inputs[].declared": "declared input: NOT a prov:Usage by itself",
    "inputs[].read_observed": "prov:Usage (used) only when an actual read is observed",
    "stages[].output": "prov:Generation (wasGeneratedBy) of the output entity",
    "derivation": "prov:Derivation (wasDerivedFrom) only with distinct influence evidence",
    "delegation": "prov:Delegation (actedOnBehalfOf) describes responsibility, not authorization",
    "authorization.decision": "SZL authorization decision; no PROV-DM equivalent is asserted",
}


def map_fixture(fixture: dict) -> dict:
    """Map one activity fixture. Returns used, derived, and named holds."""
    reasons = []
    declared = list(fixture.get("declared_inputs", []))
    reads = fixture.get("reads", [])
    read_ids = []
    for r in reads:
        if isinstance(r, dict) and r.get("observed") is True and isinstance(r.get("input"), str):
            read_ids.append(r["input"])
    used = []
    for name in declared:
        if name in read_ids:
            used.append(name)
    undeclared_reads = [n for n in read_ids if n not in declared]
    if undeclared_reads:
        reasons.append("READ_OF_UNDECLARED_INPUT")

    influence = fixture.get("influence_evidence", [])
    derived = []
    for ev in influence:
        if not isinstance(ev, dict):
            reasons.append("INFLUENCE_EVIDENCE_MALFORMED")
            continue
        src = ev.get("from_input")
        if src not in used:
            reasons.append("DERIVATION_WITHOUT_OBSERVED_USAGE:" + str(src))
            continue
        if ev.get("kind") != "influence":
            reasons.append("DERIVATION_EVIDENCE_NOT_INFLUENCE:" + str(src))
            continue
        derived.append(src)

    generated_at = fixture.get("generated_at")
    downstream = fixture.get("downstream_uses", [])
    for use in downstream:
        t = use.get("at") if isinstance(use, dict) else None
        if not isinstance(generated_at, str) or not isinstance(t, str):
            reasons.append("GENERATION_OR_USE_TIME_MISSING")
        elif t < generated_at:
            reasons.append("USE_PRECEDES_GENERATION")

    producer = fixture.get("producer_account")
    verifier = fixture.get("verifier_account")
    if producer and verifier and producer == verifier:
        reasons.append("PRODUCER_AND_VERIFIER_NOT_SEPARATE")

    delegation = fixture.get("delegation") or {}
    authorization = fixture.get("authorization") or {}
    delegation_is_permission = False
    if delegation and authorization.get("decision") != "ALLOW":
        reasons.append("DELEGATION_LABEL_IS_NOT_PERMISSION")

    not_used = [n for n in declared if n not in used]
    return {
        "schema": "szl.quartet.prov-mapping.v1",
        "prov_compliance_claimed": False,
        "declared_inputs": declared,
        "used": used,
        "declared_but_not_read": not_used,
        "derived_from": derived,
        "delegation_is_permission": delegation_is_permission,
        "holds": sorted(set(reasons)),
        "mapping": MAPPING,
    }
