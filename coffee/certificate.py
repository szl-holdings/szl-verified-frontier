"""Certificate plane: COFFEE program -> evidence receipt (szl-receipt/v1).

The receipt records the canonical program hash, the solver contract, the
certified band with its resolution bound, and every modelling assumption.
A certificate is EVIDENCE under those assumptions, never physical truth
(docs/ARCHITECTURE.md hard rules).
"""

import os
import sys

_PY_PLANE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "python")
if _PY_PLANE not in sys.path:
    sys.path.insert(0, _PY_PLANE)

from szl_verified_frontier.emit_receipt import make_receipt, receipt_sha256  # noqa: E402

from . import canonical, parser, solver, validate  # noqa: E402

CONTRACT_ID = "szl-verified-frontier/coffee_tmm_1d:v1"
FP_MODE = "f64/cmath-deterministic/strict-iteration-order"

ASSUMPTIONS = [
    "normal-incidence plane longitudinal waves",
    "rigid backing (no transmission into a supporting structure)",
    "linear viscoelastic structural loss factor model c* = c*sqrt(1+i*eta)",
    "frequency-independent material parameters within the band",
    "no thermal or viscous boundary-layer corrections",
    "double-precision arithmetic; band membership compared at full precision",
    "band edges resolved only to the frequency grid resolution df/2",
]


def certify(source, program_name=None, prior_receipt=None):
    """Parse, validate, solve and certify a COFFEE program.

    Returns (receipt, detail). Fails closed: any error propagates.
    """
    tree = parser.parse(source)
    validate.validate(tree)
    can = canonical.canonical_form(tree)
    prog_sha = canonical.canonical_sha256(tree)

    if program_name is None:
        program_name = sorted(can["programs"].keys())[0]

    solution = solver.solve_band(can, program_name)
    band = solver.find_band(solution)

    result = {
        "program": program_name,
        "certified": band is not None,
        "band": band,
        "threshold": solution["threshold"],
        "df_hz": solution["df_hz"],
        "points": len(solution["frequencies_hz"]),
        "alpha_min_grid": min(solution["alphas"]),
        "alpha_peak_grid": max(solution["alphas"]),
    }

    receipt = make_receipt(
        kind="certificate",
        contract_id=CONTRACT_ID,
        result=result,
        toolchain={"python": _python_version(), "plane": "python-reference"},
        inputs_sha256={"coffee_program": prog_sha},
        fp_mode=FP_MODE,
        backend="cpython/reference",
        tolerances={"band_edge_resolution_hz": solution["df_hz"] / 2.0, "alpha_comparison_guard": 0.0},
        assumptions=ASSUMPTIONS,
        prior_receipt=prior_receipt,
    )
    return receipt, {"canonical": can, "solution": solution, "result": result}


def _python_version():
    return "%d.%d.%d" % sys.version_info[:3]


__all__ = ["certify", "receipt_sha256", "CONTRACT_ID", "ASSUMPTIONS", "FP_MODE"]
