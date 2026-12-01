#!/usr/bin/env python3
"""pass@k harness: unbiased estimator over recipe-profile target results.

Estimator (Chen et al. 2021, "Evaluating Large Language Models Trained on
Code"):

    pass@k = 1 - C(n - c, k) / C(n, k)

where n is the number of samples drawn per target and c is the number that
passed. Computed with exact integer arithmetic (fractions.Fraction); no
floating point enters the estimator.

Honesty rules (estate doc-truth):
  - The harness measures pass@k of RECORDED sample outcomes. It certifies
    nothing about the physical kernels; target outcomes come from the Rust
    differential rungs and their receipts.
  - A single target with n < k is reported UNAVAILABLE_k_gt_n and excluded
    from that k's aggregate; it is never clamped and never imputed. A k
    larger than every target's n yields an UNAVAILABLE aggregate, not a
    fabricated number.
  - Every invocation can emit an append-only receipt chained by sha256 to
    the previous receipt in the chain.
  - Repo rule satisfied: the tool carries its own differential witness
    (closed form vs exhaustive subset enumeration), runnable via
    --self-differential and embedded in receipts produced with it.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import sys
from datetime import datetime, timezone
from fractions import Fraction
from itertools import combinations
from math import comb

SCHEMA = "szl-receipt/v1"
CONTRACT_ID = "passatk/recipe_profile:v1"


def pass_at_k(n: int, c: int, k: int) -> Fraction:
    """Unbiased pass@k for c correct out of n samples, drawn k at a time.

    Exact integer arithmetic; returns a Fraction in [0, 1].
    Raises ValueError on invalid n, c, or k (k must satisfy 1 <= k <= n).
    """
    if not isinstance(n, int) or not isinstance(c, int) or not isinstance(k, int):
        raise ValueError("n, c, k must be integers")
    if n < 1:
        raise ValueError("n must be >= 1")
    if not 0 <= c <= n:
        raise ValueError("c must satisfy 0 <= c <= n")
    if not 1 <= k <= n:
        raise ValueError("k must satisfy 1 <= k <= n (k > n is rejected, not clamped)")
    if n - c < k:
        # every k-subset must contain at least one passing sample
        return Fraction(1)
    return Fraction(1) - Fraction(comb(n - c, k), comb(n, k))


def brute_force_pass_at_k(samples, k: int) -> Fraction:
    """Reference estimator by exhaustive subset enumeration (tool differential).

    samples: sequence of booleans (True = passed). Enumerates all C(n, k)
    k-subsets of sample positions; pass@k is the fraction of subsets that
    contain at least one passing sample. Exact and slow; tests only.
    """
    n = len(samples)
    if not 1 <= k <= n:
        raise ValueError("k must satisfy 1 <= k <= n")
    idx = list(range(n))
    total = comb(n, k)
    hitting = 0
    for subset in combinations(idx, k):
        if any(samples[i] for i in subset):
            hitting += 1
    return Fraction(hitting, total)


def run_self_differential(max_n: int = 8) -> dict:
    """Differential witness of the tool itself (repo rule).

    Compares the closed-form estimator against exhaustive subset
    enumeration over every (n, c, k) in the small-n cube. Raises
    AssertionError on any mismatch; returns counters for the receipt.
    """
    subsets = 0
    comparisons = 0
    for n in range(1, max_n + 1):
        for c in range(0, n + 1):
            samples = [i < c for i in range(n)]
            for k in range(1, n + 1):
                a = pass_at_k(n, c, k)
                b = brute_force_pass_at_k(samples, k)
                if a != b:
                    raise AssertionError(
                        "self-differential mismatch n=%d c=%d k=%d" % (n, c, k))
                subsets += comb(n, k)
                comparisons += 1
    return {"max_n": max_n, "subsets_enumerated": subsets,
            "comparisons": comparisons, "all_equal": True}


def load_results(path: str) -> dict:
    """Load and validate a target-results JSON file."""
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, dict) or "targets" not in data:
        raise ValueError("results file must be a JSON object with a 'targets' list")
    targets = data["targets"]
    if not isinstance(targets, list) or not targets:
        raise ValueError("results file must contain at least one target")
    seen_ids = set()
    for t in targets:
        if not isinstance(t, dict):
            raise ValueError("each target must be an object")
        tid = t.get("id")
        if not isinstance(tid, str) or not tid:
            raise ValueError("each target needs a nonempty string 'id'")
        if tid in seen_ids:
            raise ValueError("duplicate target id: " + tid)
        seen_ids.add(tid)
        samples = t.get("samples")
        if not isinstance(samples, list) or not samples:
            raise ValueError("target " + tid + " needs a nonempty 'samples' list")
        if not all(isinstance(s, bool) for s in samples):
            raise ValueError("target " + tid + " samples must all be booleans")
    return data


def evaluate(results: dict, ks) -> dict:
    """Compute pass@k per target and an exact unweighted mean per k.

    Targets with n < k are reported UNAVAILABLE_k_gt_n and excluded from
    that k's aggregate (targets_measured records the honest count).
    """
    ks = sorted({int(k) for k in ks})
    out_targets = []
    for t in results["targets"]:
        samples = t["samples"]
        n = len(samples)
        c = sum(1 for s in samples if s)
        entry = {"id": t["id"], "n": n, "c": c,
                 "recipe": t.get("recipe", []),
                 "pass_at_k": {}}
        for k in ks:
            if k > n:
                entry["pass_at_k"][str(k)] = {"status": "UNAVAILABLE_k_gt_n"}
                continue
            val = pass_at_k(n, c, k)
            entry["pass_at_k"][str(k)] = {
                "exact": [val.numerator, val.denominator],
                "decimal": float(val),
            }
        out_targets.append(entry)
    agg = {}
    for k in ks:
        vals = [Fraction(*e["pass_at_k"][str(k)]["exact"])
                for e in out_targets
                if e["pass_at_k"][str(k)].get("exact")]
        if vals:
            mean = sum(vals, Fraction(0)) / len(vals)
            agg[str(k)] = {"targets_measured": len(vals),
                           "mean_exact": [mean.numerator, mean.denominator],
                           "mean_decimal": float(mean)}
        else:
            agg[str(k)] = {"targets_measured": 0, "status": "UNAVAILABLE"}
    return {"ks": ks, "targets": out_targets, "aggregate": agg}


def _sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _latest_receipt_sha(receipts_dir: str):
    """sha256 of the most recently created receipt in the chain, or None."""
    best = None
    best_at = ""
    for name in sorted(os.listdir(receipts_dir)):
        if not name.endswith(".json") or name == "receipt-schema.v1.json":
            continue
        p = os.path.join(receipts_dir, name)
        try:
            with open(p, "r", encoding="utf-8") as f:
                r = json.load(f)
            at = r.get("created_at") or ""
        except Exception:
            continue
        if at >= best_at:
            best_at, best = at, p
    return _sha256_file(best) if best else None


def build_receipt(results_path: str, evaluation: dict, receipts_dir: str,
                  harness_path: str | None = None) -> dict:
    prior = _latest_receipt_sha(receipts_dir)
    harness_path = harness_path or os.path.abspath(__file__)
    receipt = {
        "schema": SCHEMA,
        "kind": "benchmark",
        "contract_id": CONTRACT_ID,
        "kernel_version": 1,
        "toolchain": {"python": platform.python_version(),
                      "implementation": platform.python_implementation()},
        "inputs_sha256": {
            "results": _sha256_file(results_path),
            "harness": _sha256_file(harness_path),
        },
        "fp_mode": "exact-integer-fraction-estimator",
        "backend": "python-stdlib",
        "result": evaluation,
        "tolerances": {"estimator": "exact (Fraction); no floating point in the estimator"},
        "assumptions": [
            "samples within a target are i.i.d. draws from one fixed generator + recipe configuration; the unbiased estimator is invalid under correlated or mixed-config samples",
            "recorded pass/fail booleans are ground truth produced upstream by the Rust differential rungs and their receipts; the harness does not re-verify target semantics",
            "recipe composition per target is metadata only in this rung; it does not alter the estimator",
            "a target with n < k is reported UNAVAILABLE_k_gt_n and excluded from that k's aggregate; never clamped, never imputed",
            "aggregate mean is exact and unweighted over measured targets",
            "inputs_sha256 hashes the raw results-file bytes as read",
        ],
        "prior_receipt": prior,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    return receipt


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="passatk.harness",
                                 description="Unbiased pass@k estimator over recorded target outcomes")
    ap.add_argument("--results", required=True, help="path to results JSON")
    ap.add_argument("--k", default="1,5,10", help="comma-separated k values (default 1,5,10)")
    ap.add_argument("--receipt-out", default=None, help="write an append-only receipt JSON to this path")
    ap.add_argument("--receipts-dir", default=None, help="receipts dir for the prior-receipt chain (default: repo receipts/)")
    ap.add_argument("--self-differential", action="store_true",
                    help="run the closed-form vs enumeration differential first; embed the witness in the receipt")
    args = ap.parse_args(argv)

    witness = None
    if args.self_differential:
        witness = run_self_differential(8)
        print("SELF_DIFFERENTIAL_OK " + json.dumps(witness))

    results = load_results(args.results)
    ks = [int(x) for x in args.k.split(",") if x.strip()]
    if not ks:
        print("no k values given", file=sys.stderr)
        return 2
    evaluation = evaluate(results, ks)
    if witness is not None:
        evaluation["differential_witness"] = witness
    print(json.dumps(evaluation, indent=2, default=str))

    if args.receipt_out:
        receipts_dir = args.receipts_dir or os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "..", "receipts")
        receipt = build_receipt(args.results, evaluation, os.path.abspath(receipts_dir))
        with open(args.receipt_out, "w", encoding="utf-8") as f:
            json.dump(receipt, f, indent=2, ensure_ascii=False)
            f.write("\n")
        print("RECEIPT_WRITTEN " + args.receipt_out + " prior=" + str(receipt["prior_receipt"])[:16])
    return 0


if __name__ == "__main__":
    sys.exit(main())
