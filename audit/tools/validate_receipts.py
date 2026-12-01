"""Validates audit receipts and the invariant inventory (stdlib only, fail-closed).
Runs in CI on every change to audit/."""
import json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RECEIPTS = ROOT / "audit" / "receipts"
INVENTORY = ROOT / "audit" / "inventory" / "invariants.json"

def fail(msg):
    print("AUDIT_VALIDATION_FAIL: " + msg, file=sys.stderr)
    sys.exit(1)

def main():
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
            fail("duplicate invariant_id: " + iid)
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

    if not RECEIPTS.is_dir():
        fail("receipts directory missing")
    receipt_files = sorted(RECEIPTS.rglob("*.json"))
    if not receipt_files:
        fail("no receipts found")
    bases = {}
    for f in receipt_files:
        r = json.loads(f.read_text(encoding="utf-8"))
        if r.get("schema") != "szl.audit.receipt/v1":
            fail(str(f) + " schema mismatch")
        if r.get("all_ok") is not True or r.get("tree_clean") is not True:
            fail(str(f) + " not green/clean; failed receipts must not be committed")
        if not re.fullmatch(r"pass[0-9]{2}_[a-z0-9_]+", str(r.get("pass"))):
            fail(str(f) + " bad pass id")
        if not re.fullmatch(r"[0-9a-f]{40}", str(r.get("base_commit"))):
            fail(str(f) + " bad base_commit")
        repo = r.get("repo")
        bases.setdefault(repo, set()).add(r["base_commit"])
        if f.stem != r["pass"]:
            fail(str(f) + " filename does not match pass id")
    for repo, bs in bases.items():
        if len(bs) > 1:
            fail("repo " + repo + " receipts disagree on base_commit: " + ", ".join(sorted(bs)))
    print("AUDIT_VALIDATION_OK receipts=" + str(len(receipt_files)) + " inventory_entries=" + str(len(ids)))

if __name__ == "__main__":
    main()
