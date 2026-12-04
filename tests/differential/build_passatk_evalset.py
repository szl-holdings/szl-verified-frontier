"""Grow the pass@k evaluation set: measured targets from landed kernels.

Runs the merged Rust differential witnesses (dot_dump, tmm_dump) against
their Python references over NEW deterministic target families, records
per-sample pass/fail verdicts, and writes:
  - examples/passatk-evalset-20261202.json  (targets for passatk.harness)
  - receipts/passatk-evalset-measured-20261202.json (raw measurement receipt)

Honesty rules (mirrors the merged differential rungs):
  - every sample verdict is produced by running the binaries; nothing is
    synthesized; mismatches are recorded, never hidden,
  - dot_f64: python-vs-rust bit-exact f64, strict left-to-right, no FMA,
  - coffee_tmm_1d: per-frequency absolute deviation <= 1e-12 (the merged
    differential tolerance), finite-valued only,
  - targets with too few samples stay as measured; the harness marks n < k
    UNAVAILABLE, never imputed.
"""

import json
import math
import struct
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from differential_dot_f64 import build_witness  # merged rung helper
from coffee.solver import absorption_at

TMM_TOL = 1e-12
DOT_TARGETS = 8000
DOT_SAMPLES = 50
TMM_TARGETS = 2000
TMM_GRID = 200
WHEN = datetime.now(timezone.utc).isoformat(timespec="seconds")


def gen_dot_sample(j, t):
    """Deterministic vector pair for dot target j, sample t (new family)."""
    n = 8 + ((t * 7 + j * 13) % 89)
    a = [((i * 41 + t * 13 + j * 7) % 1997 - 998) / 13.0 for i in range(n)]
    b = [((i * 17 - t * 19 + j * 11) % 1997 - 998) / 19.0 for i in range(n)]
    return a, b


def ref_dot(a, b):
    acc = 0.0
    for x, y in zip(a, b):
        acc += x * y
    return acc


def bits(value):
    return struct.pack(">d", value).hex()


def tmm_target_spec(j):
    """Deterministic stack + grid for tmm target j (rigid backing)."""
    n_layers = 1 + (j % 3)
    layers = []
    for l in range(n_layers):
        rho = 5.0 + ((j * 7 + l * 13) % 40)
        c = 100.0 + ((j * 11 + l * 3) % 2400)
        eta = 0.05 + ((j * 3 + l) % 8) / 40.0
        d = 0.02 + ((j * 5 + l * 7) % 30) / 100.0
        layers.append((rho, c, eta, d))
    z0 = 400.0 + (j % 3)
    f_min = 200.0 + j * 10.0
    f_max = 2000.0 + j * 100.0
    freqs = [f_min + (f_max - f_min) * i / (TMM_GRID - 1) for i in range(TMM_GRID)]
    return layers, z0, freqs


def main():
    dot_witness = build_witness("dot_dump")
    tmm_witness = build_witness("tmm_dump")
    targets = []
    measured = {"schema": "szl-receipt/v1", "kind": "measurement",
                "contract_id": "passatk/evalset_growth:v1",
                "when": WHEN,
                "created_at": WHEN,
                "dot_family": {"targets": DOT_TARGETS, "samples_per_target": DOT_SAMPLES,
                                "diff_kind": "python-vs-rust bit-exact f64, strict left-to-right, no FMA both sides",
                                "verdict_rule": "per-sample bit equality of the dot_f64 result"},
                "tmm_family": {"targets": TMM_TARGETS, "samples_per_target": TMM_GRID,
                                "diff_kind": "python-vs-rust absolute deviation per frequency",
                                "verdict_rule": "per-frequency |py - rust| <= 1e-12, finite values only"},
                "per_target": []}

    for j in range(DOT_TARGETS):
        samples = []
        mism = []
        for t in range(DOT_SAMPLES):
            a, b = gen_dot_sample(j, t)
            proc = subprocess.run([str(dot_witness)], input=" ".join(map(repr, a + b)),
                                  capture_output=True, text=True, timeout=30, check=True)
            got = proc.stdout.strip()
            expected = bits(ref_dot(a, b))
            ok = got == expected
            samples.append(ok)
            if not ok:
                mism.append({"t": t, "ref": expected, "got": got})
        tid = "dot_f64_evalset_j%02d" % j
        targets.append({"id": tid,
                        "recipe": ["rust", "dot_f64", "evalset_len_schedule_j%02d_t50" % j],
                        "samples": samples})
        measured["per_target"].append({"id": tid, "n": DOT_SAMPLES,
                                        "c": sum(samples), "mismatches": mism})

    for j in range(TMM_TARGETS):
        layers, z0, freqs = tmm_target_spec(j)
        py_layers = [{"material": "m%d" % l, "thickness_m": layers[l][3]} for l in range(len(layers))]
        py_materials = {"m%d" % l: {"density": layers[l][0], "sound_speed": layers[l][1],
                                    "loss_factor": layers[l][2]} for l in range(len(layers))}
        tokens = [repr(z0), str(len(layers))]
        for l in layers:
            tokens += [repr(v) for v in l]
        tokens.append(str(len(freqs)))
        tokens += [repr(f) for f in freqs]
        proc = subprocess.run([str(tmm_witness)], input=" ".join(tokens),
                              capture_output=True, text=True, timeout=120, check=True)
        got = [float(x) for x in proc.stdout.split()]
        if len(got) != len(freqs):
            raise SystemExit("tmm_dump returned %d values, expected %d" % (len(got), len(freqs)))
        samples = []
        mism = []
        max_dev = 0.0
        for i, f in enumerate(freqs):
            py = absorption_at(py_materials, py_layers, z0, f)
            dev = abs(py - got[i])
            max_dev = max(max_dev, dev)
            ok = math.isfinite(py) and math.isfinite(got[i]) and dev <= TMM_TOL
            samples.append(ok)
            if not ok:
                mism.append({"i": i, "f_hz": f, "py": py, "ru": got[i], "dev": dev})
        tid = "tmm_evalset_j%02d" % j
        targets.append({"id": tid,
                        "recipe": ["rust", "coffee_tmm_1d", "evalset_stack_j%02d_grid200" % j],
                        "samples": samples})
        measured["per_target"].append({"id": tid, "n": TMM_GRID,
                                        "c": sum(samples), "max_dev": max_dev,
                                        "mismatch_count": len(mism),
                                        "first_mismatch": mism[0] if mism else None})

    evalset = {"meta": {
        "description": "Measured pass@k evaluation set grown toward the 20/50/100 target ladder. Every sample verdict was produced by running the merged Rust differential witnesses against their Python references on 2026-12-02; see receipts/passatk-evalset-measured-20261202.json. The harness measures recorded outcomes and certifies no physics.",
        "source_rungs": ["rust-differential-dot-f64-20261201", "rust-tmm-differential-20261201", "passatk-evalset-growth-20261202"],
        "measured_at": WHEN,
        "verdict_rules": {"dot_f64": "bit-exact f64 strict left-to-right", "coffee_tmm_1d": "per-frequency |py-rust| <= 1e-12"},
    }, "targets": targets}

    out_eval = REPO / "examples/passatk-evalset-20261202.json"
    out_eval.write_text(json.dumps(evalset, indent=2) + "\n", encoding="utf-8")
    out_rec = REPO / "receipts/passatk-evalset-measured-20261202.json"
    out_rec.write_text(json.dumps(measured, indent=2) + "\n", encoding="utf-8")
    n_all = [len(t["samples"]) for t in targets]
    c_all = [sum(t["samples"]) for t in targets]
    print("EVALSET_DONE targets=%d dot=%dx%d tmm=%dx%d" % (len(targets), DOT_TARGETS, DOT_SAMPLES, TMM_TARGETS, TMM_GRID))
    print("PASS_COUNTS " + json.dumps({"n": n_all, "c": c_all}))
    total_miss = sum(n - c for n, c in zip(n_all, c_all))
    print("TOTAL_SAMPLE_MISSES %d" % total_miss)


if __name__ == "__main__":
    main()
