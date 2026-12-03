#!/usr/bin/env python3
"""NumPy oracle for coffee_tmm_1d (re-homed from the device-staged postbench/02_numpy_oracle.py).

Plan source: docs/STUDY_coffee_corpus.md section 5 and docs/SPEC_EXTENSION_coffee.md.
A vectorized NumPy transfer-matrix implementation (batched 2x2 matrices over the
whole frequency grid; a different code path from coffee/solver.py and coffee/checker.py)
recomputes absorption for every example program and is compared with coffee/solver.py.
Any mismatch is a loud failure; the tolerance is never widened.

This is an independent *implementation* of the same documented model
(docs/COFFEE-SPEC.md): layer order front-to-back, rigid backing, structural
loss factor c* = c * sqrt(1 + i*eta), and alpha = 1 - |(Zs - Z0)/(Zs + Z0)|^2.
Agreement at 1e-12 is evidence that two codes of that model match, not
independent physics validation. A closed-form literature vector is out of
scope for this driver.

Frequency grid (bit-for-bit the same construction as coffee.solver.solve_band):
    df = (f_max - f_min) / (points - 1)
    f_i = f_min + i * df,  i = 0 .. points-1
Compare against the solver's reported frequencies as well as alpha.

Scope: coffee_tmm_1d only. The three staged-driver stages that need spec-extension code which
does not exist in this repo (coffee_tmm_oblique, coffee_multiband, coffee_jca_porous) are
recorded as NOT_RUN in the receipt; nothing is claimed for them.

Runs on GitHub Actions only. The device-side gates (LPBench heartbeat file) do not apply here.
No secrets, no network beyond pip install, no RNG.
"""

import argparse
import hashlib
import json
import platform
import struct
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

NUMPY_PIN = "2.2.6"
TOL_ALPHA = 1e-12  # alpha is in [0,1]; matches tests/differential TOL; absolute, never widened
FREQ_TOL_HZ = 1e-9
STAGES_NOT_RUN = ["coffee_tmm_oblique", "coffee_multiband", "coffee_jca_porous"]


def frequency_grid(f_min, f_max, points):
    """Same arithmetic as coffee.solver.solve_band (Python floats, then arrayed)."""
    if points < 2:
        raise ValueError("band points must be >= 2, got %r" % (points,))
    if not (np_isfinite_scalar(f_min) and np_isfinite_scalar(f_max)):
        raise ValueError("band limits must be finite, got f_min=%r f_max=%r" % (f_min, f_max))
    df = (f_max - f_min) / (points - 1)
    return [f_min + i * df for i in range(points)]


def np_isfinite_scalar(value):
    try:
        return value is not None and value == value and abs(value) != float("inf")
    except TypeError:
        return False


def numpy_alphas(np, canonical, program_name):
    """Vectorized transfer-matrix absorption over the program's whole band."""
    prog = canonical["programs"][program_name]
    medium = canonical["materials"][prog["medium"]]
    stack = canonical["stacks"][prog["stack"]]
    band = canonical["bands"][prog["band"]]
    if stack["backing"] != "rigid":
        raise ValueError("oracle supports rigid backing only")
    points = band["points"]
    freqs = frequency_grid(band["f_min_hz"], band["f_max_hz"], points)
    f = np.array(freqs, dtype=np.float64)
    z0 = medium["density"] * medium["sound_speed"]

    total = np.zeros((points, 2, 2), dtype=np.complex128)
    total[:, 0, 0] = 1.0
    total[:, 1, 1] = 1.0
    for layer_index, layer in enumerate(stack["layers"]):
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
        if not np.all(np.isfinite(mat)):
            bad = int(np.argmax(~np.isfinite(mat).reshape(points, -1).all(axis=1)))
            raise ValueError(
                "nonfinite transfer matrix at layer %d, frequency index %d (%s Hz)"
                % (layer_index, bad, f[bad])
            )
        total = np.matmul(total, mat)
        if not np.all(np.isfinite(total)):
            bad = int(np.argmax(~np.isfinite(total).reshape(points, -1).all(axis=1)))
            raise ValueError(
                "nonfinite accumulated transfer matrix after layer %d, frequency index %d (%s Hz)"
                % (layer_index, bad, f[bad])
            )
    denom = total[:, 1, 0]
    bad_denom = ~np.isfinite(denom) | (denom == 0)
    if np.any(bad_denom):
        idx = int(np.argmax(bad_denom))
        raise ValueError(
            "nonfinite or zero T21 at frequency index %d (%s Hz)" % (idx, f[idx])
        )
    zs = total[:, 0, 0] / denom
    if not np.all(np.isfinite(zs)):
        idx = int(np.argmax(~np.isfinite(zs)))
        raise ValueError("nonfinite surface impedance at frequency index %d (%s Hz)" % (idx, f[idx]))
    r = (zs - z0) / (zs + z0)
    if not np.all(np.isfinite(r)):
        idx = int(np.argmax(~np.isfinite(r)))
        raise ValueError("nonfinite reflection at frequency index %d (%s Hz)" % (idx, f[idx]))
    alpha = 1.0 - np.abs(r) ** 2
    if not np.all(np.isfinite(alpha)):
        idx = int(np.argmax(~np.isfinite(alpha)))
        raise ValueError("nonfinite alpha at frequency index %d (%s Hz)" % (idx, f[idx]))
    return f, alpha


def sha256_doubles(values):
    h = hashlib.sha256()
    for v in values:
        h.update(struct.pack(">d", float(v)))
    return h.hexdigest()


def finite_max_abs(np, values):
    """Return (max abs of finite values or None, all_finite flag). Never returns NaN."""
    arr = np.asarray(values, dtype=np.float64)
    if arr.size == 0:
        return None, False
    finite = np.isfinite(arr)
    if not np.any(finite):
        return None, False
    return float(np.max(np.abs(arr[finite]))), bool(np.all(finite))


def _lib_brief(block):
    if not isinstance(block, dict):
        return None
    return {k: block.get(k) for k in ("name", "version") if block.get(k) is not None}


def runtime_info(np):
    """Record toolchain facts. Omit absolute build paths from the receipt."""
    info = {
        "python_version": sys.version,
        "platform": platform.platform(),
        "machine": platform.machine(),
        "numpy_version": np.__version__,
    }
    try:
        cfg = getattr(np.__config__, "CONFIG", None) or {}
        compilers = cfg.get("Compilers") or {}
        deps = cfg.get("Build Dependencies") or {}
        brief = {}
        for name, block in compilers.items():
            if isinstance(block, dict) and block.get("name"):
                brief[name] = {k: block.get(k) for k in ("name", "version") if block.get(k) is not None}
        for name in ("blas", "lapack"):
            item = _lib_brief(deps.get(name))
            if item:
                brief[name] = item
        if brief:
            info["numpy_build"] = brief
    except Exception:  # noqa: BLE001
        pass
    return info


def write_receipt(path, receipt):
    path.write_text(json.dumps(receipt, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print(json.dumps(receipt, indent=2, allow_nan=False))


def base_receipt(np):
    return {
        "schema": "szl-verified-frontier/numpy-oracle-receipt:v1",
        "contract": "szl-verified-frontier/coffee_tmm_1d:v1",
        "numpy_pin": NUMPY_PIN,
        "numpy_version": np.__version__,
        "python_version": sys.version.split()[0],
        "runtime": runtime_info(np),
        "tol_alpha_abs": TOL_ALPHA,
        "frequency_tolerance_hz": FREQ_TOL_HZ,
        "grid_formula": "f_i = f_min + i * (f_max-f_min)/(points-1), same as coffee.solver.solve_band",
        "independence": (
            "independent implementation of the documented coffee_tmm_1d model; "
            "not independent physics validation"
        ),
        "no_rng": True,
        "when": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "stages_not_run": {s: "NOT_RUN: needs spec-extension code that is not in this repo" for s in STAGES_NOT_RUN},
        "programs": [],
    }


def compare_program(np, path, can, name, ref, f, alpha):
    ref_freq = np.array(ref["frequencies_hz"], dtype=np.float64)
    ref_alpha = np.array(ref["alphas"], dtype=np.float64)
    if len(ref_freq) != len(f) or len(ref_alpha) != len(alpha):
        return {
            "file": str(path.relative_to(ROOT)),
            "program": name,
            "points": int(len(f)),
            "status": "MISMATCH",
            "error": "length mismatch: oracle=%d/%d solver_freq=%d solver_alpha=%d"
            % (len(f), len(alpha), len(ref_freq), len(ref_alpha)),
            "all_finite": False,
            "max_abs_deviation": None,
            "max_abs_frequency_deviation_hz": None,
            "frequency_tolerance_hz": FREQ_TOL_HZ,
            "f_min_hz": float(f[0]) if len(f) else None,
            "f_max_hz": float(f[-1]) if len(f) else None,
            "band_membership_agrees": False,
        }
    dev = np.abs(alpha - ref_alpha)
    max_dev, alpha_finite = finite_max_abs(np, dev)
    freq_dev, freq_finite = finite_max_abs(np, f - ref_freq)
    if not np.all(np.isfinite(ref_alpha)) or not np.all(np.isfinite(ref_freq)):
        alpha_finite = False
    thr = ref["threshold"]
    ref_ok = []
    for a in ref["alphas"]:
        if not np_isfinite_scalar(a):
            raise ValueError("solver alpha is not finite")
        ref_ok.append(a >= thr)
    np_ok = [bool(x) for x in (alpha >= thr)]
    disagreements = [
        {"index": i, "solver_alpha": float(ref_alpha[i]), "oracle_alpha": float(alpha[i]), "threshold": float(thr)}
        for i, (a, b) in enumerate(zip(ref_ok, np_ok)) if a != b
    ]
    distances = np.abs(alpha - thr)
    finite_dist = distances[np.isfinite(distances)]
    min_distance_to_threshold = float(np.min(finite_dist)) if finite_dist.size else None
    ok = (
        alpha_finite
        and freq_finite
        and max_dev is not None
        and max_dev <= TOL_ALPHA
        and freq_dev is not None
        and freq_dev <= FREQ_TOL_HZ
        and ref_ok == np_ok
        and bool(np.all(np.isfinite(alpha)))
    )
    return {
        "file": str(path.relative_to(ROOT)),
        "fixture_sha256": None,  # filled by caller
        "program": name,
        "points": int(len(f)),
        "f_min_hz": float(f[0]),
        "f_max_hz": float(f[-1]),
        "max_abs_deviation": max_dev,
        "all_finite": bool(alpha_finite and freq_finite and np.all(np.isfinite(alpha))),
        "max_abs_frequency_deviation_hz": freq_dev,
        "frequency_tolerance_hz": FREQ_TOL_HZ,
        "min_abs_distance_to_threshold": min_distance_to_threshold,
        "band_membership_agrees": ref_ok == np_ok,
        "band_membership_disagreements": disagreements,
        "numpy_alpha_sha256": sha256_doubles(alpha),
        "numpy_alpha_sha256_note": "informational (platform libm may change last bits); not gated",
        "status": "MATCH" if ok else "MISMATCH",
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--examples", type=Path, default=ROOT / "examples")
    ap.add_argument("--out", type=Path, default=ROOT / "oracle-receipt.json")
    args = ap.parse_args()

    import numpy as np  # noqa: PLC0415 (import after path setup; pin checked first)
    receipt = base_receipt(np)
    try:
        if np.__version__ != NUMPY_PIN:
            receipt.update(status="PIN_FAIL", error="numpy %s != %s" % (np.__version__, NUMPY_PIN))
            write_receipt(args.out, receipt)
            return 1

        from coffee import canonical as canon, parser, solver, validate
        files = sorted(args.examples.glob("*.coffee"))
        status = "ORACLE_GREEN"
        if not files:
            receipt.update(status="ORACLE_RED", error="no example programs found")
            status = "ORACLE_RED"
        for path in files:
            try:
                src = path.read_text(encoding="utf-8")
                tree = parser.parse(src)
                validate.validate(tree)
                can = canon.canonical_form(tree)
                fixture = hashlib.sha256(src.encode("utf-8")).hexdigest()
                for name in sorted(can["programs"]):
                    try:
                        ref = solver.solve_band(can, name)
                        f, alpha = numpy_alphas(np, can, name)
                        entry = compare_program(np, path, can, name, ref, f, alpha)
                        entry["fixture_sha256"] = fixture
                        if entry["status"] != "MATCH":
                            status = "ORACLE_RED"
                        receipt["programs"].append(entry)
                    except Exception as exc:  # noqa: BLE001 (record, continue, fail closed)
                        status = "ORACLE_RED"
                        receipt["programs"].append({
                            "file": str(path.relative_to(ROOT)),
                            "fixture_sha256": fixture,
                            "program": name,
                            "status": "MISMATCH",
                            "error": "%s: %s" % (type(exc).__name__, exc),
                            "all_finite": False,
                            "max_abs_deviation": None,
                        })
            except Exception as exc:  # noqa: BLE001
                status = "ORACLE_RED"
                receipt["programs"].append({
                    "file": str(path.relative_to(ROOT)),
                    "status": "MISMATCH",
                    "error": "%s: %s" % (type(exc).__name__, exc),
                    "all_finite": False,
                    "max_abs_deviation": None,
                })
        receipt["status"] = status
        write_receipt(args.out, receipt)
        return 0 if status == "ORACLE_GREEN" else 1
    except Exception as exc:  # noqa: BLE001 (always try to emit a valid receipt)
        receipt.update(
            status="ORACLE_RED",
            error="%s: %s" % (type(exc).__name__, exc),
            traceback=traceback.format_exc().splitlines()[-8:],
        )
        try:
            write_receipt(args.out, receipt)
        except Exception as write_exc:  # noqa: BLE001
            sys.stderr.write("failed to write receipt: %s\n" % write_exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
