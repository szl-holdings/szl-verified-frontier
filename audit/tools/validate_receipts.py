"""Validates audit receipts, the pass10 summary artifact, and the invariant
inventory (stdlib only, fail-closed). Runs in CI on every change to audit/.

VALIDATOR VERSION 2.1 (versioned semantics change; see audit/d/pass03-10-manifest.md).
v1 required all receipts of a repo to agree on base_commit. v2 replaced that
with explicit hash-chain linkage: for a receipt of pass NN, previous_receipt.sha256
must equal the sha256 of the pass NN-1 receipt file of the same repo, and the
predecessor must be green. v2.1 (Kimi PR13 merge-ruling NO-GO fix) adds
cross-consistency: previous_receipt.path must name the actual predecessor file
(committed or evidence form), previous_receipt.base_commit must equal the
predecessor receipt's real base_commit, previous_receipt.source must be a known
form when present, and all pass 03-10 receipts present must share ONE frozen
measurement base (the frozen-base invariant of the staged-evidence workflow).
Historical base_commit values are immutable facts; receipts are never modified
or regenerated to satisfy validation (append-only). Completion (d_rung_complete)
is computed here, from the committed receipts only.

Modes:
  default          committed audit receipts + summary + inventory
  --receipts-dir D validate receipts under D (layout D/<repo>/*.json); inventory
                   and summary are out of scope in this mode (used by the pass08
                   tamper suite and audit/tests/run_negative_tests.py).
"""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RECEIPTS = ROOT / "audit" / "receipts"
INVENTORY = ROOT / "audit" / "inventory" / "invariants.json"
SUMMARY = RECEIPTS / "summary.json"
PASS_RE = re.compile(r"^pass([0-9]{2})_[a-z0-9_]+$")


def fail(msg):
    print("AUDIT_VALIDATION_FAIL: " + msg, file=sys.stderr)
    sys.exit(1)


def sha_file(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def validate_receipt_file(f, rel):
    r = json.loads(f.read_text(encoding="utf-8"))
    if r.get("schema") != "szl.audit.receipt/v1":
        fail(rel + " schema mismatch")
    if r.get("all_ok") is not True or r.get("tree_clean") is not True:
        fail(rel + " not green/clean; failed receipts must not be committed")
    m = PASS_RE.fullmatch(str(r.get("pass")))
    if not m:
        fail(rel + " bad pass id: " + repr(r.get("pass")))
    if not re.fullmatch(r"[0-9a-f]{40}", str(r.get("base_commit"))):
        fail(rel + " bad base_commit: " + repr(r.get("base_commit")))
    if f.stem != r.get("pass"):
        fail(rel + " filename does not match pass id")
    return r, int(m.group(1))


def validate_chain(repo_dir):
    """Validate every receipt in repo_dir, the passNN-1 hash linkage, the
    recorded-predecessor fact consistency, and the frozen D measurement base."""
    by_no = {}
    for f in sorted(repo_dir.glob("*.json")):
        rel = str(f)
        doc, no = validate_receipt_file(f, rel)
        if no in by_no:
            fail(rel + " duplicate pass number")
        by_no[no] = (f, doc)
    frozen_d_base = None
    for no in sorted(by_no):
        f, doc = by_no[no]
        # v2.1 frozen-base rule: passes 03-10 are all measured at ONE frozen
        # base (staged-evidence workflow); disagreeing bases are a violation.
        if no >= 3:
            b = str(doc.get("base_commit"))
            if frozen_d_base is None:
                frozen_d_base = b
            elif b != frozen_d_base:
                fail(str(f) + " violates the frozen D measurement base: pass 03-10 "
                     "receipts must share one base_commit; found " + b
                     + " after " + frozen_d_base)
        if no == 1:
            continue  # chain head
        prev = doc.get("previous_receipt")
        if not isinstance(prev, dict):
            fail(str(f) + " missing previous_receipt linkage")
        psha = prev.get("sha256")
        if not isinstance(psha, str) or not re.fullmatch(r"[0-9a-f]{64}", psha):
            fail(str(f) + " bad previous_receipt.sha256")
        if prev.get("all_ok") is not True:
            fail(str(f) + " previous_receipt not green")
        pred = by_no.get(no - 1)
        if pred is None:
            fail(str(f) + " missing predecessor pass%02d receipt in the same repo" % (no - 1))
        if sha_file(pred[0]) != psha:
            fail(str(f) + " previous_receipt.sha256 does not match predecessor file " + str(pred[0]))
        # v2.1 cross-consistency (Kimi PR13 NO-GO fix): every recorded fact
        # about the predecessor must match the actual predecessor receipt.
        allowed_paths = ("audit/receipts/" + repo_dir.name + "/" + pred[0].name,
                         "evidence/" + pred[0].name)
        if prev.get("path") not in allowed_paths:
            fail(str(f) + " previous_receipt.path does not name the predecessor file: "
                 + repr(prev.get("path")) + " (allowed: " + ", ".join(allowed_paths) + ")")
        if prev.get("base_commit") != pred[1].get("base_commit"):
            fail(str(f) + " previous_receipt.base_commit " + repr(prev.get("base_commit"))
                 + " does not match the predecessor receipt's actual base_commit "
                 + repr(pred[1].get("base_commit")))
        src = prev.get("source")
        if src is not None and src not in ("committed", "staged_external"):
            fail(str(f) + " previous_receipt.source is not a known form: " + repr(src))
    return by_no


def validate_summary(by_no):
    if not SUMMARY.is_file():
        if 10 in by_no:
            fail("pass10 receipt committed but audit/receipts/summary.json missing")
        return
    s = json.loads(SUMMARY.read_text(encoding="utf-8"))
    if s.get("schema") != "szl.audit.summary/v1":
        fail("summary schema mismatch")
    if s.get("d_rung_complete") is not False:
        fail("summary must record d_rung_complete=false (pre-pass10 snapshot; completion is "
             "computed post-merge by this validator)")
    entries = {e.get("pass"): e for e in s.get("passes_01_09", [])}
    if len(entries) != len(s.get("passes_01_09", [])):
        fail("summary contains duplicate pass entries")
    p10 = s.get("pass10") or {}
    if p10.get("pass") != "pass10_phase4_readiness":
        fail("summary pass10 entry malformed")
    if p10.get("receipt_sha256") is not None:
        fail("summary contains a self-referential pass10 receipt hash (prohibited)")
    for no, (f, doc) in sorted(by_no.items()):
        if no == 10:
            continue
        e = entries.get(doc["pass"])
        if not isinstance(e, dict):
            fail("summary missing entry for committed receipt " + doc["pass"])
        if e.get("sha256") != sha_file(f):
            fail("summary entry hash mismatch for " + doc["pass"])
    for name in entries:
        if PASS_RE.fullmatch(name) and int(name[4:6]) in by_no:
            continue
        fail("summary entry does not correspond to a committed receipt: " + repr(name))


def validate_inventory():
    if not INVENTORY.is_file():
        fail("inventory missing")
    inv = json.loads(INVENTORY.read_text(encoding="utf-8"))
    if inv.get("schema") != "szl.audit.inventory/v1":
        fail("inventory schema mismatch")
    if not re.fullmatch(r"[0-9a-f]{40}", str(inv.get("base_commit"))):
        fail("inventory base_commit malformed")
    ids = set()
    for e in inv.get("entries", []):
        iid = e.get("invariant_id")
        if not iid or not re.fullmatch(r"INV-[0-9]{3}", iid):
            fail("bad invariant_id: " + repr(iid))
        if iid in ids:
            fail("duplicate invariant_id")
        ids.add(iid)
        if e.get("status") not in ("witnessed", "assumed", "open"):
            fail(iid + " bad status")
        if not e.get("statement") or not e.get("verification"):
            fail(iid + " missing statement or verification")
        if e.get("status") == "witnessed":
            src = e.get("source_receipt")
            if not src or not (ROOT / src).is_file():
                fail(iid + " witnessed but source_receipt missing on disk: " + repr(src))
        if e.get("status") == "assumed" and e.get("blocking_for_C") and not e.get("open_question"):
            fail(iid + " assumed + blocking_for_C without open_question")
    return ids


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--receipts-dir", type=Path, default=None,
                    help="validate receipts under DIR (layout DIR/<repo>/*.json); "
                         "inventory and summary are out of scope in this mode")
    args = ap.parse_args()
    if args.receipts_dir is not None:
        rd = args.receipts_dir
        if not rd.is_dir():
            fail("receipts dir missing: " + str(rd))
        total = 0
        repos = sorted(d for d in rd.iterdir() if d.is_dir())
        if not repos:
            fail("no receipt directories under " + str(rd))
        for repodir in repos:
            total += len(validate_chain(repodir))
        if total == 0:
            fail("no receipts found under " + str(rd))
        print("AUDIT_VALIDATION_OK(v2,dir-mode) receipts=" + str(total))
        return
    # default mode: committed tree
    ids = validate_inventory()
    if not RECEIPTS.is_dir():
        fail("receipts directory missing")
    total = 0
    complete = True
    summary_repo_by_no = None
    for repodir in sorted(p for p in RECEIPTS.iterdir() if p.is_dir()):
        by_no = validate_chain(repodir)
        total += len(by_no)
        for no in range(1, 11):
            if no not in by_no:
                complete = False
        if repodir.name == "szl-verified-frontier":
            summary_repo_by_no = by_no
    if total == 0:
        fail("no receipts found")
    if summary_repo_by_no is None:
        fail("szl-verified-frontier receipt directory missing")
    validate_summary(summary_repo_by_no)
    print("AUDIT_VALIDATION_OK(v2) receipts=" + str(total) + " inventory_entries=" + str(len(ids))
          + " d_rung_complete=" + ("true" if complete else "false"))


if __name__ == "__main__":
    main()
