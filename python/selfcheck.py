"""Phase 0 self-check: reference correctness, schema shape, determinism.

Runs in CI with stdlib only. Green here means the skeleton is internally
consistent, NOT that anything is verified or certified.
"""

import json
import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "szl_verified_frontier"))

from reference import dot_f64, within_tolerance  # noqa: E402
from emit_receipt import make_receipt, receipt_sha256, REQUIRED_FIELDS  # noqa: E402

failures = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        failures.append(name)


# 1. reference correctness (exact small-case values)
check("dot known value", dot_f64([1.0, 2.0, 3.0], [4.0, 5.0, 6.0]) == 32.0)
check("dot empty", dot_f64([], []) == 0.0)

# 2. length mismatch fails closed
try:
    dot_f64([1.0], [1.0, 2.0])
    check("length mismatch fails closed", False)
except ValueError:
    check("length mismatch fails closed", True)

# 3. determinism: repeated runs are bit-identical (Python floats)
a = [i * 0.25 for i in range(1, 65)]
b = [(i * 0.5) - 16.0 for i in range(1, 65)]
check("deterministic replay", dot_f64(a, b) == dot_f64(a, b))

# 4. tolerance predicate
check("within tolerance true", within_tolerance(1.0001, 1.0, 1e-3))
check("within tolerance false", not within_tolerance(1.1, 1.0, 1e-3))

# 5. receipt schema shape
r = make_receipt("kernel-run", "szl-verified-frontier/dot_f64:v1", 32.0,
                 fp_mode="f64/strict-left-to-right/no-simd/no-fma",
                 backend="cpu/python-reference")
check("receipt has all required fields", all(f in r for f in REQUIRED_FIELDS))
h1 = receipt_sha256(r)
r2 = dict(r)
r2["result"] = 33.0
check("receipt hash changes with content", receipt_sha256(r2) != h1)

# 6. schema file parses and matches the declared id
schema_path = os.path.join(os.path.dirname(__file__), "..", "receipts", "receipt-schema.v1.json")
with open(schema_path, "r", encoding="utf-8") as f:
    schema = json.load(f)
check("schema file parses", schema.get("$id", "").endswith("receipt-schema.v1.json"))

print("")
if failures:
    print("SELFCHECK FAILED: " + ", ".join(failures))
    sys.exit(1)
print("SELFCHECK OK (skeleton internally consistent; nothing is certified)")