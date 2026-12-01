"""Pass10 stage-A aggregator: builds the szl.audit.summary/v1 artifact.

Two-stage finalization per audit/d/pass03-10-manifest.md: the summary is
generated BEFORE the pass10 receipt exists and deliberately contains NO
self-referential pass10 receipt hash. d_rung_complete is computed
independently by validate_receipts.py from the committed receipts AFTER pass10
lands; a partial audit is never reported as done.

Usage: python audit/tools/build_summary.py --repo szl-verified-frontier
           --evidence-dir <ABSOLUTE external dir> --out <path>/summary.json
"""
import argparse
import datetime
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run_pass import PASS_NAMES, ROOT, sha_file  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repo", required=True)
    ap.add_argument("--evidence-dir", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    ev = Path(a.evidence_dir)
    entries = []
    for no in ("01", "02", "03", "04", "05", "06", "07", "08", "09"):
        name = PASS_NAMES[no]
        committed = ROOT / "audit" / "receipts" / a.repo / (name + ".json")
        staged = ev / (name + ".json")
        p = committed if committed.is_file() else (staged if staged.is_file() else None)
        if p is None:
            print("FAIL pass %s receipt not found (committed or staged); partial stays "
                  "partial" % name, file=sys.stderr)
            return 1
        try:
            doc = json.loads(p.read_text(encoding="utf-8"))
        except Exception as exc:
            print("FAIL %s receipt unreadable: %s" % (name, exc), file=sys.stderr)
            return 1
        if doc.get("all_ok") is not True:
            print("FAIL %s receipt all_ok is not true; partial stays partial" % name,
                  file=sys.stderr)
            return 1
        entries.append({"pass": name,
                        "source": "committed" if p == committed else "staged_external",
                        "sha256": sha_file(p),
                        "base_commit": doc.get("base_commit"),
                        "all_ok": True})
    inv = json.loads((ROOT / "audit" / "inventory" / "invariants.json").read_text(encoding="utf-8"))
    blocking = [{"invariant_id": e.get("invariant_id"), "status": e.get("status"),
                 "open_question": e.get("open_question")}
                for e in inv.get("entries", []) if e.get("blocking_for_C")]
    summary = {
        "schema": "szl.audit.summary/v1",
        "repo": a.repo,
        "generated_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "note": "Two-stage finalization per audit/d/pass03-10-manifest.md: generated before the "
                "pass10 receipt exists; contains NO self-referential pass10 receipt hash. "
                "d_rung_complete is computed independently by validate_receipts.py from the "
                "committed receipts after pass10 lands.",
        "d_rung_complete": False,
        "passes_01_09": entries,
        "pass10": {"pass": PASS_NAMES["10"], "receipt_sha256": None,
                   "note": "pending at summary generation; self-reference prohibited"},
        "blocking_for_C": blocking,
    }
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("SUMMARY_OK passes=%d blocking_for_C=%d out=%s"
          % (len(entries), len(blocking), out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
