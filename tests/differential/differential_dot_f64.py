"""Compare a Rust dot_f64 witness to Python on 40 deterministic finite vectors."""

import argparse
import json
from pathlib import Path
import platform
import struct
import subprocess
import sys
import time

REPO = Path(__file__).resolve().parents[2]
TRIALS = 40
DEFAULT_RECEIPT = Path(__file__).with_name("diff_dot_f64_receipt.json")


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


def bits(value):
    return struct.pack(">d", value).hex()


def build_witness(name="dot_dump"):
    """Use the executable Cargo built for this checkout and target directory."""
    result = subprocess.run(
        ["cargo", "build", "--locked", "--manifest-path", str(REPO / "rust/Cargo.toml"),
         "--bin", name, "--message-format=json-render-diagnostics"],
        cwd=REPO, check=True, stdout=subprocess.PIPE, text=True, timeout=180,
    )
    artifacts = [json.loads(line) for line in result.stdout.splitlines()]
    for artifact in artifacts:
        if (artifact["reason"] == "compiler-artifact"
                and artifact["target"]["name"] == name
                and artifact.get("executable")):
            return Path(artifact["executable"])
    raise RuntimeError(f"Cargo did not report the {name} executable")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--receipt", type=Path, default=DEFAULT_RECEIPT)
    output = parser.parse_args().receipt
    receipt = {
        "contract": "szl-verified-frontier/dot_f64:v1",
        "diff_kind": "python-vs-rust bit-exact f64, strict left-to-right, no FMA both sides",
        "trials": TRIALS,
        "matches": 0,
        "mismatches": [],
        "first_trial_ref_bits": None,
        "first_trial_got_bits": None,
        "python": platform.python_version(),
        "fp_mode": "f64/strict-left-to-right/no-simd/no-fma",
        "status": "DIFF_FAIL",
        "when": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    try:
        witness = build_witness()
        for t in range(TRIALS):
            a, b = gen_trial(t)
            proc = subprocess.run(
                [witness], input=" ".join(map(repr, a + b)),
                capture_output=True, text=True, timeout=30, check=True,
            )
            expected = bits(ref_dot(a, b))
            got = proc.stdout.strip()
            if t == 0:
                receipt["first_trial_ref_bits"] = expected
                receipt["first_trial_got_bits"] = got
            if got == expected:
                receipt["matches"] += 1
            else:
                receipt["mismatches"].append({"trial": t, "ref": expected, "got": got})
        if receipt["matches"] == TRIALS:
            receipt["status"] = "DIFF_GREEN"
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        receipt["error"] = str(error)

    output.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(receipt["status"], receipt["matches"], "/", TRIALS)
    if "error" in receipt:
        print(receipt["error"], file=sys.stderr)
    return 0 if receipt["status"] == "DIFF_GREEN" else 1


if __name__ == "__main__":
    sys.exit(main())
