"""Solver plane: 1D normal-incidence layered-medium acoustic response.

Reference implementation (Python). The Rust kernel mirrors this contract
(szl-verified-frontier/coffee_tmm_1d:v1); differential tests land with the
Rust toolchain in Phase 1. Nothing here certifies physics; it produces
evidence under the assumptions listed in the certificate.

Model (standard, documented in docs/COFFEE-SPEC.md):
- plane longitudinal waves at normal incidence,
- each layer j: characteristic impedance Z_j = rho_j * c_j*,
  c_j* = c_j * sqrt(1 + i*eta_j) (structural loss factor model),
  wavenumber k_j = 2*pi*f / c_j*,
- input impedance recursion, back to front, from the backing,
- rigid backing: surface impedance of a single layer of impedance Zc,
  thickness d at frequency f is -i*Zc*cot(k d),
- absorption alpha = 1 - |(Zs - Z0)/(Zs + Z0)|^2 with Z0 the medium impedance.

Determinism: pure double-precision arithmetic, fixed iteration order,
no RNG, no threading. Same inputs -> bit-identical outputs.
"""

import cmath
import math

TWO_PI = 2.0 * math.pi


def _finite(value, what):
    if isinstance(value, complex):
        valid = math.isfinite(value.real) and math.isfinite(value.imag)
    else:
        valid = isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
    if not valid:
        raise ValueError("%s must be finite" % what)
    return value


def _layer_impedance(Zc, k, d, z_load):
    """Input impedance of one layer terminated by z_load (None = rigid)."""
    t = _finite(cmath.tan(k * d), "layer tangent")
    if z_load is None:  # rigid: Z -> -i Zc cot(k d)
        return _finite(-1j * Zc / t, "layer impedance")
    return _finite(
        Zc * (z_load + 1j * Zc * t) / (Zc + 1j * z_load * t), "layer impedance"
    )


def surface_impedance(materials, layers, f):
    """Complex surface impedance of the stack at frequency f (Hz).

    materials: canonical materials dict (name -> {density, sound_speed,
    loss_factor}); layers: [{material, thickness_m}] front to back.
    """
    z = None
    for layer in reversed(layers):  # back to front
        m = materials[layer["material"]]
        eta = m["loss_factor"]
        c = m["sound_speed"]
        if eta != 0.0:
            c = c * cmath.sqrt(1.0 + 1j * eta)
        Zc = m["density"] * c
        k = TWO_PI * f / c
        z = _layer_impedance(Zc, k, layer["thickness_m"], z)
    return z


def absorption_at(materials, layers, Z0, f):
    """Normal-incidence absorption coefficient at f."""
    Zs = _finite(surface_impedance(materials, layers, f), "surface impedance")
    _finite(Z0, "medium impedance")
    _finite(f, "frequency")
    R = _finite((Zs - Z0) / (Zs + Z0), "reflection coefficient")
    return _finite(1.0 - abs(R) ** 2, "absorption coefficient")


def solve_band(canonical, program_name):
    """Evaluate the program over its band.

    Returns dict with frequencies (Hz), alphas, Z0, target threshold,
    band resolution df, and the canonical program parts used.
    """
    programs = canonical["programs"]
    _require_key(programs, program_name, "program")
    prog = programs[program_name]

    medium = canonical["materials"][prog["medium"]]
    stack = canonical["stacks"][prog["stack"]]
    band = canonical["bands"][prog["band"]]
    target = canonical["targets"][prog["target"]]

    f_min, f_max, points = band["f_min_hz"], band["f_max_hz"], band["points"]
    df = _finite((f_max - f_min) / (points - 1), "frequency resolution")
    freqs = [_finite(f_min + i * df, "grid frequency") for i in range(points)]
    Z0 = _finite(medium["density"] * medium["sound_speed"], "medium impedance")
    alphas = [
        _finite(absorption_at(canonical["materials"], stack["layers"], Z0, f), "absorption coefficient")
        for f in freqs
    ]

    return {
        "program": program_name,
        "frequencies_hz": freqs,
        "alphas": alphas,
        "Z0": Z0,
        "df_hz": df,
        "threshold": target["absorption_min"],
        "backing": stack["backing"],
        "layers": stack["layers"],
        "medium": prog["medium"],
    }


def _require_key(d, key, what):
    if key not in d:
        raise KeyError("unknown %s %r" % (what, key))


def find_band(solution):
    """Widest contiguous run of points meeting the target.

    Returns (start_f, end_f, alpha_min_in_band, peak_alpha) or None.
    Comparison is at full double precision, no guard (documented assumption).
    """
    freqs = solution["frequencies_hz"]
    alphas = solution["alphas"]
    thr = solution["threshold"]

    best = None
    i = 0
    n = len(freqs)
    while i < n:
        if alphas[i] >= thr:
            j = i
            while j + 1 < n and alphas[j + 1] >= thr:
                j += 1
            run_alphas = alphas[i:j + 1]
            candidate = (
                freqs[i],
                freqs[j],
                min(run_alphas),
                max(run_alphas),
                j - i + 1,
            )
            if best is None or (j - i) > (best[4] - 1):
                best = candidate
            i = j + 1
        else:
            i += 1
    if best is None:
        return None
    start, end, a_min, a_peak, _ = best
    return {"start_hz": start, "end_hz": end, "alpha_min": a_min, "alpha_peak": a_peak}
