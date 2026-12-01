#!/usr/bin/env python3
"""szl-state-inventory/v1 validator (stdlib only).

Validates a D-rung state-discovery inventory against the normative rules of
schema-v1.json (kept as the human-readable reference next to this file):

  * structural conformance (required keys, enums, exact key sets)
  * canonical serialization (sort_keys, compact separators, UTF-8)
  * pinned evidence: every 40-hex lowercase sha, every fact cites
    {repo, commit_sha, path, line_start, line_end, blob_sha} and the fact's
    commit matches its repo's pinned commit
  * unique ids across facts, inferences, unknowns, state classes, invariants
  * referential integrity: every basis id resolves to an existing fact
  * c_eligible is validator-derived, never author-asserted:
      c_eligible <=> status == "fact"
                    AND kind in C_ELIGIBLE_KINDS (never "other")
                    AND basis_ids non-empty and all resolve to FACTS
                    AND params conform to the kind's v1 params schema
    A stated c_eligible that disagrees with the derived value is an error.
  * rejection of inference-to-C promotion (fact-status invariant grounded in
    an inference) and of free-text-only C invariants (kind "other" claimed
    c_eligible)

Exit code 0 = valid. On --emit-receipt, writes a receipt JSON with the
inventory's sha256 over its exact canonical bytes.

Fail-closed: any unexpected condition raises or collects an error; there is
no warn-and-continue path that could manufacture a pass.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "szl-state-inventory/v1"
RECEIPT_SCHEMA = "szl.inventory-receipt/v1"

SHA40_RE = re.compile(r"^[0-9a-f]{40}$")
ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]*$")

STATUSES = ("fact", "inference", "unknown", "conflicted")
SOURCE_KINDS = ("code", "ci", "receipt")
LANE_POLICIES = ("read-only-audit", "read-only-host")
CLASS_KINDS = (
    "file",
    "sqlite",
    "lmdb",
    "jsonl",
    "policy_json",
    "remote_dataset",
    "ci_artifact",
)

# v1 invariant kinds. "other" exists but is never c_eligible (free-text-only
# invariants cannot ground rung C).
INVARIANT_KIND_PARAMS: dict[str, dict[str, str]] = {
    "atomic_single_key_write": {},
    "bounded_size": {"max_bytes": "int"},
    "content_digest_integrity": {},
    "append_only_chain": {},
    "monotonic_sequence": {},
    "writer_fencing": {},
    "fail_closed_read": {},
    "fail_closed_write": {},
    "lease_single_writer": {"heartbeat_s": "int", "stale_s": "int"},
    "snapshot_immutability": {},
    "deterministic_identity": {},
    "chain_digest_binding": {},
    "review_gate": {},
    "single_writer_lock": {},
    "other": {},
}
C_INELIGIBLE_KINDS = {"other"}


class Invalid(Exception):
    """A single validation failure (message goes into the error list)."""


def canonical(obj: Any) -> str:
    """The one canonical serialization: sorted keys, compact, UTF-8-safe."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _require(cond: bool, msg: str) -> None:
    if not cond:
        raise Invalid(msg)


def _check_keys(obj: Any, expected: set[str], where: str) -> None:
    _require(isinstance(obj, dict), f"{where}: must be an object")
    got = set(obj.keys())
    missing = expected - got
    extra = got - expected
    _require(not missing, f"{where}: missing keys {sorted(missing)}")
    _require(not extra, f"{where}: unexpected keys {sorted(extra)}")


def _check_sha(value: Any, where: str) -> None:
    _require(isinstance(value, str) and SHA40_RE.match(value), f"{where}: not a pinned 40-hex lowercase sha (got {value!r})")


def _check_id(value: Any, where: str) -> None:
    _require(isinstance(value, str) and ID_RE.match(value), f"{where}: malformed id {value!r}")


def _check_params(params: Any, kind: str, where: str) -> None:
    spec = INVARIANT_KIND_PARAMS[kind]
    _require(isinstance(params, dict), f"{where}: params must be an object")
    for key, typ in spec.items():
        if key in params:
            if typ == "int":
                _require(isinstance(params[key], int) and not isinstance(params[key], bool), f"{where}: params.{key} must be an int")
        else:
            raise Invalid(f"{where}: params missing required key {key!r} for kind {kind!r}")
    allowed = set(spec.keys())
    for key in params:
        if key not in allowed:
            raise Invalid(f"{where}: params key {key!r} not in v1 schema for kind {kind!r}")


def derive_c_eligible(inv: dict[str, Any], fact_ids: set[str]) -> bool:
    """Validator-derived c_eligible. Authors state it; we recompute it.

    Unknown kinds are structurally invalid (recorded elsewhere) and can never
    be c_eligible; this function stays total rather than raising."""
    if inv["status"] != "fact":
        return False
    if inv.get("kind") not in INVARIANT_KIND_PARAMS or inv["kind"] in C_INELIGIBLE_KINDS:
        return False
    if not inv["basis_ids"]:
        return False
    if not all(b in fact_ids for b in inv["basis_ids"]):
        return False
    try:
        _check_params(inv["params"], inv["kind"], "derive")
    except Invalid:
        return False
    return True


def validate_inventory(inv: Any) -> list[str]:
    """Return a list of errors; empty list = valid."""
    errors: list[str] = []

    def record(msg: str) -> None:
        errors.append(msg)

    # --- top level -----------------------------------------------------
    try:
        _check_keys(inv, {"schema_version", "audit", "repos", "facts", "inferences", "unknowns"}, "inventory")
        _require(inv["schema_version"] == SCHEMA_VERSION, f"schema_version: expected {SCHEMA_VERSION!r}, got {inv.get('schema_version')!r}")
        audit = inv["audit"]
        _check_keys(audit, {"rung", "pass", "generated_utc", "generated_by", "complete", "scope_note"}, "audit")
        _require(audit["rung"] == "D", "audit.rung: pass-1 inventory belongs to rung D")
        _require(isinstance(audit["pass"], int) and audit["pass"] >= 1, "audit.pass: must be an int >= 1")
        _require(isinstance(audit["generated_utc"], str) and audit["generated_utc"], "audit.generated_utc: required")
        _require(isinstance(audit["generated_by"], str) and audit["generated_by"], "audit.generated_by: required")
        _require(audit["complete"] is False, "audit.complete: a partial pass-1 inventory must state complete=false")
        _require(isinstance(audit["scope_note"], str) and audit["scope_note"], "audit.scope_note: required")
        _require(isinstance(inv["repos"], list) and inv["repos"], "repos: must be a non-empty list")
        _require(isinstance(inv["facts"], list) and inv["facts"], "facts: must be a non-empty list")
        _require(isinstance(inv["inferences"], list), "inferences: must be a list")
        _require(isinstance(inv["unknowns"], list), "unknowns: must be a list")
    except Invalid as e:
        record(str(e))
        return errors

    # --- repos and their pinned commits -------------------------------
    repo_pins: dict[str, str] = {}
    class_ids: set[str] = set()
    inv_ids: set[str] = set()
    for r in inv["repos"]:
        where = f"repo[{r.get('repo', '?')}]"
        try:
            _check_keys(r, {"repo", "default_branch", "commit_sha", "pinned_at_utc", "lane_policy", "coverage", "state_classes"}, where)
            _require(isinstance(r["repo"], str) and r["repo"], f"{where}.repo: required")
            _require(r["repo"] not in repo_pins, f"{where}: duplicate repo entry")
            _check_sha(r["commit_sha"], f"{where}.commit_sha")
            _require(r["lane_policy"] in LANE_POLICIES, f"{where}.lane_policy: must be one of {LANE_POLICIES}")
            repo_pins[r["repo"]] = r["commit_sha"]
            cov = r["coverage"]
            _check_keys(cov, {"complete", "include_paths", "note"}, f"{where}.coverage")
            _require(cov["complete"] is False, f"{where}.coverage.complete: partial pass must be false")
            _require(isinstance(cov["include_paths"], list) and cov["include_paths"], f"{where}.coverage.include_paths: non-empty list required")
            _require(isinstance(cov["note"], str) and cov["note"], f"{where}.coverage.note: required")
            _require(isinstance(r["state_classes"], list) and r["state_classes"], f"{where}.state_classes: non-empty list required")
            for sc in r["state_classes"]:
                scw = f"{where}.state_class[{sc.get('id', '?')}]"
                _check_keys(sc, {"id", "kind", "role", "storage", "key_model", "value_model", "operations", "concurrency", "lifecycle", "failure_semantics", "provenance", "invariants"}, scw)
                _check_id(sc["id"], scw)
                _require(sc["id"] not in class_ids, f"{scw}: duplicate state class id")
                class_ids.add(sc["id"])
                _require(sc["kind"] in CLASS_KINDS, f"{scw}.kind: must be one of {CLASS_KINDS}")
                for f in ("role", "storage", "key_model", "value_model", "concurrency", "lifecycle", "failure_semantics"):
                    _require(isinstance(sc[f], str) and sc[f].strip(), f"{scw}.{f}: required non-empty")
                _require(isinstance(sc["operations"], str) or (isinstance(sc["operations"], list) and sc["operations"]), f"{scw}.operations: non-empty str or list")
                prov = sc["provenance"]
                _check_keys(prov, {"basis_ids"}, f"{scw}.provenance")
                _require(isinstance(prov["basis_ids"], list) and prov["basis_ids"], f"{scw}.provenance.basis_ids: non-empty list required")
                _require(isinstance(sc["invariants"], list), f"{scw}.invariants: must be a list")
                for iv in sc["invariants"]:
                    ivw = f"{scw}.invariant[{iv.get('id', '?')}]"
                    _check_keys(iv, {"id", "kind", "params", "statement", "status", "basis_ids", "c_eligible"}, ivw)
                    _check_id(iv["id"], ivw)
                    _require(iv["id"] not in inv_ids, f"{ivw}: duplicate invariant id")
                    inv_ids.add(iv["id"])
                    _require(iv["kind"] in INVARIANT_KIND_PARAMS, f"{ivw}.kind: unknown kind {iv['kind']!r}")
                    _require(iv["status"] in STATUSES, f"{ivw}.status: must be one of {STATUSES}")
                    _require(isinstance(iv["statement"], str) and iv["statement"].strip(), f"{ivw}.statement: required")
                    _require(isinstance(iv["basis_ids"], list), f"{ivw}.basis_ids: must be a list")
                    _check_params(iv["params"], iv["kind"], ivw)
                    _require(isinstance(iv["c_eligible"], bool), f"{ivw}.c_eligible: must be a boolean")
        except Invalid as e:
            record(str(e))

    # --- facts ----------------------------------------------------------
    fact_ids: set[str] = set()
    for f in inv["facts"]:
        fw = f"fact[{f.get('id', '?')}]"
        try:
            _check_keys(f, {"id", "repo", "statement", "source"}, fw)
            _check_id(f["id"], fw)
            _require(f["id"] not in fact_ids, f"{fw}: duplicate fact id")
            fact_ids.add(f["id"])
            _require(f["repo"] in repo_pins, f"{fw}.repo: repo not pinned in repos[]")
            _require(isinstance(f["statement"], str) and f["statement"].strip(), f"{fw}.statement: required")
            src = f["source"]
            _check_keys(src, {"kind", "repo", "commit_sha", "path", "line_start", "line_end", "blob_sha"}, f"{fw}.source")
            _require(src["kind"] in SOURCE_KINDS, f"{fw}.source.kind: must be one of {SOURCE_KINDS}")
            _check_sha(src["commit_sha"], f"{fw}.source.commit_sha")
            _check_sha(src["blob_sha"], f"{fw}.source.blob_sha")
            _require(isinstance(src["path"], str) and src["path"], f"{fw}.source.path: required")
            _require(isinstance(src["line_start"], int) and isinstance(src["line_end"], int), f"{fw}.source: line_start/line_end ints required")
            _require(1 <= src["line_start"] <= src["line_end"], f"{fw}.source: need 1 <= line_start <= line_end")
            _require(src["repo"] == f["repo"], f"{fw}.source.repo: must match fact.repo")
            if f["repo"] in repo_pins and src["commit_sha"] != repo_pins[f["repo"]]:
                record(f"{fw}.source.commit_sha: does not match pinned commit for {f['repo']}")
        except Invalid as e:
            record(str(e))

    # --- inferences -----------------------------------------------------
    inference_ids: set[str] = set()
    for i in inv["inferences"]:
        iw = f"inference[{i.get('id', '?')}]"
        try:
            _check_keys(i, {"id", "statement", "based_on_fact_ids"}, iw)
            _check_id(i["id"], iw)
            _require(i["id"] not in inference_ids, f"{iw}: duplicate inference id")
            inference_ids.add(i["id"])
            _require(isinstance(i["statement"], str) and i["statement"].strip(), f"{iw}.statement: required")
            _require(isinstance(i["based_on_fact_ids"], list) and i["based_on_fact_ids"], f"{iw}.based_on_fact_ids: non-empty list required")
            for b in i["based_on_fact_ids"]:
                _require(b in fact_ids, f"{iw}: based_on_fact_ids references unknown fact {b!r}")
        except Invalid as e:
            record(str(e))

    # --- unknowns ---------------------------------------------------------
    unknown_ids: set[str] = set()
    for u in inv["unknowns"]:
        uw = f"unknown[{u.get('id', '?')}]"
        try:
            _check_keys(u, {"id", "statement", "blocks_c"}, uw)
            _check_id(u["id"], uw)
            _require(u["id"] not in unknown_ids, f"{uw}: duplicate unknown id")
            unknown_ids.add(u["id"])
            _require(isinstance(u["statement"], str) and u["statement"].strip(), f"{uw}.statement: required")
            _require(isinstance(u["blocks_c"], bool), f"{uw}.blocks_c: must be a boolean")
        except Invalid as e:
            record(str(e))

    # --- cross-references: basis ids, c_eligible derivation ----------------
    all_ids = fact_ids | inference_ids | unknown_ids
    for r in inv["repos"]:
        for sc in r["state_classes"]:
            for b in sc["provenance"]["basis_ids"]:
                if b not in all_ids:
                    record(f"state_class[{sc['id']}].provenance: references unknown id {b!r}")
            for iv in sc["invariants"]:
                for b in iv["basis_ids"]:
                    if b not in all_ids:
                        record(f"invariant[{iv['id']}]: basis_ids references unknown id {b!r}")
                derived = derive_c_eligible(iv, fact_ids)
                if iv["c_eligible"] != derived:
                    record(
                        f"invariant[{iv['id']}]: stated c_eligible={iv['c_eligible']} but validator derives {derived} "
                        f"(status={iv['status']!r}, kind={iv['kind']!r}, fact-backed basis="
                        f"{all(b in fact_ids for b in iv['basis_ids']) if iv['basis_ids'] else False})"
                    )
                if iv["status"] == "fact" and any(b in inference_ids for b in iv["basis_ids"]):
                    record(f"invariant[{iv['id']}]: INFERENCE-TO-C PROMOTION — fact-status invariant grounded in an inference id")

    return errors


def validate_canonical_file(path: Path) -> tuple[list[str], str]:
    """File-level check: bytes must be the exact canonical serialization."""
    errors: list[str] = []
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as e:
        return [f"file is not valid UTF-8: {e}"], ""
    try:
        obj = json.loads(text)
    except json.JSONDecodeError as e:
        return [f"file is not valid JSON: {e}"], ""
    errors.extend(validate_inventory(obj))
    canon_text = canonical(obj)
    if text not in (canon_text, canon_text + "\n"):
        errors.append("file is not in canonical serialization (json.dumps sort_keys, separators=(',',':'), ensure_ascii=False)")
    # The receipt pins the exact bytes of the file as committed (the optional
    # single trailing newline is part of the artifact).
    return errors, sha256_bytes(raw)


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("inventory", type=Path)
    ap.add_argument("--emit-receipt", type=Path, default=None)
    args = ap.parse_args(argv)

    errors, digest = validate_canonical_file(args.inventory)
    if errors:
        print(f"INVALID: {args.inventory}", file=sys.stderr)
        for e in errors:
            print(f"  - {e}", file=sys.stderr)
        return 1

    print(f"VALID: {args.inventory}")
    print(f"inventory_sha256: {digest}")
    if args.emit_receipt:
        receipt = {
            "schema": RECEIPT_SCHEMA,
            "inventory_path": args.inventory.name,
            "inventory_sha256": digest,
            "schema_version": SCHEMA_VERSION,
            "validator": "audit/d/state-inventory/validator/validate.py",
        }
        args.emit_receipt.write_text(canonical(receipt) + "\n", encoding="utf-8")
        print(f"receipt: {args.emit_receipt}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
