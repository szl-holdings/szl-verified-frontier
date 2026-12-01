"""Independent-certificate checker driver (frozen interface for passes 04/08).

DISCOVERY (2026-12-01): coffee/checker.py defines check_certificate() and
CertificateRejected but has NO command-line entry point. This driver is the
frozen CLI form recorded in audit/d/pass03-10-manifest.md; it adds no
validation logic of its own and trusts nothing from the solver plane.

Exit codes: 0 = certificate valid; 3 = REJECTED (fail-closed); 4 = IO/usage
error. A structured JSON verdict is printed on stdout in every case.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from coffee.checker import check_certificate, CertificateRejected  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--receipt", required=True, help="certificate receipt JSON path")
    ap.add_argument("--source", required=True, help="COFFEE source path (repo-relative or absolute)")
    a = ap.parse_args()
    try:
        receipt = json.loads(Path(a.receipt).read_text(encoding="utf-8"))
        source_path = Path(a.source)
        if not source_path.is_absolute():
            source_path = ROOT / source_path
        source = source_path.read_text(encoding="utf-8")
    except Exception as exc:
        print(json.dumps({"valid": False, "rejected_by": type(exc).__name__, "reason": str(exc)}))
        return 4
    try:
        report = check_certificate(receipt, source)
    except CertificateRejected as exc:
        print(json.dumps({"valid": False, "rejected_by": "CertificateRejected", "reason": str(exc)}))
        return 3
    except Exception as exc:  # fail closed on anything malformed
        print(json.dumps({"valid": False, "rejected_by": type(exc).__name__, "reason": str(exc)}))
        return 3
    print(json.dumps({**report, "valid": True}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
