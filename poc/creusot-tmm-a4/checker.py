#!/usr/bin/env python3
"""A4 independent checker: proof-carrying receipt validator (stdlib only).

Validates the hash bindings of the A4 proof-carrying evaluation receipt:
  - code   : poc/creusot-tmm-a4/src/lib.rs
  - build  : poc/creusot-tmm-a4/Cargo.toml (exact pins are law)
  - proof  : .github/workflows/creusot-tmm-a4.yml (the proof executor)
  - lock   : poc/creusot-tmm-a4/Cargo.lock (generated in CI; optional in
             the tree, mandatory in the CI artifact receipt)
  - chain  : the prior pass@k measurement receipt (A3) + PR #29 HEAD,
             binding A4 to the estate evidence chain
Fail-closed: any missing file, missing field, schema drift, or hash
mismatch exits 1 with a precise FAIL line. NEVER a warning-pass.

Modes:
  checker.py                     validate receipts/a4_receipt.json (fail closed)
  checker.py --generate --run-url URL   write the receipt from the current tree
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys

SCHEMA = "szl-a4-receipt/v1"
ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
CODE = "poc/creusot-tmm-a4/src/lib.rs"
CARGO_TOML = "poc/creusot-tmm-a4/Cargo.toml"
CARGO_LOCK = "poc/creusot-tmm-a4/Cargo.lock"
WORKFLOW = ".github/workflows/creusot-tmm-a4.yml"
RECEIPT = "poc/creusot-tmm-a4/receipts/a4_receipt.json"
PRIOR_MEASUREMENT = "b1fdc81fadc0f0715ad6174fca60ef16686e625383ee5c66cf92a0201215e136"
PR29_HEAD = "eb0e658f04a1e96e800872e83c47889d50735183"
TOOLCHAIN = {"creusot": "0.15.0", "why3": "1.8.2"}


def sha256_file(path: str) -> str | None:
    p = os.path.join(ROOT, path)
    if not os.path.isfile(p):
        return None
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def check(name: str, ok: bool, reason: str = "") -> bool:
    if ok:
        print("OK " + name)
    else:
        print("FAIL " + name + (" " + reason if reason else ""))
    return ok


def generate(run_url: str) -> int:
    vals = {
        "schema": SCHEMA,
        "code_sha256": sha256_file(CODE),
        "cargo_toml_sha256": sha256_file(CARGO_TOML),
        "workflow_sha256": sha256_file(WORKFLOW),
        "cargo_lock_sha256": sha256_file(CARGO_LOCK),
        "cargo_lock_generated_in_ci": sha256_file(CARGO_LOCK) is None,
        "toolchain": TOOLCHAIN,
        "prior_chain": {
            "passatk_measurement_receipt_sha256": PRIOR_MEASUREMENT,
            "pr29_head": PR29_HEAD,
        },
        "ci_run_url": run_url,
    }
    if vals["code_sha256"] is None or vals["cargo_toml_sha256"] is None or vals["workflow_sha256"] is None:
        print("FAIL generate missing tree artifact(s)")
        return 1
    out = os.path.join(ROOT, RECEIPT)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(vals, f, indent=1, sort_keys=True)
        f.write("\n")
    print("GENERATED " + RECEIPT)
    return 0


def validate() -> int:
    p = os.path.join(ROOT, RECEIPT)
    if not os.path.isfile(p):
        print("FAIL receipt missing " + RECEIPT)
        return 1
    with open(p, encoding="utf-8") as f:
        try:
            r = json.load(f)
        except json.JSONDecodeError as e:
            print("FAIL receipt not valid json: " + str(e))
            return 1
    ok = True
    ok &= check("schema", r.get("schema") == SCHEMA, "got " + repr(r.get("schema")))
    ok &= check("toolchain.creusot", (r.get("toolchain") or {}).get("creusot") == TOOLCHAIN["creusot"])
    ok &= check("toolchain.why3", (r.get("toolchain") or {}).get("why3") == TOOLCHAIN["why3"])
    ok &= check("code_sha256", r.get("code_sha256") == sha256_file(CODE))
    ok &= check("cargo_toml_sha256", r.get("cargo_toml_sha256") == sha256_file(CARGO_TOML))
    ok &= check("workflow_sha256", r.get("workflow_sha256") == sha256_file(WORKFLOW))
    lock = sha256_file(CARGO_LOCK)
    if lock is None:
        ok &= check(
            "cargo_lock_absent_flag",
            r.get("cargo_lock_generated_in_ci") is True and r.get("cargo_lock_sha256") is None,
            "lock absent in tree; receipt must flag ci generation",
        )
    else:
        ok &= check("cargo_lock_sha256", r.get("cargo_lock_sha256") == lock)
    pc = r.get("prior_chain") or {}
    ok &= check("prior_chain.measurement", pc.get("passatk_measurement_receipt_sha256") == PRIOR_MEASUREMENT)
    ok &= check("prior_chain.pr29_head", pc.get("pr29_head") == PR29_HEAD)
    ok &= check("ci_run_url", isinstance(r.get("ci_run_url"), str) and r.get("ci_run_url", "").startswith("http"))
    print("VALIDATE " + ("PASS" if ok else "FAIL-CLOSED"))
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--generate", action="store_true")
    ap.add_argument("--run-url", default="")
    a = ap.parse_args()
    if a.generate:
        if not a.run_url:
            print("FAIL --generate requires --run-url")
            return 1
        return generate(a.run_url)
    return validate()


if __name__ == "__main__":
    sys.exit(main())
