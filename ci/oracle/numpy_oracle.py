#!/usr/bin/env python3
"""NumPy oracle for coffee_tmm_1d (re-homed from the device-staged postbench/02_numpy_oracle.py).

Plan source: docs/STUDY_coffee_corpus.md section 5 and docs/SPEC_EXTENSION_coffee.md.
An independent, vectorized NumPy implementation (batched 2x2 transfer matrices over the
whole frequency grid; a different code path from coffee/solver.py and coffee/checker.py)
recomputes absorption for every example program and is compared with coffee/solver.py.
Any mismatch is a loud failure; the tolerance is never widened.

Scope: coffee_tmm_1d only. The three staged-driver stages that need spec-extension code which
does not exist in this repo (coffee_tmm_oblique, coffee_multiband, coffee_jca_porous) are
recorded as NOT_RUN in the receipt; nothing is claimed for them.

Runs on GitHub Actions only. The device-side gates (LPBench heartbeat file) do not apply here.
No secrets, no network beyond pip install, no RNG.
"""

import argparse
import hashlib
import json
import struct
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

NUMPY_PIN = "2.2.6"
TOL_ALPHA = 1e-12  # alpha is in [0,1]; matches tests/differential TOL; absolute, never widened
STAGES_NOT_RUN = ["coffee_tmm_oblique", "coffee_multiband", "coffee_jca_porous"]


def numpy_alphas(np, canonical, program_name):
    """Vectorized transfer-matrix absorption over the program's whole band."""
    prog = canonical["programs"][program_name]
    medium = canonical["materials"][prog["medium"]]
    stack = canonical["stacks"][prog["stack"]]
    band = canonical["bands"][prog["band"]]
    if stack["backing"] != "rigid":
        raise ValueError("oracle supports rigid backing only")
    points = band["points"]
    f = band["f_min_hz"] + np.arange(points, dtype=np.float64) * (
        (band["f_max_hz"] - band["f_min_hz"]) / (points - 1))
    z0 = medium["density"] * medium["sound_speed"]

    total = np.zeros((points, 2, 2), dtype=np.complex128)
    total[:, 0, 0] = 1.0
    total[:, 1, 1] = 1.0
    for layer in stack["layers"]:
        m = canonical["materials"][layer["material"]]
        c = np.complex128(m["sound_speed"])
        if m["loss_factor"] != 0.0:
            c = c * np.sqrt(1.0 + 1j * m["loss_factor"])
        zc = m["density"] * c
        kd = (2.0 * np.pi * f / c) * layer["thickness_m"]
        cs, sn = np.cos(kd), np.sin(kd)
        mat = np.empty((points, 2, 2), dtype=np.complex128)
        mat[:, 0, 0] = cs
        mat[:, 0, 1] = 1j * zc * sn
        mat[:, 1, 0] = 1j * sn / zc
        mat[:, 1, 1] = cs
        total = np.matmul(total, mat)
    zs = total[:, 0, 0] / total[:, 1, 0]
    r = (zs - z0) / (zs + z0)
    return f, 1.0 - np.abs(r) ** 2


def sha256_doubles(values):
    h = hashlib.sha256()
    for v in values:
        h.update(struct.pack(">d", float(v)))
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--examples", type=Path, default=ROOT / "examples")
    ap.add_argument("--out", type=Path, default=ROOT / "oracle-receipt.json")
    args = ap.parse_args()

    import numpy as np  # noqa: PLC0415 (import after path setup; pin checked first)
    receipt = {
        "schema": "szl-verified-frontier/numpy-oracle-receipt:v1",
        "contract": "szl-verified-frontier/coffee_tmm_1d:v1",
        "numpy_pin": NUMPY_PIN, "numpy_version": np.__version__,
        "python_version": sys.version.split()[0],
        "tol_alpha_abs": TOL_ALPHA, "no_rng": True,
        "when": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "stages_not_run": {s: "NOT_RUN: needs spec-extension code that is not in this repo" for s in STAGES_NOT_RUN},
        "programs": [],
    }
    status = "ORACLE_GREEN"
    if np.__version__ != NUMPY_PIN:
        receipt.update(status="PIN_FAIL", error="numpy %s != %s" % (np.__version__, NUMPY_PIN))
        args.out.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(receipt))
        return 1

    from coffee import canonical as canon, parser, solver, validate
    files = sorted(args.examples.glob("*.coffee"))
    if not files:
        receipt.update(status="ORACLE_RED", error="no example programs found")
        status = "ORACLE_RED"
    for path in files:
        src = path.read_text(encoding="utf-8")
        tree = parser.parse(src)
        validate.validate(tree)
        can = canon.canonical_form(tree)
        for name in sorted(can["programs"]):
            ref = solver.solve_band(can, name)
            f, alpha = numpy_alphas(np, can, name)
            dev = np.abs(alpha - np.array(ref["alphas"]))
            freq_dev = float(np.max(np.abs(f - np.array(ref["frequencies_hz"]))))
            thr = ref["threshold"]
            ref_ok = [a >= thr for a in ref["alphas"]]
            np_ok = [bool(x) for x in (alpha >= thr)]
            ok = bool(np.all(dev <= TOL_ALPHA)) and ref_ok == np_ok and freq_dev <= 1e-9 \
                and bool(np.all(np.isfinite(alpha)))
            if not ok:
                status = "ORACLE_RED"
            receipt["programs"].append({
                "file": str(path.relative_to(ROOT)),
                "fixture_sha256": hashlib.sha256(src.encode("utf-8")).hexdigest(),
                "program": name, "points": int(len(f)),
                "max_abs_deviation": float(np.max(dev)),
                "band_membership_agrees": ref_ok == np_ok,
                "numpy_alpha_sha256": sha256_doubles(alpha),
                "numpy_alpha_sha256_note": "informational (platform libm may change last bits); not gated",
                "status": "MATCH" if ok else "MISMATCH",
            })
    receipt["status"] = status
    args.out.write_text(json.dumps(receipt, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps(receipt, indent=2))
    return 0 if status == "ORACLE_GREEN" else 1


if __name__ == "__main__":
    sys.exit(main())
