#!/usr/bin/env python3
"""COFFEE examples driver (re-homed from the device-staged postbench/03_coffee_examples.py).

Certifies every examples/*.coffee with the real certify() path, validates each receipt with the
independent transfer-matrix checker (coffee/checker.py), and replays the frozen pass03 malformed
corpus through the real CLI, requiring a fail-closed rejection (exit 2, CERTIFY_FAILED prefix,
no receipt written, case bytes unchanged).

It does NOT author or add examples: per docs/SPEC_EXTENSION_coffee.md the examples stay behind the
spec-extension guard. Receipts are evidence under stated assumptions, not physical truth.
Runs on GitHub Actions only; no secrets.
"""

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out-dir", type=Path, default=ROOT / "oracle-out")
    args = ap.parse_args()
    out = args.out_dir
    (out / "examples").mkdir(parents=True, exist_ok=True)

    from coffee.certificate import certify, receipt_sha256
    from coffee.checker import check_certificate

    failures = []
    summary = {"schema": "szl-verified-frontier/coffee-examples-summary:v1", "examples": [], "corpus": []}

    for path in sorted((ROOT / "examples").glob("*.coffee")):
        src = path.read_text(encoding="utf-8")
        rec = {"file": str(path.relative_to(ROOT)), "sha256": hashlib.sha256(src.encode()).hexdigest()}
        try:
            receipt, _ = certify(src)
            report = check_certificate(receipt, src)
            rec.update(certified=receipt["result"]["certified"], band=receipt["result"]["band"],
                       receipt_sha256=receipt_sha256(receipt), checker_valid=report["valid"],
                       status="PASS" if receipt["result"]["certified"] and report["valid"] else "FAIL")
            (out / "examples" / (path.stem + ".receipt.json")).write_text(
                json.dumps(receipt, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        except Exception as exc:  # noqa: BLE001 (fail closed, record, continue)
            rec.update(status="FAIL", error="%s: %s" % (type(exc).__name__, exc))
        if rec["status"] != "PASS":
            failures.append(rec["file"])
        summary["examples"].append(rec)

    corpus_dir = ROOT / "audit/d/pass03-corpus"
    manifest = json.loads((corpus_dir / "manifest.json").read_text(encoding="utf-8"))
    for case in manifest["cases"]:
        case_path = corpus_dir / case["file"]
        rec = {"case_id": case["case_id"], "expected_class": case["expected_failure_class"]}
        digest = hashlib.sha256(case_path.read_bytes()).hexdigest()
        if digest != case["sha256"]:
            rec.update(status="FAIL", error="case bytes changed")
        else:
            with tempfile.TemporaryDirectory() as tmp:
                target = Path(tmp) / "receipt.json"
                p = subprocess.run([sys.executable, "-m", "coffee.cli", str(case_path), "--out", str(target)],
                                   cwd=ROOT, capture_output=True, text=True, timeout=120)
                rejected = (p.returncode == manifest["expected_exit"]
                            and p.stderr.startswith(manifest["expected_stderr_prefix"])
                            and case["expected_failure_class"] in p.stderr
                            and not target.exists())
                rec.update(exit=p.returncode, stderr=p.stderr.strip()[:200],
                           status="PASS" if rejected else "FAIL")
        if rec["status"] != "PASS":
            failures.append("corpus:" + case["case_id"])
        summary["corpus"].append(rec)

    summary["status"] = "EXAMPLES_GREEN" if not failures and summary["examples"] else "EXAMPLES_RED"
    summary["failures"] = failures
    (out / "coffee-examples-summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0 if summary["status"] == "EXAMPLES_GREEN" else 1


if __name__ == "__main__":
    sys.exit(main())
