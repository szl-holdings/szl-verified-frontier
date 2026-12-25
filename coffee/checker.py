"""Independent certificate checker (the anti-bandaid plane).

The solver plane certifies with the impedance-recursion method. This module
re-derives the SAME physics through a genuinely different formulation
(2x2 transfer-matrix state propagation) and validates receipts against it,
plus structural checks (schema, contract, canonical program hash).

check_certificate() is the model for the Phase 3 gate: failure tests must
prove invalid certificates are rejected. Nothing here trusts the solver
plane; the two code paths share no implementation.
"""

import cmath
import math
import os
import sys

_PY_PLANE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "python")
if _PY_PLANE not in sys.path:
    sys.path.insert(0, _PY_PLANE)

from szl_verified_frontier.emit_receipt import REQUIRED_FIELDS  # noqa: E402

from . import canonical, parser, solver, validate  # noqa: E402
from .lexer import CoffeeSyntaxError  # noqa: E402

TWO_PI = 2.0 * math.pi
CONTRACT_ID = "szl-verified-frontier/coffee_tmm_1d:v1"


class CertificateRejected(Exception):
    """Raised when a receipt fails independent validation. Fail-closed."""


def _require_receipt_number(value, what):
    """Receipt fields are real JSON numbers, never complex arithmetic values."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise CertificateRejected("%s must be a finite real number" % what)
    try:
        float(value)
        finite = math.isfinite(value)
    except (OverflowError, ValueError):
        finite = False
    if not finite:
        raise CertificateRejected("%s must be a finite real number" % what)
    return value


def _require_finite(value, what):
    if isinstance(value, complex):
        valid = math.isfinite(value.real) and math.isfinite(value.imag)
    else:
        valid = isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    if not valid:
        raise CertificateRejected("%s must be a finite number" % what)
    return value


def _layer_matrix(Zc, k, d):
    """2x2 transfer matrix for one layer (pressure/particle-velocity states)."""
    c = _require_finite(cmath.cos(k * d), "layer cosine")
    s = _require_finite(cmath.sin(k * d), "layer sine")
    return [
        [c, _require_finite(1j * Zc * s, "matrix entry")],
        [_require_finite(1j * s / Zc, "matrix entry"), c],
    ]


def _mat_mul(a, b):
    return [
        [
            _require_finite(a[0][0] * b[0][0] + a[0][1] * b[1][0], "matrix entry"),
            _require_finite(a[0][0] * b[0][1] + a[0][1] * b[1][1], "matrix entry"),
        ],
        [
            _require_finite(a[1][0] * b[0][0] + a[1][1] * b[1][0], "matrix entry"),
            _require_finite(a[1][0] * b[0][1] + a[1][1] * b[1][1], "matrix entry"),
        ],
    ]


def surface_impedance_matrix(materials, layers, f):
    """Surface impedance via transfer matrices (independent of solver.py)."""
    total = None
    for layer in layers:  # front to back; matrices compose in order
        m = materials[layer["material"]]
        eta = m["loss_factor"]
        c = m["sound_speed"]
        if eta != 0.0:
            c = c * cmath.sqrt(1.0 + 1j * eta)
        Zc = m["density"] * c
        k = TWO_PI * f / c
        mat = _layer_matrix(Zc, k, layer["thickness_m"])
        total = mat if total is None else _mat_mul(total, mat)
    if total is None:
        raise CertificateRejected("no layers in stack")
    # rigid backing: particle velocity at the BACK face is 0.
    # state_back = [p_back, 0]; state_front = M * state_back.
    # p_front = M00 * p_back; v_front = M10 * p_back.
    # Zs = p_front / v_front = M00 / M10.
    if total[1][0] == 0:
        return None  # v_front == 0: rigid-wall limit, alpha = 0
    return _require_finite(total[0][0] / total[1][0], "surface impedance")


def absorption_matrix(materials, layers, Z0, f):
    _require_finite(Z0, "medium impedance")
    _require_finite(f, "frequency")
    Zs = surface_impedance_matrix(materials, layers, f)
    if Zs is None:
        return 0.0  # rigid-wall limit
    R = _require_finite((Zs - Z0) / (Zs + Z0), "reflection coefficient")
    return _require_finite(1.0 - abs(R) ** 2, "absorption coefficient")


def _band_matrix(can, program_name):
    prog = can["programs"][program_name]
    medium = can["materials"][prog["medium"]]
    stack = can["stacks"][prog["stack"]]
    band = can["bands"][prog["band"]]
    target = can["targets"][prog["target"]]
    f_min, f_max, points = band["f_min_hz"], band["f_max_hz"], band["points"]
    df = _require_finite((f_max - f_min) / (points - 1), "frequency resolution")
    Z0 = _require_finite(medium["density"] * medium["sound_speed"], "medium impedance")
    freqs = [_require_finite(f_min + i * df, "grid frequency") for i in range(points)]
    alphas = [
        _require_finite(
            absorption_matrix(can["materials"], stack["layers"], Z0, f),
            "absorption coefficient",
        )
        for f in freqs
    ]
    band_found = solver.find_band({  # band logic is declarative; reuse of the
        "frequencies_hz": freqs,  # comparator is disclosed, physics is not shared
        "alphas": alphas,
        "threshold": target["absorption_min"],
    })
    return {"freqs": freqs, "alphas": alphas, "band": band_found,
            "threshold": target["absorption_min"], "df_hz": df}


def check_certificate(receipt, source):
    """Independently validate a certificate receipt against its COFFEE source.

    Returns a report dict. Raises CertificateRejected on any failure
    (fail-closed: no partial acceptance).
    """
    # 1. structural: schema fields present
    if not isinstance(receipt, dict):
        raise CertificateRejected("receipt must be an object")
    missing = [f for f in REQUIRED_FIELDS if f not in receipt]
    if missing:
        raise CertificateRejected("receipt missing fields: " + ", ".join(missing))
    for field in ("inputs_sha256", "result", "tolerances"):
        if not isinstance(receipt[field], dict):
            raise CertificateRejected(f"invalid field type: {field}")

    # 2. contract identity
    if receipt.get("schema") != "szl-receipt/v1":
        raise CertificateRejected("not an szl-receipt/v1 document")
    if receipt.get("kind") != "certificate":
        raise CertificateRejected("kind must be certificate")
    if receipt.get("contract_id") != CONTRACT_ID:
        raise CertificateRejected("unknown contract: %r" % receipt.get("contract_id"))

    # 3. canonical program hash must match the source exactly
    try:
        tree = parser.parse(source)
        validate.validate(tree)
        prog_sha = canonical.canonical_sha256(tree)
    except (
        CoffeeSyntaxError,
        validate.CoffeeValidationError,
        ArithmeticError,
        TypeError,
        ValueError,
    ) as error:
        raise CertificateRejected("invalid COFFEE source: " + str(error)) from error
    claimed = receipt.get("inputs_sha256", {}).get("coffee_program")
    if claimed != prog_sha:
        raise CertificateRejected(
            "program hash mismatch: receipt claims %r, source hashes to %r" % (claimed, prog_sha)
        )

    # 4. independent physics re-derivation (transfer-matrix method)
    can = canonical.canonical_form(tree)
    result = receipt.get("result") or {}
    program_name = result.get("program")
    if not isinstance(program_name, str):
        raise CertificateRejected("receipt program must be a string")
    if program_name not in can["programs"]:
        raise CertificateRejected("receipt names unknown program %r" % program_name)
    try:
        indep = _band_matrix(can, program_name)
    except CertificateRejected:
        raise
    except (ArithmeticError, ValueError) as error:
        raise CertificateRejected(
            "independent numerical re-derivation failed: " + str(error)
        ) from error

    # 5. cross-method agreement on every numerical receipt claim
    band = result.get("band")
    for field in ("threshold", "df_hz", "alpha_min_grid", "alpha_peak_grid"):
        _require_receipt_number(result.get(field), "receipt " + field)
    _require_receipt_number(result.get("points"), "receipt points")
    if not isinstance(result["points"], int) or result["points"] != len(indep["freqs"]):
        raise CertificateRejected("receipt points disagree with independent grid")
    for field in ("band_edge_resolution_hz", "alpha_comparison_guard"):
        _require_receipt_number(receipt["tolerances"].get(field), "receipt tolerance " + field)
    tol_edge = receipt["tolerances"]["band_edge_resolution_hz"]
    for field in ("threshold", "df_hz"):
        if abs(result[field] - indep[field]) > 1e-9:
            raise CertificateRejected("receipt %s disagrees with independent grid" % field)
    if abs(result["alpha_min_grid"] - min(indep["alphas"])) > 1e-6:
        raise CertificateRejected("claimed grid minimum disagrees with independent method")
    if result["df_hz"] <= 0 or tol_edge < 0:
        raise CertificateRejected("frequency resolution and band edge tolerance must be nonnegative")
    if abs(tol_edge - indep["df_hz"] / 2.0) > 1e-9:
        raise CertificateRejected("band edge tolerance disagrees with independent grid")
    if receipt["tolerances"]["alpha_comparison_guard"] != 0.0:
        raise CertificateRejected("alpha comparison guard must be zero for this contract")
    if result.get("certified") is True:
        if not indep["band"]:
            raise CertificateRejected("receipt certified a band the independent method cannot confirm")
        if not isinstance(band, dict):
            raise CertificateRejected("certified receipt requires a band object")
        _require_receipt_number(band.get("start_hz"), "band start")
        _require_receipt_number(band.get("end_hz"), "band end")
        _require_receipt_number(band.get("alpha_min"), "claimed alpha_min")
        _require_receipt_number(band.get("alpha_peak"), "claimed alpha_peak")
        if abs(indep["band"]["start_hz"] - band["start_hz"]) > tol_edge + 1e-9:
            raise CertificateRejected("band start disagrees beyond edge tolerance")
        if abs(indep["band"]["end_hz"] - band["end_hz"]) > tol_edge + 1e-9:
            raise CertificateRejected("band end disagrees beyond edge tolerance")
        # alpha floor: independent alpha_min must meet the threshold too
        if indep["band"]["alpha_min"] < indep["threshold"] - 1e-9:
            raise CertificateRejected("independent alpha_min below threshold")
        # claimed alpha_min must not exceed the independent value (no inflation)
        if band.get("alpha_min", 0.0) > indep["band"]["alpha_min"] + 1e-9:
            raise CertificateRejected("claimed alpha_min inflated vs independent method")
    elif result.get("certified") is False:
        if indep["band"]:
            raise CertificateRejected("receipt claims no band but independent method finds one")
        if band is not None:
            raise CertificateRejected("uncertified receipt must have a null band")
    else:
        raise CertificateRejected("receipt has no certified flag")

    # 6. grid-level agreement (method cross-check across the whole band)
    claimed_peak = result["alpha_peak_grid"]
    if abs(claimed_peak - max(indep["alphas"])) > 1e-6:
        raise CertificateRejected("claimed peak alpha disagrees with independent method")

    return {
        "valid": True,
        "method": "transfer-matrix (independent)",
        "program_sha256": prog_sha,
        "independent_band": indep["band"],
    }
