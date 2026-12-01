"""Differential harness: coffee_tmm_1d:v1 rust kernel vs the python certificate
path. Adjudicated by Kimi DTX12-TMM-0410Z-c58e93: tolerance-based WithinAbs
fail-closed differential, provisional tol 1e-12; bit-exact counts are SECONDARY
forensic evidence only and never a PASS requirement or a waiver.

Python side runs the EXACT canonical code path used by the Phase 1 certificate:
coffee.parser.parse -> canonical_form -> coffee.solver.solve_band on
examples/multilayer_absorber.coffee. The frequency grid from solve_band is fed
to the rust tmm_dump witness so only the kernel differs. Fail-closed: any
alpha deviation > tol, subprocess error, or parse error = FAIL."""
import json, os, struct, subprocess, sys, time

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, REPO)
from coffee.parser import parse
from coffee.canonical import canonical_form
from coffee.solver import solve_band

TOL = 1e-12
EXE = os.path.join(REPO, "rust", "target", "debug", "tmm_dump.exe")
SRC = os.path.join(REPO, "examples", "multilayer_absorber.coffee")
PROGRAM = "broadband_absorber"

def bits(x):
    return '{:016x}'.format(struct.unpack('<Q', struct.pack('<d', x))[0])

tree = parse(open(SRC, encoding="utf-8").read())
canonical = canonical_form(tree)
sol = solve_band(canonical, PROGRAM)

prog = canonical["programs"][PROGRAM]
medium = canonical["materials"][prog["medium"]]
stack = canonical["stacks"][prog["stack"]]
layers_t = []
for layer in stack["layers"]:
    m = canonical["materials"][layer["material"]]
    layers_t.append((m["density"], m["sound_speed"], m["loss_factor"], layer["thickness_m"]))
assert stack["backing"] == "rigid", "harness covers the rigid-backed contract only"

z0 = sol["Z0"]
freqs = sol["frequencies_hz"]
py_alphas = sol["alphas"]

stdin_text = " ".join(
    [repr(z0), str(len(layers_t))]
    + [repr(v) for tup in layers_t for v in tup]
    + [str(len(freqs))] + [repr(f) for f in freqs]
)
proc = subprocess.run([EXE], input=stdin_text, capture_output=True, text=True, timeout=120)
if proc.returncode != 0:
    print("SUBPROCESS_FAIL", proc.stderr[:400]); sys.exit(3)
ru_alphas = [float(line) for line in proc.stdout.split()]

if len(ru_alphas) != len(py_alphas):
    print("LENGTH_MISMATCH", len(ru_alphas), len(py_alphas)); sys.exit(5)

max_dev = 0.0
bit_exact = 0
fails = []
for i, (pa, ra) in enumerate(zip(py_alphas, ru_alphas)):
    dev = abs(pa - ra)
    if dev > max_dev:
        max_dev = dev
    if bits(pa) == bits(ra):
        bit_exact += 1
    if dev > TOL:
        fails.append({"i": i, "f_hz": freqs[i], "py": pa, "ru": ra, "dev": dev})

# secondary consistency check: certified band 690-2000 Hz meets alpha >= 0.90 on both sides
thr = sol["threshold"]
cert_band = [i for i, f in enumerate(freqs) if 690.0 - 1e-9 <= f <= 2000.0 + 1e-9]
py_band_ok = all(py_alphas[i] >= thr for i in cert_band)
ru_band_ok = all(ru_alphas[i] >= thr for i in cert_band)

ok = not fails
receipt = {
    "contract": "szl-verified-frontier/coffee_tmm_1d:v1",
    "kimi_adjudication_nonce": "DTX12-TMM-0410Z-c58e93",
    "diff_kind": "python-certificate-path vs rust kernel, WithinAbs tolerance, bit-exact as forensic only",
    "tol": TOL,
    "program": PROGRAM,
    "points": len(freqs),
    "f_min_hz": freqs[0],
    "f_max_hz": freqs[-1],
    "max_abs_deviation": max_dev,
    "bit_exact_points": bit_exact,
    "tol_fails": len(fails),
    "first_fail": fails[0] if fails else None,
    "py_certified_band_ok": py_band_ok,
    "ru_certified_band_ok": ru_band_ok,
    "status": "DIFF_GREEN" if ok else "DIFF_FAIL",
    "when": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
}
outp = os.path.join(os.path.dirname(os.path.abspath(__file__)), "diff_tmm_receipt.json")
with open(outp, "w") as f:
    json.dump(receipt, f, indent=1)
print(receipt["status"], "max_dev=" + repr(max_dev), "bit_exact=" + str(bit_exact) + "/" + str(len(freqs)))
sys.exit(0 if ok else 4)
