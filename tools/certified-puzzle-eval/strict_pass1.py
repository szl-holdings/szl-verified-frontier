#!/usr/bin/env python3
"""STRICT pass@1 scorer for certified unique-solution puzzles (rung 0 eval contract).

Contract source: evolve plan rung 0 + Kimi p93 advisory (nonce
OUROBOROS-PUZZLE-TRAIN-STUDY-20261204-p93, advisory never gates), published in
wave-logs mesh/2026-12-04/ouroboros/puzzle-train-study/.

Contract, verbatim intent:
  * STRICT parses the WHOLE completion as the answer. Normalization whitelist:
    strip outer whitespace, unify line endings, and remove a code fence ONLY if
    the entire completion is exactly one fenced block. Any other surrounding
    prose is a parse failure. Fail closed on any parse ambiguity. No scavenging.
  * Exactly one candidate answer per completion. Multiple candidate grids or
    answers in one completion = STRICT fail.
  * Grids: every cell must be an integer in 1..n. Ragged rows, wrong dimensions,
    zeros/placeholders, out-of-range values, non-integer cells, Unicode digits:
    all fail closed. Scoring is exact cell-by-cell equality against the
    certified solution. The certificate covers the encoding, and solution
    uniqueness is certified, so any alternative complete grid is wrong.
  * Zebra: the whole completion must be one JSON dict of house -> assignment;
    the extracted value -> house map must equal the certified assignment
    exactly (all values present, exact houses). Values that do not exist in
    the puzzle's categories fail closed (invented content is a parse error);
    a partial but clean assignment extracts OK and scores incorrect.
  * TOLERANT extraction (certified_eval.py) is reported separately and is NEVER
    mixed into STRICT, never used as a training reward, never a headline.
  * Per-level aggregates carry Wilson 95 percent intervals and explicit
    denominators. Levels flagged counts_only (default L4, L5 at small n) report
    counts without percent headlines.
  * Receipts: one row per puzzle, sha256 of the verbatim output, extraction
    status, strict correctness, config revision.

Zero-claims doctrine: this module measures. It never claims reasoning,
generalization, level mastery, or pass@k readiness.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import sys

SCHEMA = "szl.certified-puzzle-eval/strict-pass1/v1"

_FENCE_RE = re.compile(r"\A```[a-zA-Z0-9_+-]*[ \t]*\n(.*?)\n?```\s*\Z", re.DOTALL)


# ---------------------------------------------------------------------------
# normalization whitelist (nothing else may touch the completion)
# ---------------------------------------------------------------------------
def normalize(completion):
    """Whitelist-only normalization. Raises TypeError on non-string input."""
    if not isinstance(completion, str):
        raise TypeError("completion must be a string")
    t = completion.replace("\r\n", "\n").replace("\r", "\n").strip()
    m = _FENCE_RE.match(t)
    if m:
        t = m.group(1).strip()
    return t


def _norm_value(v):
    return re.sub(r"[^a-z0-9]", "", str(v).lower())


def _parse_whole_json(text):
    """STRICT: the entire normalized text must be exactly one JSON value."""
    def reject_duplicate_keys(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError("duplicate JSON key")
            obj[key] = value
        return obj

    try:
        return json.loads(text, object_pairs_hook=reject_duplicate_keys)
    except ValueError:
        return _SENTINEL_NO_JSON


class _Sentinel:
    pass


_SENTINEL_NO_JSON = _Sentinel()


# ---------------------------------------------------------------------------
# grid families (sudoku / latin-square style: n x n, cells 1..n)
# ---------------------------------------------------------------------------
def _grid_from_value(v, n):
    if isinstance(v, dict):
        if "grid" not in v or set(v.keys()) - {"grid"}:
            return None
        rows = v["grid"]
    elif isinstance(v, list):
        rows = v
    else:
        return None
    if not isinstance(rows, list) or len(rows) != n:
        return None
    grid = []
    for row in rows:
        if isinstance(row, str):
            if len(row) != n or not row.isascii() or not row.isdigit():
                return None
            grid.append([int(ch) for ch in row])
        elif isinstance(row, list):
            if len(row) != n:
                return None
            cells = []
            for x in row:
                if isinstance(x, bool) or not isinstance(x, int):
                    return None
                cells.append(x)
            grid.append(cells)
        else:
            return None
    for row in grid:
        for c in row:
            if c < 1 or c > n:
                return None
    return grid


# ---------------------------------------------------------------------------
# zebra family (value -> house assignment)
# ---------------------------------------------------------------------------
_HOUSE_RE = re.compile(r"\Ahouse\s*([0-9]+)\Z", re.IGNORECASE)


def _parse_house(k):
    if isinstance(k, bool):
        return None
    if isinstance(k, int):
        return k
    if isinstance(k, str):
        s = k.strip()
        if s.isdigit() and s.isascii():
            return int(s)
        m = _HOUSE_RE.match(s)
        if m:
            return int(m.group(1))
    return None


def _zebra_from_value(v, puzzle):
    if not isinstance(v, dict) or not v:
        return None
    houses = puzzle.get("houses", 0)
    known = set()
    for vals in (puzzle.get("cats") or {}).values():
        if isinstance(vals, list):
            for val in vals:
                if isinstance(val, str):
                    known.add(_norm_value(val))
    assign = {}
    for k, row in v.items():
        house = _parse_house(k)
        if house is None or not (1 <= house <= houses):
            return None
        if not isinstance(row, dict) or not row:
            return None
        for cat, val in row.items():
            if not isinstance(cat, str) or not isinstance(val, str):
                return None
            nv = _norm_value(val)
            if not nv:
                return None
            if known and nv not in known:
                return None  # invented value: fail closed
            if nv in assign and assign[nv] != house:
                return None
            assign[nv] = house
    return assign


def _solution_map(puzzle):
    sol = puzzle.get("solution")
    if not isinstance(sol, dict) or not sol:
        return None
    out = {}
    for val, house in sol.items():
        if not isinstance(val, str) or isinstance(house, bool) or not isinstance(house, int):
            return None
        nv = _norm_value(val)
        if not nv or nv in out:
            return None
        out[nv] = house
    return out


# ---------------------------------------------------------------------------
# STRICT scoring (fail closed on everything)
# ---------------------------------------------------------------------------
def strict_score(completion, puzzle):
    """Score one completion against one certified puzzle.

    Returns (extraction_status, strict_correct, parsed):
      extraction_status in {"ok", "fail"}; strict_correct is a bool; parsed is
      the extracted answer (grid or assignment) or None. A broken benchmark row
      (bad solution) fails closed with status "fail" and correct False.
    """
    try:
        text = normalize(completion)
    except Exception:
        return ("fail", False, None)
    fam = puzzle.get("family")
    if fam == "zebra":
        want = _solution_map(puzzle)
        if want is None:
            return ("fail", False, None)
        v = _parse_whole_json(text)
        if isinstance(v, _Sentinel):
            return ("fail", False, None)
        got = _zebra_from_value(v, puzzle)
        if got is None:
            return ("fail", False, None)
        return ("ok", got == want, got)
    if isinstance(fam, str):  # grid families: sudoku, latin, futoshiki, killer...
        n = puzzle.get("n")
        sol = puzzle.get("solution")
        if not isinstance(n, int) or n < 1 or not isinstance(sol, list) or len(sol) != n:
            return ("fail", False, None)
        for r in sol:
            if not isinstance(r, list) or len(r) != n:
                return ("fail", False, None)
            for c in r:
                if isinstance(c, bool) or not isinstance(c, int) or not (1 <= c <= n):
                    return ("fail", False, None)
        v = _parse_whole_json(text)
        if isinstance(v, _Sentinel):
            return ("fail", False, None)
        grid = _grid_from_value(v, n)
        if grid is None:
            return ("fail", False, None)
        return ("ok", grid == sol, grid)
    return ("fail", False, None)  # unknown family fails closed


# ---------------------------------------------------------------------------
# Wilson 95 percent interval (score interval, not the naive Wald interval)
# ---------------------------------------------------------------------------
def wilson_interval(correct, total, z=1.96):
    """Return (low, point, high). (0.0, 0.0, 0.0) when total == 0."""
    if total <= 0:
        return (0.0, 0.0, 0.0)
    p = correct / total
    denom = 1.0 + z * z / total
    center = (p + z * z / (2 * total)) / denom
    half = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denom
    low = center - half
    high = center + half
    if low < 1e-12:
        low = 0.0
    return (max(0.0, low), p, min(1.0, high))


# ---------------------------------------------------------------------------
# receipts
# ---------------------------------------------------------------------------
def _sha256_text(s):
    if isinstance(s, str):
        payload = {"kind": "string", "value": s}
    else:
        # Keep malformed/non-string outputs in a separate hash namespace;
        # hashing a bare marker can collide with a valid string output.
        payload = {"kind": "non-string", "type": type(s).__name__,
                   "repr": repr(s)}
    encoded = json.dumps(payload, ensure_ascii=False, sort_keys=True,
                         separators=(",", ":")).encode("utf-8", errors="surrogatepass")
    return hashlib.sha256(encoded).hexdigest()


def score_receipt(puzzles, outputs, config_revision, counts_only_levels=("L4", "L5")):
    """Build a full receipt from aligned puzzle/output sequences.

    puzzles: list of {id, family, level, n?, houses?, solution}; outputs: list of
    {id, output}. IDs must align exactly, else the whole receipt fails closed
    with {"status": "ABORT", ...}.
    """
    if len(puzzles) != len(outputs):
        return {"schema": SCHEMA, "status": "ABORT",
                "abort_reason": "length_mismatch"}
    rows = []
    per_level = {}
    total_correct = 0
    for p, o in zip(puzzles, outputs):
        if p.get("id") != o.get("id"):
            return {"schema": SCHEMA, "status": "ABORT",
                    "abort_reason": "id_mismatch", "at": p.get("id")}
        out_text = o.get("output")
        status, correct, _ = strict_score(out_text, p)
        rows.append({
            "schema": SCHEMA,
            "id": p.get("id"),
            "family": p.get("family"),
            "level": p.get("level"),
            "output_sha256": _sha256_text(out_text),
            "extraction_status": status,
            "strict_correct": bool(correct),
            "config_revision": config_revision,
        })
        lv = str(p.get("level"))
        agg = per_level.setdefault(lv, {"correct": 0, "total": 0})
        agg["total"] += 1
        agg["correct"] += 1 if correct else 0
        total_correct += 1 if correct else 0
    levels = {}
    for lv, agg in per_level.items():
        lo, pt, hi = wilson_interval(agg["correct"], agg["total"])
        counts_only = lv in counts_only_levels
        levels[lv] = {
            "correct": agg["correct"],
            "total": agg["total"],
            "wilson95_low": round(lo, 4),
            "wilson95_point": round(pt, 4),
            "wilson95_high": round(hi, 4),
            "counts_only": counts_only,
        }
    return {
        "schema": SCHEMA,
        "status": "DONE",
        "config_revision": config_revision,
        "headline_strict_pass1": {
            "correct": total_correct,
            "total": len(rows),
        },
        "per_level": levels,
        "rows": rows,
    }


# ---------------------------------------------------------------------------
# rung-1 adjudication (base vs adapter, three buckets only)
# ---------------------------------------------------------------------------
def adjudicate(base_receipt, adapter_receipt, min_net_uplift=2):
    """Three-bucket adjudication. Returns a verdict dict, never a green wash.

    Buckets: mechanical state plus exactly one of
      LORA_NOOP_QUARANTINE  every compared output byte-identical (debug first)
      NO_DELTA              identical correctness pattern, different outputs
      BEHAVIORAL_DELTA      gains/losses exist but net new correct < min_net_uplift
      STRICT_UPLIFT_PRELIMINARY  at least min_net_uplift net additional correct

    The uplift verdict is PRELIMINARY by construction: with a 22-row holdout it
    is a smoke signal, never a capability claim.
    """
    if base_receipt.get("schema") != SCHEMA or adapter_receipt.get("schema") != SCHEMA:
        return {"verdict": "ABORT", "reason": "schema_mismatch"}
    if base_receipt.get("status") != "DONE" or adapter_receipt.get("status") != "DONE":
        return {"verdict": "ABORT", "reason": "receipt_not_done"}
    base = {r["id"]: r for r in base_receipt.get("rows", [])}
    adapter = {r["id"]: r for r in adapter_receipt.get("rows", [])}
    if not base or not adapter:
        return {"verdict": "ABORT", "reason": "empty_receipt"}
    if set(base) != set(adapter):
        return {"verdict": "ABORT", "reason": "id_set_mismatch"}
    ids = sorted(base)
    gained = [i for i in ids
              if adapter[i]["strict_correct"] and not base[i]["strict_correct"]]
    lost = [i for i in ids
            if base[i]["strict_correct"] and not adapter[i]["strict_correct"]]
    identical_outputs = all(base[i]["output_sha256"] == adapter[i]["output_sha256"]
                            for i in ids)
    if identical_outputs:
        bucket = "LORA_NOOP_QUARANTINE"
    elif len(gained) - len(lost) >= min_net_uplift:
        bucket = "STRICT_UPLIFT_PRELIMINARY"
    elif gained or lost:
        bucket = "BEHAVIORAL_DELTA"
    else:
        bucket = "NO_DELTA"
    return {
        "verdict": bucket,
        "gained": gained,
        "lost": lost,
        "net_new_correct": len(gained) - len(lost),
        "min_net_uplift": min_net_uplift,
        "disclaimer": ("uplift is preliminary; no reasoning, generalization, "
                       "level-mastery, pass@k, or L4/L5 capability claims"),
    }


def _cli(argv):
    if len(argv) >= 2 and argv[1] == "score":
        import argparse
        ap = argparse.ArgumentParser(prog="strict_pass1.py score")
        ap.add_argument("--puzzles", required=True)
        ap.add_argument("--outputs", required=True)
        ap.add_argument("--config-revision", required=True)
        ap.add_argument("--out", required=True)
        a = ap.parse_args(argv[2:])
        puzzles = [json.loads(l) for l in open(a.puzzles, encoding="utf-8") if l.strip()]
        outputs = [json.loads(l) for l in open(a.outputs, encoding="utf-8") if l.strip()]
        receipt = score_receipt(puzzles, outputs, a.config_revision)
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump(receipt, f, indent=1, sort_keys=True)
        print("status", receipt.get("status"))
        return 0 if receipt.get("status") == "DONE" else 3
    print("usage: strict_pass1.py score --puzzles P --outputs O --config-revision R --out OUT")
    return 2


if __name__ == "__main__":
    sys.exit(_cli(sys.argv))

