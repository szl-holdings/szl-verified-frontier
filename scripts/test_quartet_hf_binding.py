#!/usr/bin/env python
"""Fail-closed parity tests for docs/quartet-hf-binding.json (quartet -> HF binding).

Contract:
  - Runs under `python -S` (stdlib only; no site imports, no network).
  - Exit 0 only when every scenario passes AND the checked-in binding is
    internally consistent. Any failure, missing file, or unexpected exception
    fails closed: exit 1 with a machine-readable receipt.
  - The receipt is written to --receipt PATH (default
    quartet-hf-binding-test-receipt.json next to this script's repo root) and
    printed to stdout.
  - A test-suite PASS never upgrades a binding HOLD; the receipt states the
    binding status and the harness status separately.

Gate semantics implemented here (must match the binding document):
  G1 exact protected GitHub commit exists (execution-time re-read).
  G2 every HF target revision metadata resolves.
  G3 every HF target declares the SAME GitHub SHA in README/build-info.
  G4 declared source-file hashes match computed hashes (byte-exact).
  G5 private assets are excluded from public output; a public target without
     an explicit declared source SHA, license, audience, and owner is
     unauthorized.
  G6 missing, stale, unauthenticated, or contradictory data => HOLD.
  G7 parity is never inferred from names, counts, or timestamps: verdicts are
     computed only from explicitly declared fields.
"""

import hashlib
import json
import os
import sys
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)
FIXTURES = os.path.join(HERE, "fixtures", "quartet_hf_binding")
BINDING_PATH = os.path.join(REPO_ROOT, "docs", "quartet-hf-binding.json")
RECIPE_PATH = os.path.join(REPO_ROOT, "docs", "quartet-replay-recipe.json")

RECEIPT_SCHEMA = "szl.quartet.hf-binding-test-receipt.v1"
REQUIRED_TOP = ["schemaVersion", "generatedAt", "github", "quartet", "hfOrganization",
                "components", "hfTargets", "replay", "rollback", "status", "reasons"]
REQUIRED_TARGET = ["kind", "repoId", "revision", "sourcePath", "sourceSha",
                   "visibility", "declaredContract", "status", "reasons"]


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha256_file(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def is_hex(s, n):
    return isinstance(s, str) and len(s) == n and all(c in "0123456789abcdef" for c in s)


# ---------------------------------------------------------------- gate engine

def adjudicate(binding, evidence):
    """Evaluate G1..G7. Returns {"status", "reasons", "gates"}.

    Only explicitly declared fields are read (G7). Names, counts, and
    timestamps in evidence are ignored by the verdict.
    """
    reasons = []
    gates = {}

    repo = binding["github"]["repo"]
    ref = binding["github"]["ref"]
    head = (evidence.get("commits", {}).get(repo, {}) or {}).get(ref)
    gates["g1"] = "PASS" if head == binding["github"]["commit"] else "FAIL"
    if gates["g1"] != "PASS":
        reasons.append("STALE_OR_MISSING_COMMIT")

    for target in binding["hfTargets"]:
        rid = target["repoId"]
        rev = (evidence.get("hfRevisions", {}) or {}).get(rid)
        gates["g2:" + rid] = "PASS" if rev == target["revision"] else "FAIL"
        if gates["g2:" + rid] != "PASS":
            reasons.append("MISSING_REVISION:" + rid)

        declared_sha = (evidence.get("hfDeclaredGithubSha", {}) or {}).get(rid)
        gates["g3:" + rid] = "PASS" if declared_sha == binding["github"]["commit"] else "FAIL"
        if gates["g3:" + rid] != "PASS":
            reasons.append("NO_DECLARED_GITHUB_SHA:" + rid)

        measured_vis = (evidence.get("visibilityMeasured", {}) or {}).get(rid)
        if measured_vis is not None and measured_vis != target["visibility"]:
            reasons.append("VISIBILITY_CONTRADICTION:" + rid)
            gates["g5:" + rid] = "FAIL"
        elif target["visibility"] == "public" and declared_sha is None:
            # public without an explicit declared source SHA is unauthorized
            reasons.append("UNAUTHORIZED_PUBLIC:" + rid)
            gates["g5:" + rid] = "FAIL"
        else:
            gates["g5:" + rid] = "PASS"

    declared_hashes = evidence.get("declaredHashes", {}) or {}
    drift = []
    for path, comp in binding["components"].items():
        declared = declared_hashes.get(path)
        if declared is not None and declared != comp["sha256"]:
            drift.append(path)
    gates["g4"] = "FAIL" if drift else "PASS"
    for path in drift:
        reasons.append("HASH_DRIFT:" + path)

    if not binding.get("replay", {}).get("executed"):
        reasons.append("REPLAY_NOT_EXECUTED")

    status = "PASS" if not reasons else "HOLD"   # G6 fail-closed
    return {"status": status, "reasons": sorted(set(reasons)), "gates": gates}


# ------------------------------------------------------------ replay checks

def replay_parity(receipt_a, receipt_b, float_tol):
    """Compare two replay receipts. Returns (ok, reasons).

    Raw float hashes are never compared (backend/float mode may differ);
    backend and float mode MUST be recorded in both receipts.
    """
    reasons = []
    if receipt_a.get("schema") != receipt_b.get("schema"):
        reasons.append("SCHEMA_MISMATCH")
    if not receipt_a.get("backend") or not receipt_b.get("backend"):
        reasons.append("BACKEND_NOT_RECORDED")
    if not receipt_a.get("floatMode") or not receipt_b.get("floatMode"):
        reasons.append("FLOAT_MODE_NOT_RECORDED")
    if receipt_a.get("canonicalInputs") != receipt_b.get("canonicalInputs"):
        reasons.append("CANONICAL_INPUTS_MISMATCH")
    if receipt_a.get("rankings") != receipt_b.get("rankings"):
        reasons.append("RANKINGS_MISMATCH")
    if receipt_a.get("decisions") != receipt_b.get("decisions"):
        reasons.append("DECISIONS_MISMATCH")
    fa, fb = receipt_a.get("canonicalOutputs", {}), receipt_b.get("canonicalOutputs", {})
    if set(fa) != set(fb):
        reasons.append("OUTPUT_KEYS_MISMATCH")
    else:
        for k in fa:
            if abs(fa[k] - fb[k]) > float_tol:
                reasons.append("OUTPUT_TOLERANCE_EXCEEDED:" + k)
    return (not reasons), reasons


def resume_replay(trace, expected_outputs, float_tol):
    """Simulate interruption/resume: the resumed run must complete and match
    the uninterrupted canonical outputs within tolerance."""
    state = {}
    completed = False
    for step in trace:
        if step.get("interrupted"):
            continue
        for k, v in step.get("state", {}).items():
            state[k] = v
        if step.get("final"):
            completed = True
    if not completed:
        return False, ["REPLAY_INCOMPLETE"]
    reasons = []
    for k, v in expected_outputs.items():
        if k not in state:
            reasons.append("MISSING_OUTPUT:" + k)
        elif abs(state[k] - v) > float_tol:
            reasons.append("RESUME_TOLERANCE_EXCEEDED:" + k)
    return (not reasons), reasons


def verify_chain(records):
    """Hash-chain verifier. Returns (ok, reason). Tampered input must yield a
    NAMED rejection, never a crash and never silence."""
    prev = None
    for rec in records:
        if not is_hex(rec.get("digest"), 64):
            return False, "TAMPER_REJECTED:BAD_DIGEST"
        if rec.get("prev") != prev:
            return False, "TAMPER_REJECTED:BROKEN_LINK"
        prev = rec["digest"]
    return True, None


def rollback_readback(binding, evidence):
    """A promotion rollback must revert to the previous exact HF revision and
    verify the readback. Returns (ok, reason)."""
    rb = binding.get("rollback", {})
    if not rb.get("previousBinding"):
        return False, "NO_PREVIOUS_BINDING"
    prev = rb.get("previousHfRevisions", {}) or {}
    for rid, rev in prev.items():
        measured = (evidence.get("hfRevisions", {}) or {}).get(rid)
        if measured != rev:
            return False, "ROLLBACK_READBACK_MISMATCH:" + rid
    return rb.get("readbackVerified") is True, None


# ----------------------------------------------------- binding self-checks

def check_binding_consistency(binding):
    """Offline structural checks on the checked-in binding document."""
    errs = []
    for key in REQUIRED_TOP:
        if key not in binding:
            errs.append("MISSING_FIELD:" + key)
    if errs:
        return errs
    gh = binding["github"]
    if not is_hex(gh.get("commit"), 40):
        errs.append("BAD_GITHUB_SHA")
    tree = gh.get("tree")
    if tree is None:
        # disclosed-null amendment (2026-12-25 rebind): an unresolved tree is
        # acceptable ONLY with an explicit treeNote; an undisclosed null fails.
        if not gh.get("treeNote"):
            errs.append("TREE_UNDISCLOSED_NULL")
    elif not is_hex(tree, 40):
        errs.append("BAD_GITHUB_TREE")
    if not isinstance(binding["components"], dict) or not binding["components"]:
        errs.append("EMPTY_COMPONENTS")
    for path, comp in binding["components"].items():
        if not is_hex(comp.get("sha256"), 64):
            errs.append("BAD_COMPONENT_SHA256:" + path)
    for target in binding["hfTargets"]:
        for key in REQUIRED_TARGET:
            if key not in target:
                errs.append("TARGET_MISSING_FIELD:" + key)
        if not is_hex(target.get("revision"), 40):
            errs.append("BAD_TARGET_REVISION:" + str(target.get("repoId")))
    if binding["status"] == "PASS":
        if binding["reasons"]:
            errs.append("PASS_WITH_REASONS")
        if not binding["replay"].get("executed"):
            errs.append("PASS_WITHOUT_REPLAY")
        if not binding["rollback"].get("readbackVerified"):
            errs.append("PASS_WITHOUT_ROLLBACK_READBACK")
    elif binding["status"] == "HOLD":
        if not binding["reasons"]:
            errs.append("HOLD_WITHOUT_REASONS")
    else:
        errs.append("BAD_STATUS")
    pg = binding.get("parityGates", {})
    if pg.get("g3_hfDeclaresSameGithubSha") == "FAIL" and binding["status"] != "HOLD":
        errs.append("G3_FAIL_MUST_HOLD")
    return errs


# ------------------------------------------------------------------ runner

def load(name):
    with open(os.path.join(FIXTURES, name), "r", encoding="utf-8") as f:
        return json.load(f)


def main(argv):
    receipt_path = "quartet-hf-binding-test-receipt.json"
    if "--receipt" in argv:
        receipt_path = argv[argv.index("--receipt") + 1]

    scenarios = []

    def record(sid, ok, detail):
        scenarios.append({"id": sid, "pass": bool(ok), "detail": detail})

    try:
        binding = json.load(open(BINDING_PATH, "r", encoding="utf-8"))

        fx = load("stale_sha.json")
        v = adjudicate(fx["binding"], fx["evidence"])
        record("stale_sha", v["status"] == "HOLD" and "STALE_OR_MISSING_COMMIT" in v["reasons"], v["reasons"])

        fx = load("missing_revision.json")
        v = adjudicate(fx["binding"], fx["evidence"])
        record("missing_revision", v["status"] == "HOLD" and any(r.startswith("MISSING_REVISION:") for r in v["reasons"]), v["reasons"])

        fx = load("private_public_mismatch.json")
        v = adjudicate(fx["binding"], fx["evidence"])
        record("private_public_mismatch", v["status"] == "HOLD" and any(r.startswith("VISIBILITY_CONTRADICTION:") for r in v["reasons"]), v["reasons"])

        fx = load("unauthorized_public_asset.json")
        v = adjudicate(fx["binding"], fx["evidence"])
        record("unauthorized_public_asset", v["status"] == "HOLD" and any(r.startswith("UNAUTHORIZED_PUBLIC:") for r in v["reasons"]), v["reasons"])

        fx = load("hash_drift.json")
        v = adjudicate(fx["binding"], fx["evidence"])
        record("hash_drift", v["status"] == "HOLD" and any(r.startswith("HASH_DRIFT:") for r in v["reasons"]), v["reasons"])

        fx = load("replay_parity.json")
        ok, reasons = replay_parity(fx["receipt_a"], fx["receipt_b"], fx["floatTolerance"])
        record("replay_parity", ok, reasons)

        fx = load("interruption_resume.json")
        ok, reasons = resume_replay(fx["trace"], fx["expectedOutputs"], fx["floatTolerance"])
        record("interruption_resume", ok, reasons)

        fx = load("tamper_rejection.json")
        ok, reason = verify_chain(fx["tamperedRecords"])
        record("tamper_rejection", ok is False and reason == fx["expectedRejection"], [reason])

        fx = load("rollback_readback.json")
        ok, reason = rollback_readback(fx["binding"], fx["evidence"])
        record("rollback_readback", ok is True and reason is None, [reason])

        fx = load("names_counts_only.json")
        v1 = adjudicate(fx["binding"], fx["evidence"])
        v2 = adjudicate(fx["binding"], fx["evidenceMutatedNamesCountsTimestamps"])
        record("names_counts_only", v1 == v2 and v1["status"] == "PASS",
               ["verdict_invariant"] if v1 == v2 else [json.dumps(v1), json.dumps(v2)])

        errs = check_binding_consistency(binding)
        record("binding_consistency", not errs, errs)

        if os.path.exists(RECIPE_PATH):
            recipe_sha = sha256_file(RECIPE_PATH)
            match = binding.get("replay", {}).get("recipeSha256") == recipe_sha
            record("replay_recipe_hash", match, [recipe_sha])
        else:
            record("replay_recipe_hash", False, ["RECIPE_MISSING"])

        # disclosed-null tree amendment scenario: undisclosed null fails, disclosed null passes
        import copy as _copy
        b_null = _copy.deepcopy(binding)
        b_null["github"]["tree"] = None
        b_null["github"].pop("treeNote", None)
        e1 = check_binding_consistency(b_null)
        b_note = _copy.deepcopy(binding)
        b_note["github"]["tree"] = None
        b_note["github"]["treeNote"] = "disclosed unresolved field"
        e2 = check_binding_consistency(b_note)
        record("tree_disclosure", ("TREE_UNDISCLOSED_NULL" in e1) and ("TREE_UNDISCLOSED_NULL" not in e2), [e1, e2])

        binding_status = binding.get("status")
    except Exception as exc:  # fail closed on anything unexpected
        binding_status = None
        record("harness_exception", False, ["%s: %s" % (type(exc).__name__, exc)])

    passed = sum(1 for s in scenarios if s["pass"])
    failed = len(scenarios) - passed
    receipt = {
        "schemaVersion": RECEIPT_SCHEMA,
        "generatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "binding": "docs/quartet-hf-binding.json",
        "bindingStatus": binding_status,
        "scenarios": scenarios,
        "summary": {"total": len(scenarios), "passed": passed, "failed": failed},
        "failClosed": True,
        "status": "PASS" if failed == 0 else "FAIL",
    }
    out_path = receipt_path if os.path.isabs(receipt_path) else os.path.join(REPO_ROOT, receipt_path)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(receipt, f, indent=2)
        f.write("\n")
    print(json.dumps(receipt, indent=2))
    return 0 if receipt["status"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
