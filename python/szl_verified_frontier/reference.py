"""Reference implementation plane (Phase 0, PROPOSE-ONLY).

A Python result is a cross-check, never a certificate (docs/ARCHITECTURE.md).
"""


def dot_f64(a, b):
    """Strict left-to-right f64 dot product, matching the Rust contract
    szl-verified-frontier/dot_f64:v1 for differential testing."""
    if len(a) != len(b):
        raise ValueError("length mismatch")
    acc = 0.0
    for x, y in zip(a, b):
        acc += x * y
    return acc


def within_tolerance(actual, expected, tol):
    """Tolerance predicate mirrored from the Lean contract WithinAbs."""
    return abs(actual - expected) <= tol