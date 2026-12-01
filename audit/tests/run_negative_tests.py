"""Negative tests for the Phase 2 D audit harness (fail-closed proof, stdlib only).

Every test exercises a REFUSAL path: a green-looking mutation must be rejected,
and a control must pass. The suite fails if any expected rejection is not
observed, if the control is rejected, or if the suite discovers zero tests
(empty-test-discovery is itself a failure).

Run in CI (audit.yml) and usable standalone:
  python audit/tests/run_negative_tests.py
"""
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import types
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
    return p.returncode, (p.stdout + p.stderr).strip()[:2000]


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
    assert manifest.get("schema") == "szl.audit.corpus/v1", "corpus manifest schema mismatch"
    assert len(manifest.get("cases", [])) >= 10, "corpus must have >= 10 cases"
    import hashlib
    for case in manifest["cases"]:
        data = (corpus / case["file"]).read_bytes()
        got = hashlib.sha256(data).hexdigest()
        assert got == case["sha256"], "case %s hash mismatch: %s != %s" % (
            case["file"], got, case["sha256"])


# ---------------------------------------------------------------------------
# v2.1 adversarial tests (Kimi PR13 merge-ruling NO-GO response). These
# exercise the REAL validator and the REAL harness gates, not fixtures only.
# ---------------------------------------------------------------------------

def build_chain(d, bases=None, repo="fixrepo"):
    """Write a sequential 4-receipt fixture chain (pass01..pass04) whose
    linkage facts are computed from the actual predecessor bytes. Per-pass
    base_commit overrides via `bases`. Returns (paths, prevs) where
    prevs[pid] is the previous_receipt recorded IN pid's receipt, i.e. the
    linkage built from pid's TRUE predecessor (None for the chain head).
    v3.2 fix: the former return value was the linkage for a hypothetical
    pass05; mutant tests that used it linked pass04 to ITSELF, so the
    validator rejected on an accidental sha mismatch and the intended
    cross-consistency rules were never exercised."""
    bases = bases or {}
    rd = d / repo
    rd.mkdir(parents=True, exist_ok=True)
    prev = None
    paths = {}
    prevs = {}
    for pid in ("pass01_alpha", "pass02_beta", "pass03_gamma", "pass04_delta"):
        prevs[pid] = prev
        doc = base_receipt(pid, prev=prev, base_commit=bases.get(pid, "1" * 40))
        p = rd / (pid + ".json")
        p.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8", newline="\n")
        paths[pid] = p
        prev = {"path": "audit/receipts/" + repo + "/" + p.name,
                "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
                "base_commit": doc["base_commit"], "all_ok": True}
    return paths, prevs


def rewrite(path, doc):
    path.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8", newline="\n")


@test
def control_v21_consistent_chain_passes():
    """Control: a fully consistent chain (linkage facts match reality, one
    frozen base for passes 03+) must PASS under validator v2.1."""
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        build_chain(d)
        rc, out = run_validator(d)
        assert rc == 0, "consistent chain must PASS, got rc=%d: %s" % (rc, out)


@test
def mutant_frozen_base_violation_rejected():
    """Two pass-03+ receipts with DIFFERENT base_commit values must be
    REJECTED (frozen D measurement base invariant)."""
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        paths, prevs = build_chain(d)
        rewrite(paths["pass04_delta"],
                base_receipt("pass04_delta", prev=prevs["pass04_delta"],
                              base_commit="3" * 40))
        rc, out = run_validator(d)
        assert rc == 1, "frozen-base violation must be REJECTED, got rc=%d: %s" % (rc, out)
        assert "frozen D measurement base" in out, \
            "frozen-base rejection message missing: %r" % out[:400]


@test
def mutant_prev_base_mismatch_rejected():
    """previous_receipt.base_commit that disagrees with the predecessor's
    actual base_commit must be REJECTED (recorded facts must match reality)."""
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        paths, prevs = build_chain(d)
        bad_prev = dict(prevs["pass04_delta"])
        bad_prev["base_commit"] = "9" * 40
        rewrite(paths["pass04_delta"],
                base_receipt("pass04_delta", prev=bad_prev))
        rc, out = run_validator(d)
        assert rc == 1, "prev.base_commit mismatch must be REJECTED, got rc=%d: %s" % (rc, out)
        assert "actual base_commit" in out, \
            "base-mismatch rejection message missing: %r" % out[:400]


@test
def mutant_prev_path_mismatch_rejected():
    """previous_receipt.path that does not name the predecessor file must be
    REJECTED (no arbitrary linkage paths)."""
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        paths, prevs = build_chain(d)
        bad_prev = dict(prevs["pass04_delta"])
        bad_prev["path"] = "audit/receipts/fixrepo/not_the_predecessor.json"
        rewrite(paths["pass04_delta"],
                base_receipt("pass04_delta", prev=bad_prev))
        rc, out = run_validator(d)
        assert rc == 1, "prev.path mismatch must be REJECTED, got rc=%d: %s" % (rc, out)
        assert "predecessor file" in out, \
            "path-mismatch rejection message missing: %r" % out[:400]


@test
def mutant_prev_bad_source_rejected():
    """previous_receipt.source with an unknown form must be REJECTED."""
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        paths, prevs = build_chain(d)
        bad_prev = dict(prevs["pass04_delta"])
        bad_prev["source"] = "imaginary"
        rewrite(paths["pass04_delta"],
                base_receipt("pass04_delta", prev=bad_prev))
        rc, out = run_validator(d)
        assert rc == 1, "prev.source=imaginary must be REJECTED, got rc=%d: %s" % (rc, out)
        assert "known form" in out, \
            "bad-source rejection message missing: %r" % out[:400]


# --- real harness gate tests (temp git repos; the actual run_pass.py runs) ---

def _git(repo, *a):
    p = subprocess.run(["git", *a], cwd=str(repo), capture_output=True,
                       text=True, timeout=120)
    assert p.returncode == 0, "git %s failed: %s" % (" ".join(a), p.stderr[:200])
    return p.stdout


def _make_repo(td, branch="main"):
    repo = Path(td) / "repo"
    repo.mkdir()
    _git(repo, "init", "-b", branch)
    _git(repo, "config", "user.email", "neg@tests.local")
    _git(repo, "config", "user.name", "neg-tests")
    (repo / "seed.txt").write_text("seed\n", encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", "seed")
    head = _git(repo, "rev-parse", "HEAD").strip()
    return repo, head


def _run_runner03(repo, ev, expect_base):
    return subprocess.run(
        [sys.executable, str(RUNNER), "--pass", "03",
         "--repo", "szl-verified-frontier",
         "--evidence-dir", str(ev),
         "--expect-base", expect_base],
        cwd=str(repo), capture_output=True, text=True, timeout=300)


@test
def runner_refuses_missing_expect_base():
    """The harness must refuse pass03 without --expect-base (never self-freeze
    a base from an unverified HEAD)."""
    with tempfile.TemporaryDirectory() as td:
        repo, head = _make_repo(td)
        ev = Path(td) / "ev"
        ev.mkdir()
        p = subprocess.run(
            [sys.executable, str(RUNNER), "--pass", "03",
             "--repo", "szl-verified-frontier",
             "--evidence-dir", str(ev)],
            cwd=str(repo), capture_output=True, text=True, timeout=300)
        out = p.stdout + p.stderr
        assert p.returncode != 0, "missing --expect-base must be refused"
        assert "expect-base" in out, "refusal must name --expect-base; got: %r" % out[:200]


@test
def runner_refuses_head_mismatch():
    """HEAD != --expect-base must be refused (no freezing an unverified base)."""
    with tempfile.TemporaryDirectory() as td:
        repo, head = _make_repo(td)
        ev = Path(td) / "ev"
        ev.mkdir()
        expect = "a" * 40
        assert expect != head, "test bug: expect-base must differ from the fixture HEAD"
        p = _run_runner03(repo, ev, expect)
        out = p.stdout + p.stderr
        assert p.returncode != 0, "HEAD/--expect-base mismatch must be refused"
        assert "expect-base" in out, "refusal must name --expect-base; got: %r" % out[:200]


@test
def runner_refuses_non_main_branch():
    """Passes 03-10 must refuse to run on a non-main checkout."""
    with tempfile.TemporaryDirectory() as td:
        repo, head = _make_repo(td)
        _git(repo, "checkout", "-b", "feature")
        ev = Path(td) / "ev"
        ev.mkdir()
        p = _run_runner03(repo, ev, head)
        out = p.stdout + p.stderr
        assert p.returncode != 0, "non-main checkout must be refused"
        assert "'main'" in out, "refusal must name the main-branch rule; got: %r" % out[:200]


@test
def runner_refuses_dirty_tree():
    """A dirty pre-run worktree must be refused."""
    with tempfile.TemporaryDirectory() as td:
        repo, head = _make_repo(td)
        (repo / "dirt.txt").write_text("dirt\n", encoding="utf-8")
        ev = Path(td) / "ev"
        ev.mkdir()
        p = _run_runner03(repo, ev, head)
        out = p.stdout + p.stderr
        assert p.returncode != 0, "dirty pre-run tree must be refused"
        assert "dirty" in out, "refusal must name dirt; got: %r" % out[:200]


@test
def runner_refuses_existing_staged_receipt():
    """An already-present receipt in the evidence dir must be refused
    (append-only)."""
    with tempfile.TemporaryDirectory() as td:
        repo, head = _make_repo(td)
        ev = Path(td) / "ev"
        ev.mkdir()
        (ev / "pass03_language_fail_closed.json").write_text("{}", encoding="utf-8")
        p = _run_runner03(repo, ev, head)
        out = p.stdout + p.stderr
        assert p.returncode != 0, "existing receipt must be refused"
        assert "append-only" in out, "refusal must name append-only; got: %r" % out[:200]


def _load_runner_module():
    spec = importlib.util.spec_from_file_location("run_pass_neg", RUNNER)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@test
def finish_pass_writes_no_receipt_when_post_run_tree_dirty():
    """Kimi PR13 NO-GO lock: a dirty post-run tree MUST block issuance even
    when every other required check is green. Exercises the REAL finish_pass."""
    mod = _load_runner_module()
    with tempfile.TemporaryDirectory() as td:
        repo, head = _make_repo(td)
        ev = (Path(td) / "ev").resolve()
        ev.mkdir()
        ctx = {"progress": mod.Progress(ev / "pass03_language_fail_closed.progress.jsonl"),
               "name": "pass03_language_fail_closed",
               "receipt_path": ev / "pass03_language_fail_closed.json",
               "base_commit": head,
               "prev": {"path": "evidence/x.json", "sha256": "0" * 64,
                        "base_commit": "1" * 40, "all_ok": True,
                        "source": "staged_external"}}
        args = types.SimpleNamespace(repo="szl-verified-frontier")
        checks = [mod.gate("probe_ok", True, "green control check")]
        (repo / "dirt.txt").write_text("dirt\n", encoding="utf-8")
        old = os.getcwd()
        os.chdir(str(repo))
        try:
            rc = mod.finish_pass(ctx, args, list(checks), {})
        finally:
            os.chdir(old)
        assert rc == 1, "dirty post-run tree must fail the pass (rc=1), got rc=%r" % rc
        assert not ctx["receipt_path"].exists(), \
            "FAIL-CLOSED VIOLATION: a receipt was written despite a dirty post-run tree"


@test
def finish_pass_control_clean_tree_writes_green_receipt():
    """Control: a clean post-run tree with all checks green yields a receipt
    whose tree gate is present and required."""
    mod = _load_runner_module()
    with tempfile.TemporaryDirectory() as td:
        repo, head = _make_repo(td)
        ev = (Path(td) / "ev").resolve()
        ev.mkdir()
        ctx = {"progress": mod.Progress(ev / "pass03_language_fail_closed.progress.jsonl"),
               "name": "pass03_language_fail_closed",
               "receipt_path": ev / "pass03_language_fail_closed.json",
               "base_commit": head,
               "prev": {"path": "evidence/x.json", "sha256": "0" * 64,
                        "base_commit": "1" * 40, "all_ok": True,
                        "source": "staged_external"}}
        args = types.SimpleNamespace(repo="szl-verified-frontier")
        checks = [mod.gate("probe_ok", True, "green control check")]
        old = os.getcwd()
        os.chdir(str(repo))
        try:
            rc = mod.finish_pass(ctx, args, list(checks), {})
        finally:
            os.chdir(old)
        assert rc == 0, "clean control must issue a receipt, got rc=%r" % rc
        doc = json.loads(ctx["receipt_path"].read_text(encoding="utf-8"))
        assert doc["all_ok"] is True, "control receipt must be all_ok"
        tg = [c for c in doc["checks"] if c["name"] == "tree_unchanged_after_run"]
        assert len(tg) == 1 and tg[0]["required"] is True and tg[0]["ok"] is True, \
            "tree gate must be present, required, and green in the control receipt"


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
