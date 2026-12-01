"""COFFEE CLI: certify a COFFEE program and emit an szl-receipt/v1 document.

Usage:
    python -m coffee.cli examples/multilayer_absorber.coffee [--program NAME]
        [--prior SHA256] [--out receipt.json]

Prints a summary; writes the full receipt to --out (stdout if omitted).
"""

import argparse
import json
import sys

from .certificate import certify, receipt_sha256


def main(argv=None):
    ap = argparse.ArgumentParser(prog="coffee", description="COFFEE v0.1 certifier")
    ap.add_argument("file", help="COFFEE source file")
    ap.add_argument("--program", default=None, help="program name to certify")
    ap.add_argument("--prior", default=None, help="prior receipt sha256 (chain)")
    ap.add_argument("--out", default=None, help="write receipt JSON to this path")
    args = ap.parse_args(argv)

    with open(args.file, "r", encoding="utf-8") as f:
        source = f.read()

    try:
        receipt, _detail = certify(source, program_name=args.program, prior_receipt=args.prior)
    except Exception as exc:  # fail closed, no partial receipts
        print("CERTIFY_FAILED %s: %s" % (type(exc).__name__, exc), file=sys.stderr)
        return 2

    doc = json.dumps(receipt, indent=1, sort_keys=True)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(doc + "\n")
    else:
        print(doc)

    print("program_sha256 " + receipt["inputs_sha256"]["coffee_program"])
    print("receipt_sha256 " + receipt_sha256(receipt))
    print(
        "certified %s band %s"
        % (
            receipt["result"]["certified"],
            (receipt["result"]["band"]["start_hz"], receipt["result"]["band"]["end_hz"])
            if receipt["result"]["band"]
            else None,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
