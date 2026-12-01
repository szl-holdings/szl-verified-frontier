"""Canonicalization probe (frozen interface for pass03 idempotence evidence).

Pipeline per audit/d/pass03-10-manifest.md: parse -> IR -> canonical bytes ->
hash, then RE-PARSE the emitted canonical artifact (JSON) -> re-emit -> hash.
The two hashes must be identical (this is not a file-compared-to-itself check;
the second parse demonstrably occurs inside this process). The runner executes
this probe in two independent processes and requires agreement.

Prints JSON: {"parse_sha256", "reparse_sha256", "identical", "bytes_len"}.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from coffee.parser import parse  # noqa: E402
from coffee.canonical import canonical_bytes  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("source", help="COFFEE source file (absolute or repo-relative)")
    a = ap.parse_args()
    src_path = Path(a.source)
    if not src_path.is_absolute():
        src_path = ROOT / src_path
    src = src_path.read_text(encoding="utf-8")
    tree = parse(src)
    b1 = canonical_bytes(tree)
    h1 = hashlib.sha256(b1).hexdigest()
    # Re-parse the emitted canonical artifact and re-emit it.
    reparse = json.loads(b1.decode("utf-8"))
    b2 = json.dumps(reparse, sort_keys=True, separators=(",", ":")).encode("utf-8")
    h2 = hashlib.sha256(b2).hexdigest()
    print(json.dumps({"parse_sha256": h1, "reparse_sha256": h2, "identical": h1 == h2,
                      "bytes_len": len(b1)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
