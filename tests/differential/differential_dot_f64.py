"""Differential harness: rust dot_f64 vs python strict left-to-right reference.
Deterministic, stdlib-only. Generates fixed vectors, runs the dot_dump
witness binary, compares f64 BIT patterns (not tolerance). Fail-closed:
any bit mismatch or subprocess error = FAIL, no partial green."""
import json, struct, subprocess, sys, time, hashlib, os, platform

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
EXE = os.path.join(REPO, 'rust', 'target', 'debug', 'dot_dump.exe')

def gen_trial(t):
    n = 1 + (t * 7) % 64
    a = [((i * 31 + t * 17) % 1001 - 500) / 7.0 for i in range(n)]
    b = [((i * 13 - t * 29) % 1001 - 500) / 11.0 for i in range(n)]
    return a, b

def ref_dot(a, b):
    acc = 0.0
    for x, y in zip(a, b):
        acc += x * y
    return acc

def bits(x):
    return '{:016x}'.format(struct.unpack('<Q', struct.pack('<d', x))[0])

TRIALS = 40
matches = 0
mismatches = []
first_ref = None
first_got = None
for t in range(TRIALS):
    a, b = gen_trial(t)
    stdin_text = ' '.join('{!r}'.format(v) for v in a + b)
    proc = subprocess.run([EXE], input=stdin_text, capture_output=True, text=True, timeout=30)
    if proc.returncode != 0:
        print('SUBPROCESS_FAIL trial', t, proc.stderr[:200]); sys.exit(3)
    got = proc.stdout.strip()
    ref = ref_dot(a, b)
    rb = bits(ref)
    if t == 0:
        first_ref, first_got = rb, got
    if got == rb:
        matches += 1
    else:
        mismatches.append({'trial': t, 'ref': rb, 'got': got})

ok = matches == TRIALS and not mismatches
receipt = {
    'contract': 'szl-verified-frontier/dot_f64:v1',
    'diff_kind': 'python-vs-rust bit-exact f64, strict left-to-right, no FMA both sides',
    'trials': TRIALS,
    'matches': matches,
    'mismatches': mismatches,
    'first_trial_ref_bits': first_ref,
    'first_trial_got_bits': first_got,
    'python': platform.python_version(),
    'fp_mode': 'f64/strict-left-to-right/no-simd/no-fma',
    'status': 'DIFF_GREEN' if ok else 'DIFF_FAIL',
    'when': time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
}
outp = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'diff_dot_f64_receipt.json')
with open(outp, 'w') as f:
    json.dump(receipt, f, indent=1)
print(receipt['status'], matches, '/', TRIALS)
sys.exit(0 if ok else 4)