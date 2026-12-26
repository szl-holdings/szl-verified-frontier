#!/usr/bin/env python3
"""Clean-machine CPU replay driver for issue #67 (docs/replay-runbook.md).

Runs the runbook baseline and quartet harnesses from a clean checkout, records
commands, exit codes, environment and output digests, and runs the bounded
fixture interruption/resume and tamper self-test. The observation is unsigned
and its verdict is HOLD unless an owner signature exists; this driver never
signs and never reports PASS.

  run      execute one replay in this environment
  compare  compare two observations from distinct environments
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path

SCHEMA = "szl.quartet.clean-replay-observation.v1"


def sha256_file(path: Path) -> str | None:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def git(repo: Path, *args: str) -> str:
    out = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True)
    if out.returncode != 0:
        raise SystemExit("GIT_FAILED: " + " ".join(args))
    return out.stdout.strip()


def tool_version(cmd: list[str]) -> str | None:
    if shutil.which(cmd[0]) is None:
        return None
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    return (out.stdout or out.stderr).strip().splitlines()[0] if (out.stdout or out.stderr).strip() else None


def run_step(name, cmd, cwd, log_dir, env, outputs=()):
    started = time.time()
    log = log_dir / f"{name}.log"
    with log.open("wb") as fh:
        try:
            proc = subprocess.run(cmd, cwd=cwd, stdout=fh, stderr=subprocess.STDOUT, env=env, timeout=7200)
            code = proc.returncode
        except FileNotFoundError:
            code = 127
        except subprocess.TimeoutExpired:
            code = 124
    record = {
        "id": name,
        "cmd": cmd,
        "exit_code": code,
        "status": "PASS" if code == 0 else ("NOT_RUN" if code == 127 else "FAIL"),
        "wall_seconds": round(time.time() - started, 3),
        "log_sha256": sha256_file(log),
        "outputs": {str(p): sha256_file(log_dir / p) for p in outputs},
    }
    return record


def run(args) -> int:
    repo = Path(args.repo).resolve()
    out = Path(args.out).resolve()
    if out.exists():
        raise SystemExit("OUTPUT_EXISTS: choose a new output directory")
    out.mkdir(parents=True)
    commit = git(repo, "rev-parse", "HEAD")
    dirty = bool(git(repo, "status", "--porcelain"))
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    py = sys.executable
    steps = []
    plan = [
        ("python-suite", [py, "run_tests.py"], ()),
        ("receipt-canonicalisation", [py, "-S", "scripts/test_receipt_canonicalisation.py"], ()),
        ("coffee-demo", [py, "-m", "coffee.cli", "examples/multilayer_absorber.coffee", "--out", str(out / "coffee-receipt.json")], ()),
        ("quartet-receipts", [py, "scripts/test_quartet_receipts.py"], ()),
        ("quartet-verifier", [py, "scripts/test_quartet_verifier.py"], ()),
        ("quartet-integration", [py, "scripts/test_quartet_integration.py", "--results", str(out / "integration.json")], ("integration.json",)),
        ("quartet-hf-binding", [py, "-S", "scripts/test_quartet_hf_binding.py", "--receipt", str(out / "binding.json")], ("binding.json",)),
        ("replay-fixture-self-test", [py, "-B", "-S", "scripts/quartet_replay_fixture.py", "self-test", "--repo", "."], ()),
    ]
    if not args.skip_rust:
        plan.append(("rust-kernel", ["cargo", "test", "--locked", "--manifest-path", "rust/Cargo.toml"], ()))
    if not args.skip_lean:
        plan.append(("lean-stdlib", ["lake", "build"], ()))
    for name, cmd, outputs in plan:
        cwd = repo / "lean" if name == "lean-stdlib" else repo
        steps.append(run_step(name, cmd, cwd, out, env, outputs))
    if not args.skip_lean:
        steps.append(run_step("lean-mathlib", ["lake", "build"], repo / "lean-mathlib", out, env))

    dirty_after = bool(git(repo, "status", "--porcelain"))
    failed = [s["id"] for s in steps if s["status"] == "FAIL"]
    not_run = [s["id"] for s in steps if s["status"] == "NOT_RUN"]
    hold = ["OWNER_SIGNER_UNAVAILABLE", "OBSERVATION_UNSIGNED"]
    if dirty or dirty_after:
        hold.append("CHECKOUT_NOT_CLEAN")
    if failed:
        hold.append("STEP_FAILED:" + ",".join(failed))
    if not_run:
        hold.append("STEP_NOT_RUN:" + ",".join(not_run))
    if args.skip_rust or args.skip_lean:
        hold.append("BASELINE_PARTIALLY_SKIPPED")
    observation = {
        "schema": SCHEMA,
        "issue": 67,
        "label": args.label,
        "recorded_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source_commit": commit,
        "checkout_clean_before": not dirty,
        "checkout_clean_after": not dirty_after,
        "environment": {
            "platform": platform.platform(),
            "machine": platform.machine(),
            "python": platform.python_version(),
            "python_executable_sha256": sha256_file(Path(py)),
            "rustc": tool_version(["rustc", "--version"]),
            "cargo": tool_version(["cargo", "--version"]),
            "lean": tool_version(["lean", "--version"]),
            "container": Path("/.dockerenv").exists() or Path("/run/.containerenv").exists(),
            "hostname_sha256": hashlib.sha256(platform.node().encode()).hexdigest(),
        },
        "steps": steps,
        "coffee_receipt_sha256": sha256_file(out / "coffee-receipt.json"),
        "signed": False,
        "verdict": "HOLD",
        "hold_reasons": hold,
        "limitations": [
            "Unsigned observation. It cannot establish promotion, signed provenance, or production readiness.",
            "Independent second environment is established only by comparing two observations with distinct environment identities.",
        ],
    }
    body = json.dumps(observation, indent=2, sort_keys=True) + "\n"
    (out / "observation.json").write_text(body, encoding="utf-8")
    print(body)
    return 1 if failed else 0



def compare_coffee(path_a: Path, path_b: Path) -> dict:
    """Compare COFFEE demo receipts. Only created_at is volatile (replay runbook).

    Full-document digests are reported and may differ because of created_at.
    Every other field must be identical.
    """
    try:
        a = json.loads(path_a.read_text(encoding="utf-8"))
        b = json.loads(path_b.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"status": "RECEIPT_UNREADABLE"}
    if not isinstance(a, dict) or not isinstance(b, dict):
        return {"status": "RECEIPT_NOT_OBJECT"}
    keys = sorted((set(a) | set(b)) - {"created_at"})
    differing = [k for k in keys if a.get(k) != b.get(k)]
    return {
        "status": "AGREE" if not differing else "CONTENT_MISMATCH",
        "volatile_fields_excluded": ["created_at"],
        "differing_fields": differing,
        "full_document_sha256": {"a": sha256_file(path_a), "b": sha256_file(path_b)},
    }


def compare(args) -> int:
    a = json.loads(Path(args.a).read_text(encoding="utf-8"))
    b = json.loads(Path(args.b).read_text(encoding="utf-8"))
    reasons = []
    if a.get("schema") != SCHEMA or b.get("schema") != SCHEMA:
        reasons.append("OBSERVATION_SCHEMA_MISMATCH")
    if a.get("source_commit") != b.get("source_commit"):
        reasons.append("SOURCE_COMMIT_MISMATCH")
    ea, eb = a.get("environment", {}), b.get("environment", {})
    distinct = (ea.get("hostname_sha256"), ea.get("platform"), ea.get("container")) != \
               (eb.get("hostname_sha256"), eb.get("platform"), eb.get("container"))
    if not distinct:
        reasons.append("ENVIRONMENTS_NOT_DISTINCT")
    sa = {s["id"]: s for s in a.get("steps", [])}
    sb = {s["id"]: s for s in b.get("steps", [])}
    if set(sa) != set(sb):
        reasons.append("STEP_SET_MISMATCH")
    step_results = {}
    for sid in sorted(set(sa) & set(sb)):
        same_exit = sa[sid]["exit_code"] == sb[sid]["exit_code"]
        step_results[sid] = {"a": sa[sid]["status"], "b": sb[sid]["status"], "exit_equal": same_exit}
        if sa[sid]["status"] != "PASS" or sb[sid]["status"] != "PASS":
            reasons.append("STEP_NOT_PASS:" + sid)
    coffee = compare_coffee(Path(args.a).parent / "coffee-receipt.json",
                            Path(args.b).parent / "coffee-receipt.json")
    if coffee["status"] != "AGREE":
        reasons.append("COFFEE_" + coffee["status"])
    for obs, tag in ((a, "A"), (b, "B")):
        if not obs.get("checkout_clean_before") or not obs.get("checkout_clean_after"):
            reasons.append("CHECKOUT_NOT_CLEAN:" + tag)
    reasons.append("OWNER_SIGNER_UNAVAILABLE")
    result = {
        "schema": "szl.quartet.clean-replay-comparison.v1",
        "source_commit": a.get("source_commit"),
        "environments_distinct": distinct,
        "steps": step_results,
        "coffee_receipt_sha256": {"a": a.get("coffee_receipt_sha256"), "b": b.get("coffee_receipt_sha256")},
        "coffee_comparison": coffee,
        "agreement": not [r for r in reasons if r != "OWNER_SIGNER_UNAVAILABLE"],
        "signed": False,
        "verdict": "HOLD",
        "hold_reasons": sorted(set(reasons)),
    }
    text = json.dumps(result, indent=2, sort_keys=True) + "\n"
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    print(text)
    return 0 if result["agreement"] else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--repo", default=".")
    r.add_argument("--out", required=True)
    r.add_argument("--label", required=True)
    r.add_argument("--skip-rust", action="store_true")
    r.add_argument("--skip-lean", action="store_true")
    c = sub.add_parser("compare")
    c.add_argument("a")
    c.add_argument("b")
    c.add_argument("--out")
    args = ap.parse_args(argv)
    return run(args) if args.cmd == "run" else compare(args)


if __name__ == "__main__":
    sys.exit(main())
