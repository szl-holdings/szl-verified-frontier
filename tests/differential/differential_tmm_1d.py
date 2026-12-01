"""Replay the rigid absorber fixture against Python's canonical solve_band path.

The contract covers this 361-point grid and its stated model assumptions.
Absolute error is the acceptance measure. Bit matches are reported separately.
"""

import argparse
import json
import math
from pathlib import Path
import struct
import subprocess
import sys
import time

from differential_dot_f64 import build_witness

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from coffee.canonical import canonical_form
from coffee.parser import parse
from coffee.solver import solve_band

TOL = 1e-12
PROGRAM = "broadband_absorber"
FIXTURE = ROOT / "examples/multilayer_absorber.coffee"
GRID = tuple(range(200, 2001, 5))
BAND_START = 690
THRESHOLD = 0.90


def compare(frequencies, reference, measured, threshold):
    if tuple(frequencies) != GRID or len(reference) != len(GRID) or len(measured) != len(GRID):
        raise ValueError("expected matching arrays at 200?2000 Hz in 5 Hz steps")
    if threshold != THRESHOLD:
        raise ValueError("fixture threshold changed")

    max_deviation = 0.0
    bit_exact = 0
    failures = []
    for index, (expected, actual) in enumerate(zip(reference, measured)):
        if not math.isfinite(expected) or not math.isfinite(actual):
            raise ValueError(f"non-finite absorption at {GRID[index]} Hz")
        deviation = abs(expected - actual)
        if not math.isfinite(deviation):
            raise ValueError(f"non-finite deviation at {GRID[index]} Hz")
        max_deviation = max(max_deviation, deviation)
        bit_exact += struct.pack(">d", expected) == struct.pack(">d", actual)
        if deviation > TOL:
            failures.append({"i": index, "f_hz": GRID[index], "py": expected, "ru": actual, "dev": deviation})

    band_start = GRID.index(BAND_START)
    py_band_ok = all(value >= THRESHOLD for value in reference[band_start:])
    ru_band_ok = all(value >= THRESHOLD for value in measured[band_start:])
    return {
        "points": len(GRID), "f_min_hz": GRID[0], "f_max_hz": GRID[-1],
        "certified_band_points": len(GRID) - band_start,
        "max_abs_deviation": max_deviation, "bit_exact_points": bit_exact,
        "tol_fails": len(failures), "first_fail": failures[0] if failures else None,
        "py_certified_band_ok": py_band_ok, "ru_certified_band_ok": ru_band_ok,
        "status": "DIFF_GREEN" if not failures and py_band_ok and ru_band_ok else "DIFF_FAIL",
    }


def run():
    canonical = canonical_form(parse(FIXTURE.read_text(encoding="utf-8")))
    solution = solve_band(canonical, PROGRAM)
    stack = canonical["stacks"][canonical["programs"][PROGRAM]["stack"]]
    if stack["backing"] != "rigid":
        raise ValueError("the differential fixture requires rigid backing")

    tokens = [repr(solution["Z0"]), str(len(stack["layers"]))]
    for layer in stack["layers"]:
        material = canonical["materials"][layer["material"]]
        tokens.extend(map(repr, (material["density"], material["sound_speed"],
                                 material["loss_factor"], layer["thickness_m"])))
    frequencies = solution["frequencies_hz"]
    tokens.extend([str(len(frequencies)), *map(repr, frequencies)])
    child = subprocess.run(
        [build_witness("tmm_dump")], input=" ".join(tokens),
        text=True, capture_output=True, check=True, timeout=120,
    )
    measured = [float(value) for value in child.stdout.split()]
    return compare(frequencies, solution["alphas"], measured, solution["threshold"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipt", type=Path, default=Path(__file__).with_name("diff_tmm_receipt.json"))
    output = parser.parse_args().receipt
    receipt = {
        "contract": "szl-verified-frontier/coffee_tmm_1d:v1",
        "diff_kind": "python-certificate-path vs rust kernel, WithinAbs tolerance, bit-exact as forensic only",
        "tol": TOL, "program": PROGRAM,
        "when": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    try:
        receipt.update(run())
    except (ValueError, OSError, RuntimeError, subprocess.SubprocessError, ArithmeticError) as error:
        receipt.update(status="DIFF_FAIL", error=str(error))
    output.write_text(json.dumps(receipt, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps(receipt, allow_nan=False))
    return 0 if receipt["status"] == "DIFF_GREEN" else 1


if __name__ == "__main__":
    sys.exit(main())
