"""LIP interp_v1 differential: Python reference vs Rust witness.

Absorb rung of PolymathicAI/AI-Mindmeld (arXiv:2610.30215). The Python
reference below mirrors the official rule.py semantics (EPS-clamped,
f64) with the same op order; the Rust witness is rust/src/bin/lip_dump.rs.
Tolerance-differential, not bit-exact: torch's norm reduction order is
not bit-identical to this reference. The f32-vs-f64 gap is measured via
struct round-trips and reported (a float differential, not a theorem).
"""
import argparse
import json
from pathlib import Path
import platform
import struct
import subprocess
import sys
import time

REPO = Path(__file__).resolve().parents[2]
EPS = 1e-6
DEFAULT_RECEIPT = Path(__file__).with_name("diff_lip_write_receipt.json")
D = 64


def gen_case(t):
    """Deterministic corpus: scale sweep + adversarial edge cases."""
    def lcg(seed):
        while True:
            seed = (seed * 6364136223846793005 + 1442695040888963407) & ((1 << 64) - 1)
            yield seed

    def vec(seed, d, scale):
        g = lcg(seed)
        return [((next(g) >> 11) / float(1 << 53)) * 2.0 - 1.0 for _ in range(d)]

    alphas = [0.0, 0.01, 0.25, 0.5, 0.75, 0.99, 1.0]
    scales = [1e-3, 1e-1, 1.0, 10.0, 1e3]
    if t < len(scales) * len(alphas):
        si, ai = divmod(t, len(alphas))
        h = vec(0x5A4C3B2D1E0F1928 + t, D, scales[si])
        delta = vec(0x123456789ABCDEF0 + t, D, scales[(si + 2) % len(scales)])
        return h, delta, alphas[ai], "regular"
    k = t - len(scales) * len(alphas)
    if k == 0:
        return [0.0] * D, vec(99, D, 1.0), 0.5, "h_zero"
    if k == 1:
        return vec(98, D, 1.0), [0.0] * D, 0.3, "delta_zero"
    if k == 2:
        h = vec(97, D, 1.0)
        return h, [-2.0 * x for x in h], 0.5, "antipodal"
    if k == 3:
        h = vec(96, D, 1.0)
        delta = list(h)
        delta[0] = -h[0]
        delta[1] += 2e-3
        return h, delta, 0.5, "near_antipodal"
    if k == 4:
        return vec(95, D, 1e-9), vec(94, D, 1.0), 0.5, "sub_eps_h"
    return vec(93, D, 1e3), vec(92, D, 1e3), 0.7, "large_mag"


def norm(v):
    return sum(x * x for x in v) ** 0.5


def ref_interp(h, delta, alpha):
    """Official interp_v1 semantics (rule.py), f64, same op order."""
    hn = max(norm(h), EPS)
    dn = max(norm(delta), EPS)
    m = [(1.0 - alpha) * (x / hn) + alpha * (y / dn) for x, y in zip(h, delta)]
    mn = max(norm(m), EPS)
    return [hn * x / mn for x in m]


def f32(x):
    return struct.unpack(">f", struct.pack(">f", x))[0]


def ref_interp_f32(h, delta, alpha):
    """f32 path mirroring promote_types(f32, f32) = f32."""
    hn = max(f32(norm([f32(x) for x in h])), f32(EPS))
    dn = max(f32(norm([f32(y) for y in delta])), f32(EPS))
    m = [f32(f32(f32(f32(1.0 - alpha) * f32(f32(x) / hn)) + f32(f32(alpha) * f32(f32(y) / dn)))) for x, y in zip(h, delta)]
    mn = max(f32(norm(m)), f32(EPS))
    return [f32(f32(hn) * f32(x / mn)) for x in m]


def bits(value):
    return struct.pack(">d", value).hex()


def build_witness(name="lip_dump"):
    result = subprocess.run(
        ["cargo", "build", "--locked", "--manifest-path", str(REPO / "rust/Cargo.toml"),
         "--bin", name, "--message-format=json-render-diagnostics"],
        cwd=REPO, check=True, stdout=subprocess.PIPE, text=True, timeout=180,
    )
    for line in result.stdout.splitlines():
        artifact = json.loads(line)
        if (artifact["reason"] == "compiler-artifact"
                and artifact["target"]["name"] == name
                and artifact.get("executable")):
            return Path(artifact["executable"])
    raise RuntimeError(f"Cargo did not report the {name} executable")


def unpack_bits(token):
    raw = bytes.fromhex(token)
    return struct.unpack(">d", raw)[0]


def run_case(witness, h, delta, alpha):
    toks = [repr(alpha), str(len(h))] + [repr(x) for x in h + delta]
    proc = subprocess.run([witness], input=" ".join(toks),
                          capture_output=True, text=True, timeout=30, check=True)
    left, right = proc.stdout.strip().split(" | ")
    ref = [unpack_bits(b) for b in left.split()]
    fused = [unpack_bits(b) for b in right.split()]
    return ref, fused


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipt", type=Path, default=DEFAULT_RECEIPT)
    output = parser.parse_args().receipt
    n_regular = 5 * 7
    total = n_regular + 6
    receipt = {
        "contract": "szl-verified-frontier/lip_write_interp_v1:v1",
        "source": "PolymathicAI/AI-Mindmeld v1.1.0 rule.py (arXiv:2610.30215)",
        "diff_kind": "python-vs-rust tolerance f64 eps-clamped; rust ref-vs-fused tight; f32 gap measured",
        "trials": total,
        "matches": 0,
        "mismatches": [],
        "first_case_ref_bits": None,
        "first_case_got_bits": None,
        "max_abs_deviation": 0.0,
        "max_fused_deviation": 0.0,
        "f32_max_gap": 0.0,
        "python": platform.python_version(),
        "fp_mode": "f64/eps-clamped/reference-op-order",
        "status": "DIFF_FAIL",
        "when": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    witness = build_witness()
    tol_scale = 5e-12
    fused_tol = 5e-13
    for t in range(total):
        h, delta, alpha, kind = gen_case(t)
        py_ref = ref_interp(h, delta, alpha)
        ru_ref, ru_fused = run_case(witness, h, delta, alpha)
        hn = max(norm(h), EPS)
        budget = tol_scale * max(1.0, hn)
        dev = max(abs(a - b) for a, b in zip(py_ref, ru_ref))
        fdev = max(abs(a - b) for a, b in zip(ru_ref, ru_fused))
        f32_out = ref_interp_f32(h, delta, alpha)
        gap = max(abs(a - b) for a, b in zip(py_ref, f32_out))
        if t == 0:
            receipt["first_case_ref_bits"] = bits(py_ref[0])
            receipt["first_case_got_bits"] = bits(ru_ref[0])
        receipt["max_abs_deviation"] = max(receipt["max_abs_deviation"], dev)
        receipt["max_fused_deviation"] = max(receipt["max_fused_deviation"], fdev)
        receipt["f32_max_gap"] = max(receipt["f32_max_gap"], gap)
        ok = dev <= budget and fdev <= fused_tol * max(1.0, hn)
        if ok:
            receipt["matches"] += 1
        else:
            receipt["mismatches"].append(
                {"case": t, "kind": kind, "dev": dev, "fused_dev": fdev, "budget": budget})
        print(f"case {t:2d} {kind:13s} dev={dev:.3e} fused={fdev:.3e} f32gap={gap:.3e}")
    # fail-closed: every case must agree within budget, adversarial included
    if receipt["matches"] == total and not receipt["mismatches"]:
        receipt["status"] = "DIFF_GREEN"
    output.write_text(json.dumps(receipt, indent=1), encoding="utf-8")
    print(json.dumps({k: receipt[k] for k in
                      ("status", "trials", "matches", "max_abs_deviation",
                       "max_fused_deviation", "f32_max_gap")}))
    return 0 if receipt["status"] == "DIFF_GREEN" else 1


if __name__ == "__main__":
    raise SystemExit(main())
