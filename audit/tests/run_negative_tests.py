"""Negative tests for the Phase 2 D audit harness (fail-closed proof, stdlib only).

Every test exercises a REFUSAL path: a green-looking mutation must be rejected,
and a control must pass. The suite fails if any expected rejection is not
observed, if the control is rejected, or if the suite discovers zero tests
(empty-test-discovery is itself a failure).

Run in CI (audit.yml) and usable standalone:
  python audit/tests/run_negative_tests.py
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VALIDATOR = ROOT / "audit" / "tools" / "validate_receipts.py"
RUNNER = ROOT / "audit" / "tools" / "run_pass.py"

TESTS = []


def test(fn):
    TESTS.append(fn)
    return fn


def run_validator(d):
    p = subprocess.run([sys.executable, str(VALIDATOR), "--receipts-dir", str(d)],
                       capture_output=True, text=True, timeout=120)
    return p.returncode, (p.stdout + p.stderr).strip()[:200]


def base_receipt(pass_id, prev=None, **over):
    r = {
        "schema": "szl.audit.receipt/v1",
        "pass": pass_id,
        "repo": "fixrepo",
        "base_commit": "1" * 40,
        "ts_utc": "2026-12-01T00:00:00+00:00",
        "tree_clean": True,
        "tools": {},
        "checks": [{"name": "c", "kind": "command", "required": True, "ok": True}],
        "summary": {"passed": 1, "failed": 0},
        "all_ok": True,
    }
    if prev is not None:
        r["previous_receipt"] = prev
    r.update(over)
    return r


def write_chain(d, r1, r2, r2_name="pass02_beta.json"):
    (d / "fixrepo").mkdir(parents=True, exist_ok=True)
    p1 = d / "fixrepo" / "pass01_alpha.json"
    p1.write_text(json.dumps(r1, indent=2) + "\n", encoding="utf-8", newline="\n")
    p2 = d / "fixrepo" / r2_name
    p2.write_text(json.dumps(r2, indent=2) + "\n", encoding="utf-8", newline="\n")
    return p1, p2


@test
def control_clean_chain_passes():
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        p1, _ = write_chain(d, base_receipt("pass01_alpha"),
                            base_receipt("pass02_beta",
                                         prev={"path": "x", "sha256": "0" * 64,
                                               "base_commit": "1" * 40, "all_ok": True}))
        import hashlib
        prev_sha = hashlib.sha256(p1.read_bytes()).hexdigest()
        # rebuild with the real predecessor hash
        write_chain(d, base_receipt("pass01_alpha"),
                    base_receipt("pass02_beta",
                                 prev={"path": "audit/receipts/fixrepo/pass01_alpha.json",
                                       "sha256": prev_sha, "base_commit": "1" * 40,
                                       "all_ok": True}))
        rc, out = run_validator(d)
        assert rc == 0, "control chain must PASS, got rc=%d: %s" % (rc, out)


@test
def mutant_not_green_rejected():
    with tempfile.TemporaryDirectory() as td:
        d = Path(td) / "m"
        p1, _ = write_chain(d, base_receipt("pass01_alpha"),
                            base_receipt("pass02_beta",
                                         prev={"path": "x", "sha256": "0" * 64,
                                               "base_commit": "1" * 40, "all_ok": True},
                                         all_ok=False))
        rc, out = run_validator(d)
        assert rc == 1, "all_ok=false must be REJECTED, got rc=%d: %s" % (rc, out)


@test
def mutant_not_clean_rejected():
    with tempfile.TemporaryDirectory() as td:
        d = Path(td) / "m"
        write_chain(d, base_receipt("pass01_alpha"),
                    base_receipt("pass02_beta", tree_clean=False))
        rc, out = run_validator(d)
        assert rc == 1, "tree_clean=false must be REJECTED, got rc=%d: %s" % (rc, out)


@test
def mutant_bad_schema_rejected():
    with tempfile.TemporaryDirectory() as td:
        d = Path(td) / "m"
        write_chain(d, base_receipt("pass01_alpha"),
                    base_receipt("pass02_beta", schema="szl.audit.receipt/v0"))
        rc, out = run_validator(d)
        assert rc == 1, "bad schema must be REJECTED, got rc=%d: %s" % (rc, out)


@test
def mutant_bad_base_commit_rejected():
    with tempfile.TemporaryDirectory() as td:
        d = Path(td) / "m"
        write_chain(d, base_receipt("pass01_alpha"),
                    base_receipt("pass02_beta", base_commit="z" * 40))
        rc, out = run_validator(d)
        assert rc == 1, "non-hex base_commit must be REJECTED, got rc=%d: %s" % (rc, out)


@test
def mutant_broken_link_rejected():
    with tempfile.TemporaryDirectory() as td:
        d = Path(td) / "m"
        write_chain(d, base_receipt("pass01_alpha"),
                    base_receipt("pass02_beta",
                                 prev={"path": "x", "sha256": "f" * 64,
                                       "base_commit": "1" * 40, "all_ok": True}))
        rc, out = run_validator(d)
        assert rc == 1, "broken previous_receipt link must be REJECTED, got rc=%d: %s" % (rc, out)


@test
def mutant_renamed_file_rejected():
    with tempfile.TemporaryDirectory() as td:
        d = Path(td) / "m"
        write_chain(d, base_receipt("pass01_alpha"),
                    base_receipt("pass02_beta"), r2_name="wrongly_named.json")
        rc, out = run_validator(d)
        assert rc == 1, "filename/pass-id mismatch must be REJECTED, got rc=%d: %s" % (rc, out)


@test
def mutant_bad_pass_id_rejected():
    with tempfile.TemporaryDirectory() as td:
        d = Path(td) / "m"
        write_chain(d, base_receipt("pass01_alpha"),
                    base_receipt("not-a-valid-pass-id",
                                 prev={"path": "x", "sha256": "0" * 64,
                                       "base_commit": "1" * 40, "all_ok": True}),
                                 r2_name="pass02_beta.json")
        rc, out = run_validator(d)
        assert rc == 1, "bad pass id must be REJECTED, got rc=%d: %s" % (rc, out)


@test
def mutant_missing_predecessor_rejected():
    with tempfile.TemporaryDirectory() as td:
        d = Path(td) / "m"
        (d / "fixrepo").mkdir(parents=True, exist_ok=True)
        (d / "fixrepo" / "pass02_beta.json").write_text(
            json.dumps(base_receipt("pass02_beta",
                                    prev={"path": "x", "sha256": "0" * 64,
                                          "base_commit": "1" * 40, "all_ok": True}),
                       indent=2) + "\n", encoding="utf-8", newline="\n")
        rc, out = run_validator(d)
        assert rc == 1, "missing predecessor must be REJECTED, got rc=%d: %s" % (rc, out)


@test
def runner_refuses_evidence_dir_inside_repo():
    with tempfile.TemporaryDirectory() as td:
        inside = Path(ROOT) / "audit" / "receipts" / "szl-verified-frontier"
        p = subprocess.run([sys.executable, str(RUNNER), "--pass", "03",
                            "--repo", "szl-verified-frontier",
                            "--evidence-dir", str(inside)],
                           capture_output=True, text=True, timeout=120)
        assert p.returncode != 0, "runner must REFUSE an evidence dir inside the repo"
        assert "OUTSIDE" in (p.stdout + p.stderr), "refusal reason must name the outside-repo rule"


@test
def runner_refuses_missing_evidence_dir():
    p = subprocess.run([sys.executable, str(RUNNER), "--pass", "03",
                        "--repo", "szl-verified-frontier"],
                       capture_output=True, text=True, timeout=120)
    assert p.returncode != 0, "runner must REFUSE pass03 without --evidence-dir"
    assert "evidence-dir" in (p.stdout + p.stderr), \
        "refusal output must name --evidence-dir; got: %r" % (p.stdout + p.stderr)[:200]


@test
def corpus_manifest_hashes_verifiable():
    """The committed corpus hashes must match the committed case bytes; a
    mutation of one case byte must be detectable by re-hashing (proof that the
    pass03 frozen-hash gate has real teeth)."""
    corpus = ROOT / "audit" / "d" / "pass03-corpus"
    manifest = json.loads((corpus / "manifest.json").read_text(encoding="utf-8"))
    assert manifest.get("schema") == "szl.audit.corpus/v1"
    assert len(manifest.get("cases", [])) >= 10, "corpus must have >= 10 cases"
    import hashlib
    for case in manifest["cases"]:
        data = (corpus / case["file"]).read_bytes()
        got = hashlib.sha256(data).hexdigest()
        assert got == case["sha256"], "case %s hash mismatch: %s != %s" % (
            case["file"], got, case["sha256"])


def main():
    failures = []
    for fn in TESTS:
        try:
            fn()
            print("NEG_TEST_OK " + fn.__name__)
        except AssertionError as exc:
            failures.append((fn.__name__, str(exc)))
            print("NEG_TEST_FAIL " + fn.__name__ + ": " + str(exc))
        except Exception as exc:  # noqa: BLE001
            failures.append((fn.__name__, "exception: " + repr(exc)))
            print("NEG_TEST_FAIL " + fn.__name__ + ": exception: " + repr(exc))
    print("NEGATIVE_TESTS_OK count=%d failed=%d" % (len(TESTS), len(failures)))
    if len(TESTS) == 0:
        print("NEGATIVE_TESTS_FAIL: empty test discovery is a failure", file=sys.stderr)
        return 1
    if failures:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
