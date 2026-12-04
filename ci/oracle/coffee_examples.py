#!/usr/bin/env python3
"""COFFEE examples driver (re-homed from the device-staged postbench/03_coffee_examples.py).

Certifies every examples/*.coffee with the real certify() path, validates each receipt with the
independent transfer-matrix checker (coffee/checker.py), and replays the frozen pass03 malformed
corpus through the real CLI, requiring a fail-closed rejection (exit 2, CERTIFY_FAILED prefix,
no receipt written, case bytes unchanged before and after the CLI).

Corpus contract: examples/*.coffee are positive programs only and must certify (certified
true and checker_valid true). Legitimate negative / malformed cases live only in
audit/d/pass03-corpus and are expected to be rejected, never certified.

It does NOT author or add examples: per docs/SPEC_EXTENSION_coffee.md the examples stay behind the
spec-extension guard. Receipts are evidence under stated assumptions, not physical truth.
Runs on GitHub Actions only; no secrets.
"""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

REQUIRED_MANIFEST_KEYS = ("schema", "expected_exit", "expected_stderr_prefix", "cases")
REQUIRED_CASE_KEYS = ("case_id", "file", "sha256", "expected_failure_class")


def sanitize(text):
    """Keep exception/diagnostic text free of absolute workspace paths."""
    s = str(text)
    root = str(ROOT)
    if root and root in s:
        s = s.replace(root, ".")
    return s


def child_env():
    """Minimal environment so inherited CI secrets or locale do not affect the CLI."""
    env = {
        "PATH": os.environ.get("PATH", ""),
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "PYTHONHASHSEED": "0",
        "PYTHONWARNINGS": "ignore",
        "PYTHONIOENCODING": "utf-8",
        "PYTHONUTF8": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    for key in ("HOME", "TMPDIR", "TEMP", "TMP", "VIRTUAL_ENV", "PYTHONPATH"):
        if os.environ.get(key):
            env[key] = os.environ[key]
    return env


def resolve_corpus_file(corpus_dir, file_field):
    raw = Path(file_field)
    if raw.is_absolute() or ".." in raw.parts:
        raise ValueError("corpus path must be a relative file inside the corpus directory")
    resolved = (corpus_dir / raw).resolve()
    corpus_root = corpus_dir.resolve()
    if not resolved.is_relative_to(corpus_root):
        raise ValueError("corpus path escapes the corpus directory")
    if not resolved.is_file() or resolved.is_symlink():
        # reject symlinks so a frozen path cannot pivot outside the corpus
        if not resolved.is_file():
            raise ValueError("corpus path is not a regular file")
        raise ValueError("corpus path must be a regular file, not a symlink")
    return resolved


def validate_manifest(manifest, corpus_dir):
    missing = [k for k in REQUIRED_MANIFEST_KEYS if k not in manifest]
    if missing:
        raise ValueError("manifest missing keys: %s" % ", ".join(missing))
    cases = manifest["cases"]
    if not isinstance(cases, list) or not cases:
        raise ValueError("manifest['cases'] must be a nonempty list")
    ids = []
    files = []
    for i, case in enumerate(cases):
        if not isinstance(case, dict):
            raise ValueError("manifest case %d is not an object" % i)
        missing_case = [k for k in REQUIRED_CASE_KEYS if k not in case]
        if missing_case:
            raise ValueError("manifest case %d missing keys: %s" % (i, ", ".join(missing_case)))
        ids.append(case["case_id"])
        files.append(case["file"])
        sha = case["sha256"]
        if not isinstance(sha, str) or len(sha) != 64 or any(c not in "0123456789abcdef" for c in sha.lower()):
            raise ValueError("manifest case %r has a malformed sha256" % case["case_id"])
    if len(set(ids)) != len(ids):
        raise ValueError("manifest case_id values are not unique")
    if len(set(files)) != len(files):
        raise ValueError("manifest case file names are not unique")
    return cases


def dump_json(path, obj):
    path.write_text(json.dumps(obj, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out-dir", type=Path, default=ROOT / "oracle-out")
    args = ap.parse_args()
    out = args.out_dir
    (out / "examples").mkdir(parents=True, exist_ok=True)

    failures = []
    summary = {
        "schema": "szl-verified-frontier/coffee-examples-summary:v1",
        "examples_contract": (
            "examples/*.coffee are positive programs that must certify; "
            "malformed negatives live only in audit/d/pass03-corpus"
        ),
        "examples": [],
        "corpus": [],
    }

    try:
        from coffee.certificate import certify, receipt_sha256
        from coffee.checker import check_certificate

        example_paths = sorted((ROOT / "examples").glob("*.coffee"))
        stems = [p.stem for p in example_paths]
        if len(set(stems)) != len(stems):
            raise ValueError("example file stems are not unique")

        for path in example_paths:
            src = path.read_text(encoding="utf-8")
            rec = {"file": str(path.relative_to(ROOT)), "sha256": hashlib.sha256(src.encode()).hexdigest()}
            try:
                receipt, _ = certify(src)
                report = check_certificate(receipt, src)
                rec.update(
                    certified=receipt["result"]["certified"],
                    band=receipt["result"]["band"],
                    receipt_sha256=receipt_sha256(receipt),
                    checker_valid=report["valid"],
                    status="PASS" if receipt["result"]["certified"] and report["valid"] else "FAIL",
                )
                (out / "examples" / (path.stem + ".receipt.json")).write_text(
                    json.dumps(receipt, indent=1, sort_keys=True, allow_nan=False) + "\n",
                    encoding="utf-8",
                )
            except Exception as exc:  # noqa: BLE001 (fail closed, record, continue)
                rec.update(status="FAIL", error=sanitize("%s: %s" % (type(exc).__name__, exc)))
            if rec["status"] != "PASS":
                failures.append(rec["file"])
            summary["examples"].append(rec)

        if not summary["examples"]:
            failures.append("examples:none")

        corpus_dir = ROOT / "audit/d/pass03-corpus"
        if not corpus_dir.is_dir():
            raise FileNotFoundError("missing frozen corpus directory audit/d/pass03-corpus")
        manifest = json.loads((corpus_dir / "manifest.json").read_text(encoding="utf-8"))
        cases = validate_manifest(manifest, corpus_dir)
        expected_exit = manifest["expected_exit"]
        expected_prefix = manifest["expected_stderr_prefix"]

        for case in cases:
            rec = {"case_id": case["case_id"], "expected_class": case["expected_failure_class"]}
            try:
                case_path = resolve_corpus_file(corpus_dir, case["file"])
                digest_before = hashlib.sha256(case_path.read_bytes()).hexdigest()
                if digest_before != case["sha256"]:
                    rec.update(status="FAIL", error="case bytes changed before CLI")
                else:
                    with tempfile.TemporaryDirectory() as tmp:
                        target = Path(tmp) / "receipt.json"
                        p = subprocess.run(
                            [sys.executable, "-m", "coffee.cli", str(case_path), "--out", str(target)],
                            cwd=ROOT,
                            capture_output=True,
                            text=True,
                            timeout=120,
                            env=child_env(),
                        )
                        digest_after = hashlib.sha256(case_path.read_bytes()).hexdigest()
                        bytes_unchanged = digest_after == digest_before == case["sha256"]
                        stderr = p.stderr or ""
                        rejected = (
                            p.returncode == expected_exit
                            and stderr.startswith(expected_prefix)
                            and case["expected_failure_class"] in stderr
                            and not target.exists()
                            and bytes_unchanged
                        )
                        rec.update(
                            exit=p.returncode,
                            expected_exit=expected_exit,
                            expected_stderr_prefix=expected_prefix,
                            stderr=sanitize(stderr.strip()[:200]),
                            bytes_unchanged=bytes_unchanged,
                            status="PASS" if rejected else "FAIL",
                        )
                        if not bytes_unchanged:
                            rec["error"] = "case bytes changed during or after CLI"
            except Exception as exc:  # noqa: BLE001
                rec.update(status="FAIL", error=sanitize("%s: %s" % (type(exc).__name__, exc)))
            if rec["status"] != "PASS":
                failures.append("corpus:" + case["case_id"])
            summary["corpus"].append(rec)

        if not summary["corpus"]:
            failures.append("corpus:none")

        summary["status"] = "EXAMPLES_GREEN" if not failures and summary["examples"] and summary["corpus"] else "EXAMPLES_RED"
        summary["failures"] = failures
        dump_json(out / "coffee-examples-summary.json", summary)
        print(json.dumps(summary, indent=2, allow_nan=False))
        return 0 if summary["status"] == "EXAMPLES_GREEN" else 1
    except Exception as exc:  # noqa: BLE001
        summary["status"] = "EXAMPLES_RED"
        summary["failures"] = failures + ["driver"]
        summary["error"] = sanitize("%s: %s" % (type(exc).__name__, exc))
        summary["traceback"] = [sanitize(line) for line in traceback.format_exc().splitlines()[-8:]]
        try:
            dump_json(out / "coffee-examples-summary.json", summary)
            print(json.dumps(summary, indent=2, allow_nan=False))
        except Exception as write_exc:  # noqa: BLE001
            sys.stderr.write("failed to write summary: %s\n" % write_exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
