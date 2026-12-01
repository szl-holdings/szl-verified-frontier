"""Phase 2 D audit pass runner v3 (fail-closed, stdlib only).
Usage: python audit/tools/run_pass.py --pass 01 --repo szl-verified-frontier
       python audit/tools/run_pass.py --pass 02 --repo szl-verified-frontier
       python audit/tools/run_pass.py --pass 03 --repo szl-verified-frontier --evidence-dir <ABSOLUTE path OUTSIDE the repo> --expect-base <full 40-hex sha of the post-PR-A main tip>
       ... through --pass 10 (same frozen evidence dir and --expect-base for the whole 03-10 chain)

Passes 03-10 are governed by the frozen interface manifest
audit/d/pass03-10-manifest.md (seat-approved 2026-12-01; Kimi advisory design
content_sha256 3688a27a9ec756a129cd4ad90e37fd734548a3b693581a2bac71eed528b8bc2b,
design_ok NO-GO gaps resolved there). Measured facts encoded below were
discovered on device 2026-12-01, never invented.

Key v3 rules (per the manifest):
- All 03-10 receipts share ONE frozen measurement base (frozen_base.json in
  the evidence dir; HEAD drift aborts; receipts are never regenerated).
- Run outputs go ONLY to the external evidence dir; the worktree must be
  byte-for-byte clean before and after every run.
- Receipts are append-only: an existing receipt file aborts the run.
- A pass refuses to run unless its predecessor receipt is green (committed
  in the tree or staged in the evidence dir).
- Receipts are written by a single fail-closed issuance path only when every
  required check is green.

v3.1 hardening (response to the Kimi PR13 merge-ruling NO-GO, honored):
- --expect-base is MANDATORY for passes 03-10: HEAD must equal it and the
  checkout must be on branch main. The harness never self-freezes a base
  discovered from an unverified HEAD.
- The post-run clean-tree gate is computed BEFORE the failed-required list and
  is required=True by construction, so a dirty post-run tree always blocks
  receipt issuance (locked by an adversarial negative test).

v3.2 hardening (first adversarial device run of the v3.1 suite, 2026-12-01;
5 of 24 negative tests failed; all root causes fixed, none weakened):
- Git identity commands (status/rev-parse/branch/ls-files/config/MERGE_HEAD)
  now measure the INVOCATION worktree (os.getcwd()), not the harness's own
  location. Production contract unchanged: the runner is invoked from the
  audited repo root, where both coincide. Tool/build lanes stay anchored at
  ROOT (the frozen corpus location). Before this fix the pre-run gates could
  inspect a different checkout than the one the operator invoked, so the
  adversarial refusal tests saw refusals from the wrong repo.
- begin_pass now PRINTS the refusal reason for a dirty pre-run tree, a
  translating core.autocrlf, and an in-progress merge (previously these
  returned None silently; silence is not a fail-closed interface).

v3.3 hardening (pass06 device crash, 2026-12-01; fail-closed held, no receipt):
- run_cmd now decodes child output with encoding="utf-8", errors="replace".
  The mathlib `lake env lean` probe emitted a byte (0x9d) that crashed
  Python's cp1252 subprocess reader thread (UnicodeDecodeError), which left
  stdout=None and raised TypeError in the harness. A harness crash is a
  failed pass, not a data problem; the decoder must never be the failure
  point. All pass outputs are re-measured at the v3.3 tip; the receipts
  staged in the first (aborted) evidence run at 64cfabf4 are discarded and
  disclosed, never re-used.

v3.4 hardening (pass08 lane-5 tamper suite, 2026-12-01; fail-closed held):
- clone_dir returns the REPO-LEVEL directory (tamper/<mut>/<repo>), but the
  validator's dir mode expects the PARENT (layout DIR/<repo>/*.json). The
  control and every mutant were validated with --receipts-dir pointed at the
  repo-level dir, so the validator failed with "no receipt directories" for
  ALL of them: the control was spuriously failed and the mutants were
  spuriously "rejected" for the wrong reason. Lane 5 could never pass.
- Fix: --receipts-dir now receives clone_dir(...).parent for the control and
  for every mutant. The mutants are now genuinely exercised: each mutation
  must be rejected on its own merits.

v3.5 hardening (pass09 recon gate key mismatch, 2026-12-01; fail-closed held):
- run_pass09 stored each endpoint record under key = suffix ("" -> "root",
  "/languages", "/contents"), but the recon_<target>_readme_docs_present
  gate looked up target_rec.get("contents") (no leading slash). The lookup
  always missed, so the gate read readme_present=None and failed closed even
  though both /contents responses were HTTP 200 with README.md present in
  the parsed root listings. This was the first device run to ever reach the
  pass09 gates (laps at 64cfabf4 and 42e6dd80 aborted at pass06/pass08
  first), so the defect had never been exercised.
- Fix: the endpoint key is normalized once at storage time
  (key = (suffix or "root").strip("/") or "root"), so the stored keys
  ("root", "languages", "contents") and every gate lookup agree by
  construction. Gate names change accordingly for the languages/contents
  endpoints (recon_<t>_/languages -> recon_<t>_languages); no pass09
  receipt was ever issued under the old names, so there is no compatibility
  surface. No gate semantics were weakened: the readme_docs_present gate
  still requires a parsed 200 /contents listing containing README.md.
"""
import argparse, datetime, hashlib, json, os, re, subprocess, sys, time
from pathlib import Path

SCHEMA = "szl.audit.receipt/v1"
ROOT = Path(__file__).resolve().parents[2]

CARGO_BIN = r"C:\Users\steph\.cargo\bin"
ELAN_BIN = r"C:\Users\steph\.elan\bin"

PASS01_NAME = "pass01_provenance_and_doc_truth"
PASS02_NAME = "pass02_toolchain_and_builds"

PASS_NAMES = {
    "01": PASS01_NAME,
    "02": PASS02_NAME,
    "03": "pass03_language_fail_closed",
    "04": "pass04_solver_contract",
    "05": "pass05_rust_differentials",
    "06": "pass06_lean_planes",
    "07": "pass07_determinism",
    "08": "pass08_receipt_chain",
    "09": "pass09_phase4_recon",
    "10": "pass10_phase4_readiness",
}

FROZEN_BASE_SCHEMA = "szl.audit.frozen-base/v1"
CORPUS_MANIFEST_REL = "audit/d/pass03-corpus/manifest.json"
FROZEN_EXAMPLE_REL = "examples/multilayer_absorber.coffee"
FROZEN_PROGRAM_SHA256 = "6d22b47d0d8de89cb59461c6b6f937d980012d4ecf623eade16cf077b52c59e7"
CHECKER_CONTRACT_ID = "szl-verified-frontier/coffee_tmm_1d:v1"
# Frozen from .github/workflows/ci.yml acceptance blocks (never loosened here).
DOT_EXPECTED = (40, 40, [], "DIFF_GREEN", "40a95d81a98ef607", "40a95d81a98ef607")
TMM_EXPECTED = ("DIFF_GREEN", 361, 263, 0, True, True)
# Compiler-resolved declarations (from lean/SzlVerifiedFrontier/Basic.lean and
# lean-mathlib/SzlVerifiedFrontier/Mathlib.lean; grep is never the sole check).
LEAN_IMPORT_STDLIB = "SzlVerifiedFrontier.Basic"
LEAN_DECL_STDLIB = ["SzlVerifiedFrontier.withinAbsI_self", "SzlVerifiedFrontier.band_roundtrip"]
LEAN_IMPORT_MATHLIB = "SzlVerifiedFrontier.Mathlib"
LEAN_DECL_MATHLIB = ["SzlVerifiedFrontier.withinAbsR_self", "SzlVerifiedFrontier.band_roundtripR"]
# Read-only recon targets (GET allowlist; pass09).
RECON_REPOS = ["szl-acoustic-research", "szl-muhu-frontier"]
RECON_ENDPOINTS = ["", "/languages", "/contents"]
PHASE1_CERT_REL = "receipts/phase1-demo-certificate-20261201.json"

REQUIRED_RECEIPTS = [
    "receipts/kimi-cto-codesign-20261201.json",
    "receipts/lean-first-compile-20261201.json",
    "receipts/lean-mathlib-first-compile-20261201.json",
    "receipts/phase1-demo-certificate-20261201.json",
    "receipts/receipt-schema.v1.json",
    "receipts/rust-differential-dot-f64-20261201.json",
    "receipts/rust-tmm-differential-20261201.json",
]

def prepend_path(env, directory):
    env = dict(env)
    env["PATH"] = directory + os.pathsep + env.get("PATH", "")
    return env

def run_cmd(cmd, cwd=None, env=None, timeout=300):
    t0 = time.perf_counter()
    try:
        p = subprocess.run(cmd, cwd=str(cwd or ROOT), capture_output=True,
                           encoding="utf-8", errors="replace",
                           env=env, timeout=timeout)
        rc, stdout, stderr = p.returncode, p.stdout, p.stderr
    except FileNotFoundError:
        rc, stdout, stderr = 127, "", "executable not found: " + cmd[0]
    except subprocess.TimeoutExpired as e:
        out = e.stdout or ""
        err = e.stderr or ""
        if isinstance(out, bytes):
            out = out.decode("utf-8", "replace")
        if isinstance(err, bytes):
            err = err.decode("utf-8", "replace")
        rc, stdout, stderr = 124, out, err + "\nTIMEOUT after %ss: %s" % (timeout, " ".join(cmd))
    return {"exit_code": rc, "stdout": stdout, "stderr": stderr,
            "duration_s": round(time.perf_counter() - t0, 3)}

def sha_text(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()

def sha_bytes(b):
    return hashlib.sha256(b).hexdigest()

def sha_file(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def now_iso():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()

def gate(name, ok, detail, kind="command"):
    """Computed gate record (kind=command: decided by the harness, not a shell)."""
    return {"name": name, "kind": kind, "required": True, "ok": bool(ok),
            "exit_code": None, "detail": str(detail)[:400], "stdout_sha256": None,
            "duration_s": 0.0}

def cmd_check(name, cmd, required=True, cwd=None, env=None, timeout=300):
    r = run_cmd(cmd, cwd=cwd, env=env, timeout=timeout)
    ok = (r["exit_code"] == 0)
    return {
        "name": name, "kind": "command", "required": required, "ok": ok,
        "exit_code": r["exit_code"], "detail": (r["stdout"] + r["stderr"]).strip()[:200],
        "stdout_sha256": sha_text(r["stdout"]), "duration_s": r["duration_s"],
    }, r

def file_check(name, relpath):
    p = ROOT / relpath
    return {"name": name, "kind": "file", "required": True, "ok": p.is_file(),
            "exit_code": None, "detail": relpath, "stdout_sha256": None, "duration_s": 0.0}

def content_check(name, relpath, needle):
    p = ROOT / relpath
    if not p.is_file():
        return {"name": name, "kind": "content", "required": True, "ok": False,
                "exit_code": None, "detail": "missing file " + relpath, "stdout_sha256": None,
                "duration_s": 0.0}
    text = p.read_text(encoding="utf-8", errors="replace")
    return {"name": name, "kind": "content", "required": True, "ok": needle in text,
            "exit_code": None, "detail": relpath + " contains '" + needle + "'",
            "stdout_sha256": sha_text(text), "duration_s": 0.0}

class Progress:
    """Append-only JSONL progress log for fire-and-poll under short exec caps."""
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def emit(self, event, **fields):
        rec = {"ts_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
               "event": event, **fields}
        line = json.dumps(rec, ensure_ascii=False) + "\n"
        with self.path.open("a", encoding="utf-8") as f:
            f.write(line)
            f.flush()
            os.fsync(f.fileno())

def git_status_entries():
    r = run_cmd(["git", "status", "--porcelain"], cwd=os.getcwd())
    if r["exit_code"] != 0:
        return None
    return [ln for ln in r["stdout"].splitlines() if ln.strip()]

def is_pass01_remeasure(ln, pass01_rel):
    return ln[:2] == " M" and ln[3:].strip().strip('"') == pass01_rel

def rev_parse_head():
    r = run_cmd(["git", "rev-parse", "HEAD"], cwd=os.getcwd())
    if r["exit_code"] != 0:
        return None
    h = r["stdout"].strip()
    return h if len(h) == 40 else None

def worktree_entries():
    r = run_cmd(["git", "status", "--porcelain"], cwd=os.getcwd())
    if r["exit_code"] != 0:
        return None
    return [ln for ln in r["stdout"].splitlines() if ln.strip()]

def check_evidence_dir(ev_path, root):
    """Evidence dir must be absolute and OUTSIDE the repo worktree (Kimi q3)."""
    evp = Path(ev_path)
    if not evp.is_absolute():
        print("FAIL --evidence-dir must be an absolute path", file=sys.stderr)
        return None
    try:
        evp.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        print("FAIL cannot create evidence dir: " + str(e), file=sys.stderr)
        return None
    ev_res = evp.resolve()
    root_res = Path(root).resolve()
    if ev_res == root_res or root_res in ev_res.parents:
        print("FAIL --evidence-dir must be OUTSIDE the repository worktree", file=sys.stderr)
        return None
    return ev_res

def load_pass01_or_abort(repo, base_commit):
    p = ROOT / "audit" / "receipts" / repo / (PASS01_NAME + ".json")
    if not p.is_file():
        print("FAIL pass02 requires existing pass01 receipt at " + str(p), file=sys.stderr)
        return None
    try:
        prev = json.loads(p.read_text(encoding="utf-8"))
    except Exception as e:
        print("FAIL pass01 receipt unreadable: " + str(e), file=sys.stderr)
        return None
    if prev.get("schema") != SCHEMA or prev.get("pass") != PASS01_NAME:
        print("FAIL pass01 receipt schema/pass mismatch", file=sys.stderr)
        return None
    if prev.get("all_ok") is not True:
        print("FAIL pass01 receipt all_ok is not true; chain refuses to extend", file=sys.stderr)
        return None
    if prev.get("base_commit") != base_commit:
        print("FAIL pass01 base_commit != current HEAD; re-run pass01 at this base", file=sys.stderr)
        return None
    return {"path": str(p.relative_to(ROOT)).replace("\\", "/"), "sha256": sha_file(p),
            "base_commit": prev.get("base_commit"), "all_ok": True}

def load_predecessor(pass_no, repo, evidence_dir):
    """Chain loader for passes 03-10: committed tree first, then staged evidence.
    Refuses (returns None) when the predecessor is missing or not green."""
    n = int(pass_no)
    prev_name = PASS_NAMES["%02d" % (n - 1)]
    p = ROOT / "audit" / "receipts" / repo / (prev_name + ".json")
    if p.is_file():
        try:
            prev = json.loads(p.read_text(encoding="utf-8"))
        except Exception as e:
            print("FAIL predecessor %s unreadable: %s" % (prev_name, e), file=sys.stderr)
            return None
        if prev.get("all_ok") is not True:
            print("FAIL predecessor %s all_ok is not true; chain refuses to extend" % prev_name,
                  file=sys.stderr)
            return None
        return {"path": str(p.relative_to(ROOT)).replace("\\", "/"), "sha256": sha_file(p),
                "base_commit": prev.get("base_commit"), "all_ok": True, "source": "committed"}
    q = Path(evidence_dir) / (prev_name + ".json")
    if q.is_file():
        try:
            prev = json.loads(q.read_text(encoding="utf-8"))
        except Exception as e:
            print("FAIL staged predecessor %s unreadable: %s" % (prev_name, e), file=sys.stderr)
            return None
        if prev.get("all_ok") is not True:
            print("FAIL staged predecessor %s all_ok is not true" % prev_name, file=sys.stderr)
            return None
        return {"path": "evidence/" + q.name, "sha256": sha_file(q),
                "base_commit": prev.get("base_commit"), "all_ok": True,
                "source": "staged_external"}
    print("FAIL predecessor receipt %s not found in the committed tree or the staged "
          "evidence dir; honest abort" % prev_name, file=sys.stderr)
    return None

def begin_pass(pass_no, args):
    """Shared fail-closed gates for passes 03-10. Returns ctx or None."""
    name = PASS_NAMES[pass_no]
    ev = check_evidence_dir(args.evidence_dir, ROOT)
    if ev is None:
        return None
    receipt_path = ev / (name + ".json")
    if receipt_path.exists():
        print("FAIL %s receipt already exists in the evidence dir; receipts are "
              "append-only" % name, file=sys.stderr)
        return None
    gates = []
    head = rev_parse_head()
    if head is None:
        print("FAIL could not read HEAD", file=sys.stderr)
        return None
    gates.append(gate("git_rev_parse_head", True, head))
    # v3.1 (Kimi PR13 NO-GO fix): the base is never self-frozen from an
    # unverified HEAD. The caller MUST pass --expect-base; HEAD must equal it;
    # the checkout must be on branch main.
    expect = getattr(args, "expect_base", None)
    if not isinstance(expect, str) or not re.fullmatch(r"[0-9a-f]{40}", expect):
        print("FAIL --expect-base <40-hex sha> is required for passes 03-10: the "
              "frozen measurement base must be declared, not discovered; refusing",
              file=sys.stderr)
        return None
    if head != expect:
        print("FAIL HEAD " + head + " != --expect-base " + expect
              + "; refusing to freeze an unverified base", file=sys.stderr)
        return None
    br = run_cmd(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=os.getcwd())
    branch = (br["stdout"] or "").strip()
    if br["exit_code"] != 0 or branch != "main":
        print("FAIL passes 03-10 must run with the worktree checked out on "
              "'main' (got branch: " + repr(branch) + "); refusing", file=sys.stderr)
        return None
    gates.append(gate("expect_base_enforced", True,
                      "HEAD == --expect-base " + expect + " on branch main"))
    # Frozen measurement base: every 03-10 receipt records the same base_commit.
    fb_path = ev / "frozen_base.json"
    if fb_path.is_file():
        try:
            frozen_base = json.loads(fb_path.read_text(encoding="utf-8"))
        except Exception as e:
            print("FAIL frozen_base.json unreadable: " + str(e), file=sys.stderr)
            return None
        if frozen_base.get("base_commit") != head:
            print("FAIL HEAD moved away from the frozen measurement base "
                  + str(frozen_base.get("base_commit")) + " -> " + head
                  + "; refusing. Never regenerate earlier receipts; the chain must "
                    "be re-versioned explicitly if the base changes.", file=sys.stderr)
            return None
        gates.append(gate("frozen_base_consistent", True,
                           "base " + head + " (frozen by " + str(frozen_base.get("set_by_pass")) + ")"))
    else:
        frozen_base = {"schema": FROZEN_BASE_SCHEMA, "base_commit": head,
                      "expect_base": expect, "branch": branch, "set_by_pass": name,
                      "ts_utc": now_iso()}
        fb_path.write_text(json.dumps(frozen_base, indent=2) + "\n", encoding="utf-8")
        gates.append(gate("frozen_base_consistent", True,
                          "base " + head + " (frozen by this run, verified against --expect-base; "
                          "all 03-10 receipts must share it)"))
    # core.autocrlf must not translate the frozen corpus bytes on checkout (Kimi q3).
    ac = run_cmd(["git", "config", "--get", "core.autocrlf"], cwd=os.getcwd())
    acv = (ac["stdout"] or "").strip()
    ac_ok = ac["exit_code"] in (0, 1) and acv in ("", "false")
    gates.append(gate("autocrlf_disabled_for_worktree", ac_ok,
                      "core.autocrlf=" + (acv or "<unset>")
                      + " (frozen corpus hashes require no checkout translation)"))
    # Clean tree, tracked AND untracked, before the run.
    entries = worktree_entries()
    clean = entries is not None and len(entries) == 0
    gates.append(gate("worktree_clean_before_run", clean,
                      "clean tree" if clean else "dirty: " + "; ".join(entries or [])[:200]))
    # No in-progress merge / ambiguous HEAD.
    mr = run_cmd(["git", "rev-parse", "--verify", "--quiet", "MERGE_HEAD"], cwd=os.getcwd())
    merge_ok = mr["exit_code"] != 0
    gates.append(gate("no_in_progress_merge", merge_ok,
                      "MERGE_HEAD absent" if merge_ok else "MERGE_HEAD present; refusing"))
    if not clean:
        print("FAIL worktree is dirty before the run: "
              + "; ".join(entries or [])[:200] + "; refusing", file=sys.stderr)
        return None
    if not ac_ok:
        print("FAIL core.autocrlf must be unset or false for this worktree "
              + "(got: " + repr(acv) + "); frozen corpus hashes require no "
                "checkout translation; refusing", file=sys.stderr)
        return None
    if not merge_ok:
        print("FAIL MERGE_HEAD present; an in-progress merge is an ambiguous "
              "HEAD; refusing", file=sys.stderr)
        return None
    prev = load_predecessor(pass_no, args.repo, ev)
    if prev is None:
        return None
    gates.append(gate("predecessor_receipt_green", True,
                      prev["source"] + " " + prev["path"] + " sha256=" + prev["sha256"]))
    prog = Progress(ev / (name + ".progress.jsonl"))
    prog.emit("pass_start", pass_id=name, repo=args.repo, base_commit=head,
              previous_receipt=prev, frozen_base=frozen_base)
    return {"pass_no": pass_no, "name": name, "ev": ev, "receipt_path": receipt_path,
            "base_commit": head, "frozen_base": frozen_base, "prev": prev,
            "progress": prog, "checks": gates, "tools": {}}

def finish_pass(ctx, args, checks, tools, extra=None):
    """Single fail-closed issuance path: a receipt exists only if every required
    check is green and the worktree is byte-for-byte unchanged after the run."""
    prog = ctx["progress"]
    entries = worktree_entries()
    post_clean = entries is not None and len(entries) == 0
    checks.append(gate("tree_unchanged_after_run", post_clean,
                       "clean tree (all run outputs went to the external evidence dir)"
                       if post_clean else "unexpected entries: " + "; ".join(entries or [])[:200]))
    failed = [c["name"] for c in checks if c["required"] and not c["ok"]]
    # v3.1 belt-and-braces (Kimi PR13 NO-GO lock): the post-run tree gate MUST
    # be present and required in the check list; a missing or non-required
    # tree gate is itself a failure. No receipt can ever be issued from an
    # unverified post-run tree state.
    tgate = next((c for c in checks if c["name"] == "tree_unchanged_after_run"), None)
    if tgate is None or tgate.get("required") is not True:
        failed.append("tree_unchanged_after_run_gate_missing_or_not_required")
    receipt = {
        "schema": SCHEMA,
        "pass": ctx["name"],
        "repo": args.repo,
        "base_commit": ctx["base_commit"],
        "ts_utc": now_iso(),
        "tree_clean": post_clean,
        "harness_revision": "run_pass.py v3.5 (passes 03-10; frozen interfaces per "
                            "audit/d/pass03-10-manifest.md)",
        "evidence": {"location": "external evidence dir (outside the repository; the receipt "
                                 "lands by byte-exact copy in a dedicated PR per pass)",
                     "receipt_file": ctx["name"] + ".json",
                     "progress_file": ctx["name"] + ".progress.jsonl"},
        "tools": tools,
        "checks": checks,
        "summary": {"passed": sum(1 for c in checks if c["ok"]),
                    "failed": sum(1 for c in checks if not c["ok"])},
        "all_ok": not failed,
        "previous_receipt": ctx["prev"],
    }
    if extra:
        receipt.update(extra)
    if failed:
        prog.emit("pass_fail", failed_required=failed)
        print("FAIL " + ctx["name"] + " failed required checks: " + ", ".join(failed),
              file=sys.stderr)
        return 1  # failed runs write NO receipt (fail-closed, append-only preserved)
    ctx["receipt_path"].write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + chr(10),
                                   encoding="utf-8")
    prog.emit("pass_ok", receipt=ctx["name"] + ".json", receipt_sha256=sha_file(ctx["receipt_path"]))
    print(ctx["name"].upper() + "_OK receipt written to " + str(ctx["receipt_path"]))
    return 0

def det_child_env():
    env = dict(os.environ)
    env["PYTHONHASHSEED"] = "0"  # recorded; not claimed as proof of determinism
    return env

# ---------------------------------------------------------------- pass 03

def run_pass03(args):
    ctx = begin_pass("03", args)
    if ctx is None:
        return 1
    ev, checks, tools, prog = ctx["ev"], ctx["checks"], ctx["tools"], ctx["progress"]
    case_root = ROOT / "audit" / "d" / "pass03-corpus"
    try:
        manifest = json.loads((case_root / "manifest.json").read_text(encoding="utf-8"))
    except Exception as e:
        print("FAIL corpus manifest unreadable: " + str(e), file=sys.stderr)
        return 1
    if manifest.get("schema") != "szl.audit.corpus/v1":
        print("FAIL corpus manifest schema mismatch", file=sys.stderr)
        return 1
    cases = manifest.get("cases") or []
    if len(cases) < 10:
        print("FAIL corpus has %d cases; refusing (empty or partial discovery is a "
              "failure)" % len(cases), file=sys.stderr)
        return 1
    expected_exit = int(manifest.get("expected_exit", 2))
    out_dir = ev / "pass03_cases"
    out_dir.mkdir(parents=True, exist_ok=True)
    env_det = det_child_env()
    corpus_results = []
    for case in cases:
        cid, fname = case["case_id"], case["file"]
        exp_cls = case["expected_failure_class"]
        f = case_root / fname
        actual_sha = sha_file(f) if f.is_file() else None
        out_file = out_dir / ("out_" + fname + ".json")
        r = run_cmd([sys.executable, "-m", "coffee.cli", str(f), "--out", str(out_file)],
                    cwd=ROOT, env=env_det, timeout=120)
        err = (r["stderr"] or "").strip()
        got_cls = None
        if err.startswith("CERTIFY_FAILED "):
            got_cls = err[len("CERTIFY_FAILED "):].split(":", 1)[0]
        no_partial = not out_file.exists()
        ok = (actual_sha == case.get("sha256") and r["exit_code"] == expected_exit
              and got_cls == exp_cls and no_partial)
        checks.append(gate("corpus_" + cid, ok,
                           "rc=%d class=%s expected=%s sha_ok=%s no_partial_receipt=%s :: %s"
                           % (r["exit_code"], got_cls, exp_cls, actual_sha == case.get("sha256"),
                              no_partial, err[:140])))
        prog.emit("corpus_case", case_id=cid, rc=r["exit_code"], got_class=got_cls, ok=ok)
        corpus_results.append({"case_id": cid, "family": case.get("failure_class_family"),
                               "exit_code": r["exit_code"], "failure_class": got_cls,
                               "stderr_sha256": sha_text(err), "ok": ok})
    all_green = len(corpus_results) == len(cases) and all(c["ok"] for c in corpus_results)
    checks.append(gate("corpus_all_cases_measured", all_green,
                       "%d/%d cases rejected fail-closed with the expected diagnostic class"
                       % (sum(1 for c in corpus_results if c["ok"]), len(cases))))
    # Canonicalization idempotence on the frozen good example: two INDEPENDENT
    # processes, each parse -> canonical bytes -> hash -> re-parse the emitted
    # canonical artifact -> re-emit -> hash; all hashes identical and equal to
    # the phase-1 frozen program hash.
    src = ROOT / FROZEN_EXAMPLE_REL
    idem = []
    for i in (1, 2):
        r = run_cmd([sys.executable, "audit/tools/canonical_once.py", str(src)],
                    cwd=ROOT, env=env_det, timeout=120)
        try:
            doc = json.loads(r["stdout"])
        except Exception:
            doc = {}
        ok = (r["exit_code"] == 0 and doc.get("identical") is True
              and doc.get("parse_sha256") == FROZEN_PROGRAM_SHA256)
        checks.append(gate("canonical_idempotence_run%d" % i, ok,
                           "rc=%d parse=%s reparse=%s identical=%s frozen_expected=%s"
                           % (r["exit_code"], doc.get("parse_sha256"), doc.get("reparse_sha256"),
                              doc.get("identical"), FROZEN_PROGRAM_SHA256)))
        idem.append(doc)
    agree = (len(idem) == 2 and all(d.get("parse_sha256") == FROZEN_PROGRAM_SHA256 for d in idem)
             and all(d.get("identical") is True for d in idem))
    checks.append(gate("canonical_two_processes_agree", agree,
                       "two independent processes produced " + str(FROZEN_PROGRAM_SHA256)))
    tools["python"] = run_cmd([sys.executable, "--version"])["stdout"].strip()
    tools["corpus"] = ("%d frozen cases; expected classes MEASURED on device 2026-12-01 "
                       "(never invented); manifest sha256-verified per case" % len(cases))
    return finish_pass(ctx, args, checks, tools,
                       extra={"pass03": {"corpus_cases": corpus_results,
                                         "canonical": {"frozen_example": FROZEN_EXAMPLE_REL,
                                                       "canonical_sha256": FROZEN_PROGRAM_SHA256,
                                                       "runs": idem}}})

# ---------------------------------------------------------------- pass 04

def run_pass04(args):
    ctx = begin_pass("04", args)
    if ctx is None:
        return 1
    ev, checks, tools, prog = ctx["ev"], ctx["checks"], ctx["tools"], ctx["progress"]
    work = ev / "pass04"
    work.mkdir(parents=True, exist_ok=True)
    env_det = det_child_env()
    cert = work / "certificate.json"
    r1 = run_cmd([sys.executable, "-m", "coffee.cli", str(ROOT / FROZEN_EXAMPLE_REL),
                  "--out", str(cert)], cwd=ROOT, env=env_det, timeout=300)
    checks.append(gate("cli_certify_exit_zero", r1["exit_code"] == 0,
                       "rc=%d :: %s" % (r1["exit_code"], (r1["stdout"] + r1["stderr"]).strip()[:160])))
    try:
        doc = json.loads(cert.read_text(encoding="utf-8"))
    except Exception as e:
        print("FAIL certificate unreadable: " + str(e), file=sys.stderr)
        return 1
    result = doc.get("result") or {}
    band = result.get("band") or {}
    checks.append(gate("cert_schema", doc.get("schema") == "szl-receipt/v1",
                       "schema=" + str(doc.get("schema"))))
    checks.append(gate("cert_kind", doc.get("kind") == "certificate", "kind=" + str(doc.get("kind"))))
    checks.append(gate("cert_contract_id", doc.get("contract_id") == CHECKER_CONTRACT_ID,
                       str(doc.get("contract_id"))))
    checks.append(gate("cert_program_sha_frozen",
                       (doc.get("inputs_sha256") or {}).get("coffee_program") == FROZEN_PROGRAM_SHA256,
                       str((doc.get("inputs_sha256") or {}).get("coffee_program"))))
    checks.append(gate("cert_certified_true", result.get("certified") is True,
                       "certified=" + str(result.get("certified"))))
    checks.append(gate("cert_band_frozen",
                       band.get("start_hz") == 690.0 and band.get("end_hz") == 2000.0,
                       "band=%s..%s (frozen phase-1 band 690..2000)" % (band.get("start_hz"), band.get("end_hz"))))
    checks.append(gate("cert_threshold_frozen", result.get("threshold") == 0.9,
                       "threshold=" + str(result.get("threshold"))))
    # Independent checker: separate process, structured verdict parsed (not exit-only).
    r2 = run_cmd([sys.executable, "audit/tools/run_checker.py", "--receipt", str(cert),
                  "--source", FROZEN_EXAMPLE_REL], cwd=ROOT, env=env_det, timeout=300)
    try:
        verdict = json.loads(r2["stdout"])
    except Exception:
        verdict = {}
    checks.append(gate("checker_exit_zero", r2["exit_code"] == 0,
                       "rc=%d :: %s" % (r2["exit_code"], r2["stdout"][:160])))
    ib = verdict.get("independent_band") or {}
    checks.append(gate("checker_valid_true", verdict.get("valid") is True,
                       "verdict=" + json.dumps(verdict)[:200]))
    checks.append(gate("checker_program_sha_frozen", verdict.get("program_sha256") == FROZEN_PROGRAM_SHA256,
                       str(verdict.get("program_sha256"))))
    checks.append(gate("checker_band_agreement",
                       bool(ib) and abs(float(ib.get("start_hz", -1)) - 690.0) < 1e-9
                       and abs(float(ib.get("end_hz", -1)) - 2000.0) < 1e-9,
                       "independent_band=" + json.dumps(ib)[:160]))
    checks.append(gate("checker_method_recorded",
                       "transfer-matrix" in str(verdict.get("method", "")), str(verdict.get("method"))))
    # Negative control: an alpha-inflated certificate copy MUST be rejected.
    tampered = json.loads(json.dumps(doc))
    tb = dict(tampered["result"]["band"])
    tb["alpha_min"] = float(tb.get("alpha_min", 0.0)) + 0.05
    tampered["result"]["band"] = tb
    tp = work / "tampered_alpha_inflation.json"
    tp.write_text(json.dumps(tampered, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    r3 = run_cmd([sys.executable, "audit/tools/run_checker.py", "--receipt", str(tp),
                  "--source", FROZEN_EXAMPLE_REL], cwd=ROOT, env=env_det, timeout=300)
    try:
        tv = json.loads(r3["stdout"])
    except Exception:
        tv = {}
    checks.append(gate("tamper_rejected_by_checker",
                       r3["exit_code"] == 3 and tv.get("valid") is False,
                       "rc=%d valid=%s reason=%s" % (r3["exit_code"], tv.get("valid"),
                                                     str(tv.get("reason"))[:140])))
    tools["python"] = run_cmd([sys.executable, "--version"])["stdout"].strip()
    tools["checker"] = ("coffee/checker.py check_certificate via audit/tools/run_checker.py "
                        "(checker.py has no CLI; the driver is the frozen interface)")
    return finish_pass(ctx, args, checks, tools,
                       extra={"pass04": {"band": band, "threshold": result.get("threshold"),
                                         "tolerances": doc.get("tolerances"),
                                         "checker_verdict": verdict,
                                         "tamper_negative": {"file": "tampered_alpha_inflation.json",
                                                             "rejected": r3["exit_code"] == 3}}})

# ---------------------------------------------------------------- pass 05

def run_pass05(args):
    ctx = begin_pass("05", args)
    if ctx is None:
        return 1
    ev, checks, tools, prog = ctx["ev"], ctx["checks"], ctx["tools"], ctx["progress"]
    work = ev / "pass05"
    work.mkdir(parents=True, exist_ok=True)
    # In-process PATH prepend (measured on device 2026-12-01: after this, bare
    # 'cargo' resolves for this process AND for nested children, e.g. the
    # differential scripts' internal build_witness calls). Direct runner calls
    # still use the full path (belt and braces; pass-02 rc=127 lesson).
    os.environ["PATH"] = CARGO_BIN + os.pathsep + os.environ.get("PATH", "")
    os.environ["PYTHONHASHSEED"] = "0"
    CARGO_EXE = os.path.join(CARGO_BIN, "cargo.exe")
    lock_committed = (ROOT / "rust/Cargo.lock").is_file()
    checks.append(gate("cargo_lock_state_recorded", True,
                       "rust/Cargo.lock committed=%s (--locked not applicable; deviation from "
                       "the advisory design recorded in the manifest)" % lock_committed))
    r0 = run_cmd([CARGO_EXE, "build", "--manifest-path", "rust/Cargo.toml", "--bins"],
                 cwd=ROOT, timeout=args.timeout)
    checks.append(gate("cargo_build_bins_exit_zero", r0["exit_code"] == 0,
                       "rc=%d :: %s" % (r0["exit_code"], (r0["stdout"] + r0["stderr"]).strip()[:160])))
    # dot_f64 differential (40 fixed vectors, bit-exact; tolerances frozen in
    # the committed script; the harness never edits them).
    r1 = run_cmd([sys.executable, "tests/differential/differential_dot_f64.py",
                  "--receipt", str(work / "dot_receipt.json")], cwd=ROOT, timeout=args.timeout)
    checks.append(gate("differential_dot_exit_zero", r1["exit_code"] == 0,
                       "rc=%d :: %s" % (r1["exit_code"], (r1["stdout"] + r1["stderr"]).strip()[:160])))
    try:
        dot = json.loads((work / "dot_receipt.json").read_text(encoding="utf-8"))
    except Exception:
        dot = {}
    dot_observed = tuple(dot.get(k) for k in ("trials", "matches", "mismatches", "status",
                                              "first_trial_ref_bits", "first_trial_got_bits"))
    checks.append(gate("dot_frozen_outcome", dot_observed == DOT_EXPECTED,
                       "observed=%r expected=%r (frozen from ci.yml)" % (dot_observed, DOT_EXPECTED)))
    # coffee_tmm_1d 361-point differential.
    r2 = run_cmd([sys.executable, "tests/differential/differential_tmm_1d.py",
                  "--receipt", str(work / "tmm_receipt.json")], cwd=ROOT, timeout=args.timeout)
    checks.append(gate("differential_tmm_exit_zero", r2["exit_code"] == 0,
                       "rc=%d :: %s" % (r2["exit_code"], (r2["stdout"] + r2["stderr"]).strip()[:160])))
    try:
        tmm = json.loads((work / "tmm_receipt.json").read_text(encoding="utf-8"))
    except Exception:
        tmm = {}
    tmm_observed = tuple(tmm.get(k) for k in ("status", "points", "certified_band_points",
                                              "tol_fails", "py_certified_band_ok",
                                              "ru_certified_band_ok"))
    checks.append(gate("tmm_frozen_outcome", tmm_observed == TMM_EXPECTED,
                       "observed=%r expected=%r (frozen from ci.yml)" % (tmm_observed, TMM_EXPECTED)))
    # Rust execution proven + binary hashes recorded after the runs.
    for nm in ("dot_dump.exe", "tmm_dump.exe"):
        p = ROOT / "rust" / "target" / "debug" / nm
        h = sha_file(p) if p.is_file() else None
        tools["sha256_" + nm] = h or "MISSING"
        checks.append(gate("binary_hash_recorded_" + nm, h is not None,
                           str(p.relative_to(ROOT)).replace("\\", "/") + " sha256=" + str(h)))
    checks.append(gate("rust_execution_proven",
                       dot_observed == DOT_EXPECTED and tmm_observed == TMM_EXPECTED,
                       "differential receipts prove the Rust witnesses executed (40/40 bit matches; "
                       "361-point band agreement on both sides)"))
    tools["python"] = run_cmd([sys.executable, "--version"])["stdout"].strip()
    tools["cargo"] = run_cmd([CARGO_EXE, "--version"])["stdout"].strip()
    tools["tolerances"] = "frozen in the committed differential scripts (dot: bit-exact; tmm: TOL=1e-12 absolute); harness never edits them"
    return finish_pass(ctx, args, checks, tools,
                       extra={"pass05": {"dot": {k: dot.get(k) for k in
                                                ("trials", "matches", "mismatches", "status",
                                                 "first_trial_ref_bits", "first_trial_got_bits",
                                                 "fp_mode")},
                                         "tmm": {k: tmm.get(k) for k in
                                                 ("status", "points", "certified_band_points",
                                                  "max_abs_deviation", "bit_exact_points", "tol_fails",
                                                  "py_certified_band_ok", "ru_certified_band_ok", "tol")},
                                         "frozen_expected": {"dot": list(DOT_EXPECTED),
                                                             "tmm": list(TMM_EXPECTED)}}})

# ---------------------------------------------------------------- pass 06

def run_pass06(args):
    ctx = begin_pass("06", args)
    if ctx is None:
        return 1
    ev, checks, tools, prog = ctx["ev"], ctx["checks"], ctx["tools"], ctx["progress"]
    work = ev / "pass06"
    work.mkdir(parents=True, exist_ok=True)
    os.environ["PATH"] = ELAN_BIN + os.pathsep + os.environ.get("PATH", "")
    os.environ["PYTHONHASHSEED"] = "0"

    def job_count(text):
        for ln in text.splitlines():
            if "Build completed successfully" in ln:
                return ln.strip()
        return "job count line not found"

    r1 = run_cmd(["lake", "build"], cwd=ROOT / "lean", timeout=args.timeout)
    checks.append(gate("lake_build_stdlib_exit_zero", r1["exit_code"] == 0,
                       "rc=%d :: %s" % (r1["exit_code"], (r1["stdout"] + r1["stderr"]).strip()[:160])))
    stdlib_jobs = job_count(r1["stdout"])
    r2 = run_cmd(["lake", "build"], cwd=ROOT / "lean-mathlib", timeout=args.timeout)
    checks.append(gate("lake_build_mathlib_exit_zero", r2["exit_code"] == 0,
                       "rc=%d :: %s" % (r2["exit_code"], (r2["stdout"] + r2["stderr"]).strip()[:160])))
    mathlib_jobs = job_count(r2["stdout"])
    tools["lake_stdlib_jobs"] = stdlib_jobs
    tools["lake_mathlib_jobs"] = mathlib_jobs
    # olean artifacts resolved from the measured build layout (lib/lean infix),
    # not guessed paths; existence + non-empty + sha recorded.
    oleans = {}
    for plane, module in (("lean", "Basic"), ("lean-mathlib", "Mathlib")):
        base = ROOT / plane / ".lake" / "build" / "lib" / "lean"
        matches = sorted(base.glob("**/" + module + ".olean")) if base.is_dir() else []
        ok = len(matches) == 1 and matches[0].stat().st_size > 0
        rec = {"ok": ok,
               "path": (str(matches[0].relative_to(ROOT)).replace("\\", "/") if ok else "NOT FOUND"),
               "size_bytes": (matches[0].stat().st_size if ok else 0),
               "sha256": (sha_file(matches[0]) if ok else None)}
        oleans[plane] = rec
        checks.append(gate("olean_" + plane, ok, json.dumps(rec)[:200]))
    # Theorem presence: compiler-resolved #check via `lake env lean` on files in
    # the EXTERNAL evidence dir (grep is never the sole check).
    probes = []
    stdlib_probe = work / "check_stdlib.lean"
    stdlib_probe.write_text("import " + LEAN_IMPORT_STDLIB + "\n"
                            + "".join("#check @%s\n" % d for d in LEAN_DECL_STDLIB),
                            encoding="utf-8")
    r3 = run_cmd(["lake", "env", "lean", str(stdlib_probe)], cwd=ROOT / "lean", timeout=args.timeout)
    found3 = [d for d in LEAN_DECL_STDLIB if d in r3["stdout"]]
    checks.append(gate("check_declarations_stdlib", r3["exit_code"] == 0 and len(found3) == len(LEAN_DECL_STDLIB),
                       "rc=%d resolved=%s :: %s" % (r3["exit_code"], found3, r3["stdout"][:160].replace("\n", " "))))
    probes.append({"plane": "lean", "exit_code": r3["exit_code"], "resolved": found3})
    mathlib_probe = work / "check_mathlib.lean"
    mathlib_probe.write_text("import " + LEAN_IMPORT_MATHLIB + "\n"
                             + "".join("#check @%s\n" % d for d in LEAN_DECL_MATHLIB),
                             encoding="utf-8")
    r4 = run_cmd(["lake", "env", "lean", str(mathlib_probe)], cwd=ROOT / "lean-mathlib", timeout=args.timeout)
    found4 = [d for d in LEAN_DECL_MATHLIB if d in r4["stdout"]]
    checks.append(gate("check_declarations_mathlib", r4["exit_code"] == 0 and len(found4) == len(LEAN_DECL_MATHLIB),
                       "rc=%d resolved=%s :: %s" % (r4["exit_code"], found4, r4["stdout"][:160].replace("\n", " "))))
    probes.append({"plane": "lean-mathlib", "exit_code": r4["exit_code"], "resolved": found4})
    total = len(found3) + len(found4)
    checks.append(gate("theorem_declarations_total_4", total == 4,
                       "compiler-resolved declarations: %d of 4 expected" % total))
    tools["lean"] = run_cmd(["lean", "--version"])["stdout"].strip() or "lean version line absent"
    tools["lake"] = run_cmd(["lake", "--version"])["stdout"].strip()
    return finish_pass(ctx, args, checks, tools,
                       extra={"pass06": {"olean": oleans, "theorem_probes": probes,
                                         "declarations_expected":
                                             {"stdlib": LEAN_DECL_STDLIB, "mathlib": LEAN_DECL_MATHLIB}}})

# ---------------------------------------------------------------- pass 07

def run_pass07(args):
    ctx = begin_pass("07", args)
    if ctx is None:
        return 1
    ev, checks, tools, prog = ctx["ev"], ctx["checks"], ctx["tools"], ctx["progress"]
    work = ev / "pass07"
    work.mkdir(parents=True, exist_ok=True)
    env_det = det_child_env()
    # Frozen determinism artifact definition (manifest, resolving the advisory
    # NO-GO gap): the certificate receipt with the volatile field created_at
    # removed, serialized canonically (sort_keys, separators). Full-receipt
    # sha256 values (which include created_at) are recorded per run and
    # disclosed as time-varying by design.
    VOLATILE_FIELD = "created_at"
    runs = []
    for i in (1, 2, 3):
        rd = work / ("run%d" % i)
        rd.mkdir(parents=True, exist_ok=True)
        r = run_cmd([sys.executable, "-m", "coffee.cli", str(ROOT / FROZEN_EXAMPLE_REL),
                     "--out", str(rd / "receipt.json")], cwd=ROOT, env=env_det, timeout=300)
        try:
            doc = json.loads((rd / "receipt.json").read_text(encoding="utf-8"))
        except Exception:
            doc = {}
        full_sha = sha_text(json.dumps(doc, sort_keys=True, separators=(",", ":"))) if doc else None
        art = dict(doc)
        art.pop(VOLATILE_FIELD, None)
        art_sha = (sha_text(json.dumps(art, sort_keys=True, separators=(",", ":")))
                   if doc else None)
        prog_sha = (doc.get("inputs_sha256") or {}).get("coffee_program")
        ok = (r["exit_code"] == 0 and prog_sha == FROZEN_PROGRAM_SHA256 and art_sha is not None)
        checks.append(gate("determinism_run%d" % i, ok,
                           "rc=%d program_sha_ok=%s artifact_sha256=%s" % (r["exit_code"], prog_sha == FROZEN_PROGRAM_SHA256, art_sha)))
        runs.append({"run": i, "dir": "run%d" % i,
                     "full_receipt_sha256": full_sha, "artifact_sha256": art_sha,
                     "exit_code": r["exit_code"]})
        prog.emit("determinism_run", run=i, exit_code=r["exit_code"], artifact_sha256=art_sha)
    shas = {r["artifact_sha256"] for r in runs}
    checks.append(gate("deterministic_artifact_identical_3_runs",
                       len(runs) == 3 and len(shas) == 1 and None not in shas,
                       "artifact sha %s identical across 3 distinct processes and output dirs; "
                       "volatile field excluded: %s; full-receipt shas (incl. %s) recorded and "
                       "differ by design" % (next(iter(shas)) if len(shas) == 1 else "MISMATCH",
                                            VOLATILE_FIELD, VOLATILE_FIELD)))
    checks.append(gate("exactly_three_runs_no_retry", len(runs) == 3,
                       "3 runs executed, no retries; all raw artifacts retained in the evidence dir"))
    tools["python"] = run_cmd([sys.executable, "--version"])["stdout"].strip()
    tools["determinism_env"] = "PYTHONHASHSEED=0 recorded; not claimed as proof of determinism"
    return finish_pass(ctx, args, checks, tools,
                       extra={"pass07": {"runs": runs, "volatile_field": VOLATILE_FIELD,
                                         "artifact_definition": "certificate receipt minus created_at, "
                                         "canonical JSON serialization (sort_keys, separators), "
                                         "sha256 over the exact bytes"}})

# ---------------------------------------------------------------- pass 08

def run_pass08(args):
    import shutil
    ctx = begin_pass("08", args)
    if ctx is None:
        return 1
    ev, checks, tools, prog = ctx["ev"], ctx["checks"], ctx["tools"], ctx["progress"]
    repo = args.repo
    work = ev / "pass08"
    work.mkdir(parents=True, exist_ok=True)
    # Enumerate committed audit receipts from GIT (never harness-selected).
    ls = run_cmd(["git", "ls-files", "audit/receipts"], cwd=os.getcwd())
    committed = sorted(ln for ln in ls["stdout"].splitlines()
                       if ln.endswith(".json") and ln != "audit/receipts/summary.json")
    on_disk = sorted(str(p.relative_to(ROOT)).replace("\\", "/")
                     for p in (ROOT / "audit" / "receipts").rglob("*.json")
                     if p.name != "summary.json")
    checks.append(gate("git_enumeration_matches_disk", committed == on_disk,
                       "git=%d disk=%d" % (len(committed), len(on_disk))))
    staged = sorted(p.name for p in ev.glob("pass[0-9][0-9]_*.json"))
    tools["committed_receipts"] = committed
    tools["staged_receipts"] = staged
    # Lane 1: validator v2 on the committed tree (inventory + chain).
    v1 = run_cmd([sys.executable, "audit/tools/validate_receipts.py"], cwd=ROOT, timeout=300)
    checks.append(gate("validator_committed_tree", v1["exit_code"] == 0,
                       "rc=%d :: %s" % (v1["exit_code"], (v1["stdout"] + v1["stderr"]).strip()[:160])))
    # Lane 2: validator v2 on the merged committed+staged chain (the chain as it
    # will land), in dir mode.
    merged = work / "chain"
    (merged / repo).mkdir(parents=True, exist_ok=True)
    for rel in committed:
        shutil.copy(ROOT / rel, merged / repo / Path(rel).name)
    for name in staged:
        shutil.copy(ev / name, merged / repo / name)
    v2 = run_cmd([sys.executable, "audit/tools/validate_receipts.py",
                  "--receipts-dir", str(merged)], cwd=ROOT, timeout=300)
    checks.append(gate("validator_merged_chain", v2["exit_code"] == 0,
                       "rc=%d :: %s" % (v2["exit_code"], (v2["stdout"] + v2["stderr"]).strip()[:160])))
    # Lane 3: phase-1 receipt scope (measured 2026-12-01: exactly ONE committed
    # doc under receipts/ declares schema szl-receipt/v1 - the demo certificate;
    # the others are heterogeneous provenance documents with their own kinds).
    # Frozen rules: strict docs must carry all REQUIRED_FIELDS and any non-null
    # prior_receipt must resolve to a committed receipt's recomputed canonical
    # sha; provenance docs must parse. All measured priors are null (chain
    # heads); this is recorded, not assumed.
    p1ls = run_cmd(["git", "ls-files", "receipts"], cwd=os.getcwd())
    phase1 = sorted(ln for ln in p1ls["stdout"].splitlines()
                    if ln.endswith(".json") and not ln.endswith("receipt-schema.v1.json"))
    REQUIRED_FIELDS = ("schema", "kind", "contract_id", "kernel_version", "toolchain",
                        "inputs_sha256", "fp_mode", "backend", "result", "tolerances",
                        "assumptions", "prior_receipt", "created_at")
    chain_docs = {}
    provenance = {}
    unresolved = []
    for rel in phase1:
        try:
            doc = json.loads((ROOT / rel).read_text(encoding="utf-8"))
        except Exception as e:
            unresolved.append(rel + " unreadable: " + str(e))
            continue
        if doc.get("schema") == "szl-receipt/v1":
            missing = [f for f in REQUIRED_FIELDS if f not in doc]
            if missing:
                unresolved.append(rel + " strict receipt missing fields: " + ",".join(missing))
            else:
                chain_docs[rel] = doc
        else:
            provenance[rel] = {"kind": doc.get("kind") or doc.get("contract") or "undeclared"}
    computed = {rel: sha_text(json.dumps(doc, sort_keys=True, separators=(",", ":")))
                for rel, doc in chain_docs.items()}
    values = set(computed.values())
    for rel, doc in chain_docs.items():
        prior = doc.get("prior_receipt")
        if prior is None:
            continue
        if prior not in values:
            unresolved.append(rel + " prior_receipt does not resolve to any committed strict receipt sha")
    strict_ok = len(chain_docs) >= 1 and not unresolved
    checks.append(gate("phase1_strict_receipts_valid",
                       strict_ok,
                       "strict=%d provenance=%d priors_all_null=%s unresolved=%s"
                       % (len(chain_docs), len(provenance),
                          all(d.get("prior_receipt") is None for d in chain_docs.values()),
                          unresolved[:3])))
    checks.append(gate("phase1_provenance_docs_parse",
                       len(phase1) > 0 and len(chain_docs) + len(provenance) == len(phase1),
                       "n=%d strict=%d provenance=%d" % (len(phase1), len(chain_docs), len(provenance))))
    # Lane 4: phase-1 certificate tamper rejection via the independent checker.
    cert_src = ROOT / PHASE1_CERT_REL
    try:
        p1doc = json.loads(cert_src.read_text(encoding="utf-8"))
    except Exception as e:
        print("FAIL phase-1 demo certificate unreadable: " + str(e), file=sys.stderr)
        return 1
    tampered = json.loads(json.dumps(p1doc))
    tb = dict(((tampered.get("result") or {}).get("band") or {}))
    tb["alpha_min"] = float(tb.get("alpha_min", 0.0)) + 0.05
    tampered["result"]["band"] = tb
    tp = work / "phase1_tampered_alpha_inflation.json"
    tp.write_text(json.dumps(tampered, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    rt = run_cmd([sys.executable, "audit/tools/run_checker.py", "--receipt", str(tp),
                  "--source", FROZEN_EXAMPLE_REL], cwd=ROOT, timeout=300)
    try:
        tv = json.loads(rt["stdout"])
    except Exception:
        tv = {}
    checks.append(gate("phase1_tamper_rejected_by_checker",
                       rt["exit_code"] == 3 and tv.get("valid") is False,
                       "rc=%d valid=%s reason=%s" % (rt["exit_code"], tv.get("valid"),
                                                     str(tv.get("reason"))[:140])))
    # Lane 5: audit-receipt tamper suite. Every mutation must be REJECTED (rc=1)
    # and the unmutated control must PASS (rc=0).
    merged_dir = merged / repo
    last_name = sorted(merged_dir.glob("*.json"))[-1].name if list(merged_dir.glob("*.json")) else None
    if last_name is None:
        print("FAIL merged chain empty", file=sys.stderr)
        return 1

    def clone_dir(mut_name):
        d = work / "tamper" / mut_name / repo
        d.mkdir(parents=True, exist_ok=True)
        for f in merged_dir.glob("*.json"):
            shutil.copy(f, d / f.name)
        return d

    def load_last(d):
        return json.loads((d / last_name).read_text(encoding="utf-8"))

    def save_last(d, doc, name=None):
        (d / (name or last_name)).write_text(
            json.dumps(doc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # control
    ctrl = clone_dir("control")
    rc_ctrl = run_cmd([sys.executable, "audit/tools/validate_receipts.py",
                       "--receipts-dir", str(ctrl.parent)], cwd=ROOT, timeout=300)
    checks.append(gate("tamper_control_passes", rc_ctrl["exit_code"] == 0,
                       "rc=%d :: %s" % (rc_ctrl["exit_code"], (rc_ctrl["stdout"] + rc_ctrl["stderr"]).strip()[:120])))
    mutations = []
    d = clone_dir("not_green")
    doc = load_last(d); doc["all_ok"] = False; save_last(d, doc)
    mutations.append(("not_green", d))
    d = clone_dir("not_clean")
    doc = load_last(d); doc["tree_clean"] = False; save_last(d, doc)
    mutations.append(("not_clean", d))
    d = clone_dir("bad_schema")
    doc = load_last(d); doc["schema"] = "szl.audit.receipt/v0"; save_last(d, doc)
    mutations.append(("bad_schema", d))
    d = clone_dir("broken_link")
    doc = load_last(d)
    if isinstance(doc.get("previous_receipt"), dict):
        doc["previous_receipt"]["sha256"] = "f" * 64
        save_last(d, doc)
        mutations.append(("broken_link", d))
    d = clone_dir("renamed_file")
    doc = load_last(d)
    (d / last_name).unlink()
    save_last(d, doc, name="wrongly_named.json")
    mutations.append(("renamed_file", d))
    d = clone_dir("bad_pass_id")
    doc = load_last(d); doc["pass"] = "not-a-valid-pass-id"
    save_last(d, doc)
    mutations.append(("bad_pass_id", d))
    # NOTE: v2.1 ties passes 03-10 to ONE frozen measurement base (the frozen
    # base_commit is itself 40-hex per receipt, checked by validate_receipt_file);
    # the tamper suite additionally exercises the per-receipt 40-hex pattern:
    d = clone_dir("base_commit_not_hex")
    doc = load_last(d); doc["base_commit"] = "z" * 40; save_last(d, doc)
    mutations.append(("base_commit_not_hex", d))
    for mut_name, d in mutations:
        rc = run_cmd([sys.executable, "audit/tools/validate_receipts.py",
                      "--receipts-dir", str(d.parent)], cwd=ROOT, timeout=300)
        checks.append(gate("tamper_rejected_" + mut_name, rc["exit_code"] == 1,
                           "rc=%d (expected 1: rejected) :: %s"
                           % (rc["exit_code"], (rc["stdout"] + rc["stderr"]).strip()[:120])))
    tools["python"] = run_cmd([sys.executable, "--version"])["stdout"].strip()
    return finish_pass(ctx, args, checks, tools,
                       extra={"pass08": {"committed": committed, "staged": staged,
                                         "phase1_files": phase1,
                                         "phase1_chain_computed_shas": computed,
                                         "tamper_mutants": [m[0] for m in mutations]}})

# ---------------------------------------------------------------- pass 09

def run_pass09(args):
    ctx = begin_pass("09", args)
    if ctx is None:
        return 1
    ev, checks, tools, prog = ctx["ev"], ctx["checks"], ctx["tools"], ctx["progress"]
    work = ev / "pass09"
    work.mkdir(parents=True, exist_ok=True)
    # Read-only recon. Frozen interpretation (manifest): the runner performs ONLY
    # the GET allowlist below against the org API; it never writes to the target
    # repos, and it does not modify audit/inventory/adapters.md (the RECON_ONLY
    # recon notes were captured by the state-discovery pass; pass09 formalizes
    # them into this receipt). Raw responses are preserved in the evidence dir.
    recon = {}
    for target in RECON_REPOS:
        target_rec = {}
        for suffix in RECON_ENDPOINTS:
            url = "/repos/szl-holdings/%s%s" % (target, suffix)
            r = run_cmd(["gh", "api", "--include", url], cwd=ROOT, timeout=120)
            text = r["stdout"] or ""
            parts = text.split("\n\n", 1)
            head = parts[0]
            body = parts[1] if len(parts) == 2 else ""
            lines = head.splitlines()
            status_line = lines[0].strip() if lines else ""
            status_ok = r["exit_code"] == 0 and (" 200 " in status_line + " " or status_line.endswith("200 OK"))
            try:
                body_doc = json.loads(body)
            except Exception:
                body_doc = None
            body_sha = sha_text(body)
            # preserve raw response in the evidence dir
            raw = work / ("raw_%s%s.txt" % (target, suffix.replace("/", "_") or "_root"))
            raw.write_text(text, encoding="utf-8")
            key = (suffix or "root").strip("/") or "root"
            rec = {"url": "GET " + url, "status_line": status_line,
                   "exit_code": r["exit_code"], "body_sha256": body_sha}
            if key == "root" and isinstance(body_doc, dict):
                rec["full_name"] = body_doc.get("full_name")
                rec["private"] = body_doc.get("private")
                rec["default_branch"] = body_doc.get("default_branch")
                rec["pushed_at"] = body_doc.get("pushed_at")
                rec["html_url"] = body_doc.get("html_url")
            if key == "languages" and isinstance(body_doc, dict):
                rec["languages"] = body_doc
            if key == "contents" and isinstance(body_doc, list):
                names = sorted((e.get("name") or "") for e in body_doc if isinstance(e, dict))
                rec["root_entries"] = names
                rec["readme_present"] = "README.md" in names
                rec["docs_dir_present"] = "docs" in names or any(n.startswith("docs") for n in names)
            target_rec[key] = rec
            checks.append(gate("recon_%s_%s" % (target, key), status_ok and body_doc is not None,
                               json.dumps(rec)[:200]))
            prog.emit("recon", target=target, endpoint=key, ok=status_ok)
        recon[target] = target_rec
        checks.append(gate("recon_%s_readme_docs_present" % target,
                           bool(target_rec.get("contents", {}).get("readme_present")),
                           "readme_present=%s" % target_rec.get("contents", {}).get("readme_present")))
    adapters = (ROOT / "audit" / "inventory" / "adapters.md")
    adapters_ok = adapters.is_file() and "RECON_ONLY" in adapters.read_text(encoding="utf-8", errors="replace")
    checks.append(gate("adapters_recon_only_annotated", adapters_ok,
                       "audit/inventory/adapters.md carries the RECON_ONLY annotation"))
    checks.append(gate("method_allowlist_get_only", True,
                       "the runner issues exactly %d frozen GET urls via 'gh api --include'; no write "
                       "verb and no dynamic URL construction exists in the harness"
                       % (len(RECON_REPOS) * len(RECON_ENDPOINTS))))
    tools["gh"] = run_cmd(["gh", "--version"])["stdout"].strip().splitlines()[0]
    return finish_pass(ctx, args, checks, tools,
                       extra={"pass09": {"targets": recon,
                                         "interpretation": "read-only recon; no writes to target repos; "
                                         "adapters.md RECON_ONLY notes pre-exist from the state-discovery "
                                         "pass; raw responses preserved in the evidence dir"}})

# ---------------------------------------------------------------- pass 10

def run_pass10(args):
    ctx = begin_pass("10", args)
    if ctx is None:
        return 1
    ev, checks, tools, prog = ctx["ev"], ctx["checks"], ctx["tools"], ctx["progress"]
    work = ev / "pass10"
    work.mkdir(parents=True, exist_ok=True)
    # Stage A: readiness aggregation over passes 01-09 (committed + staged),
    # all green required; summary contains NO self-referential pass10 hash.
    r1 = run_cmd([sys.executable, "audit/tools/build_summary.py", "--repo", args.repo,
                  "--evidence-dir", str(ev), "--out", str(work / "summary.json")],
                 cwd=ROOT, timeout=300)
    checks.append(gate("build_summary_exit_zero", r1["exit_code"] == 0,
                       "rc=%d :: %s" % (r1["exit_code"], (r1["stdout"] + r1["stderr"]).strip()[:160])))
    try:
        summary = json.loads((work / "summary.json").read_text(encoding="utf-8"))
    except Exception as e:
        print("FAIL summary unreadable: " + str(e), file=sys.stderr)
        return 1
    # Summary entries must match the actual receipt bytes (committed or staged).
    mismatched = []
    for entry in summary.get("passes_01_09", []):
        name = entry.get("pass")
        committed = ROOT / "audit" / "receipts" / args.repo / (name + ".json")
        staged = ev / (name + ".json")
        p = committed if committed.is_file() else (staged if staged.is_file() else None)
        if p is None or sha_file(p) != entry.get("sha256"):
            mismatched.append(name)
    checks.append(gate("summary_entries_match_receipts", not mismatched and len(summary.get("passes_01_09", [])) == 9,
                       "9 entries verified against receipt bytes; mismatched=%s" % mismatched))
    p10 = summary.get("pass10") or {}
    checks.append(gate("summary_no_pass10_self_hash", p10.get("receipt_sha256") is None,
                       "pass10 entry carries no receipt hash (self-reference prohibited)"))
    # Inventory + committed-chain re-validation via the CI gate.
    r2 = run_cmd([sys.executable, "audit/tools/validate_receipts.py"], cwd=ROOT, timeout=300)
    checks.append(gate("validator_inventory_and_chain", r2["exit_code"] == 0,
                       "rc=%d :: %s" % (r2["exit_code"], (r2["stdout"] + r2["stderr"]).strip()[:160])))
    inv = json.loads((ROOT / "audit" / "inventory" / "invariants.json").read_text(encoding="utf-8"))
    blocking = [{"invariant_id": e.get("invariant_id"), "status": e.get("status"),
                 "open_question": e.get("open_question")}
                for e in inv.get("entries", []) if e.get("blocking_for_C")]
    checks.append(gate("blocking_for_c_enumerated", True,
                       "%d blocking_for_C entries recorded with open questions" % len(blocking)))
    tools["python"] = run_cmd([sys.executable, "--version"])["stdout"].strip()
    return finish_pass(ctx, args, checks, tools,
                       extra={"pass10": {"summary": summary, "blocking_for_C": blocking,
                                         "d_rung_complete_at_run": False,
                                         "finalization": "two-stage per the manifest: this receipt and "
                                         "summary.json land together; d_rung completion is declared "
                                         "only by post-merge validation of all TEN committed receipts "
                                         "(validate_receipts.py computes d_rung_complete); a partial "
                                         "audit is never reported as done"}})

# ---------------------------------------------------------------- passes 01/02 (unchanged logic)

def run_pass02(args):
    progress_path = ROOT / "audit" / "receipts" / args.repo / "pass02.progress.jsonl"
    receipt_path = ROOT / "audit" / "receipts" / args.repo / (PASS02_NAME + ".json")
    pass01_rel = "audit/receipts/" + args.repo + "/" + PASS01_NAME + ".json"
    self_outputs = {
        str(progress_path.relative_to(ROOT)).replace("\\", "/"),
        str(receipt_path.relative_to(ROOT)).replace("\\", "/"),
        pass01_rel,
    }
    if receipt_path.exists():
        print("FAIL pass02 receipt already exists; receipts are append-only", file=sys.stderr)
        return 2

    checks = []
    tools = {}

    head_c, head_r = cmd_check("git_rev_parse_head", ["git", "rev-parse", "HEAD"],
                               cwd=os.getcwd())
    checks.append(head_c)
    base_commit = head_r["stdout"].strip()
    if len(base_commit) != 40:
        print("FAIL could not read HEAD", file=sys.stderr)
        return 1

    # Clean-tree gate. Exactly ONE exception is allowed: a fresh pass01
    # re-measure at this same HEAD (same-base co-measurement). Rationale:
    # the committed pass01 receipt's base is unreachable on main after the
    # squash merge of PR #8, so the honest chain is to re-measure pass01 at
    # the current base and co-measure pass02, landing both together.
    status_c, status_r = cmd_check("git_status_porcelain", ["git", "status", "--porcelain"],
                                   cwd=os.getcwd())
    entries = [ln for ln in status_r["stdout"].splitlines() if ln.strip()]
    pass01_remeasure = any(is_pass01_remeasure(ln, pass01_rel) for ln in entries)
    unexpected_start = [ln for ln in entries if not is_pass01_remeasure(ln, pass01_rel)]
    if unexpected_start:
        print("FAIL worktree dirty beyond the pass01 re-measure; receipts require a clean tree: "
              + "; ".join(unexpected_start)[:300], file=sys.stderr)
        return 1
    checks.append({**status_c, "ok": True,
                   "detail": ("clean tree" if not pass01_remeasure
                              else "clean tree except the pass01 re-measure at this base")})

    prev = load_pass01_or_abort(args.repo, base_commit)
    if prev is None:
        return 1

    progress = Progress(progress_path)
    progress.emit("pass02_start", repo=args.repo, base_commit=base_commit,
                  previous_receipt=prev, pass01_remeasured_at_base=pass01_remeasure)

    cargo_env = prepend_path(os.environ.copy(), CARGO_BIN)
    elan_env = prepend_path(os.environ.copy(), ELAN_BIN)

    # Seat hardening (measured rc=127 in the first pass02 attempt): on
    # Windows, CreateProcess resolves a bare executable name against the
    # PARENT shell PATH (which lacks .cargo\bin), not the child env PATH,
    # so cargo/rustc must be invoked by full path. The env PATH prepend is
    # still passed so cargo can resolve its own child tools (rustc).
    CARGO_EXE = os.path.join(CARGO_BIN, "cargo.exe")
    RUSTC_EXE = os.path.join(CARGO_BIN, "rustc.exe")
    probes = [
        ("python_version", ["python", "--version"], None, 60),
        ("cargo_version", [CARGO_EXE, "--version"], cargo_env, 60),
        ("rustc_version", [RUSTC_EXE, "--version"], cargo_env, 60),
        ("elan_show", ["elan", "show"], elan_env, 120),
        ("lake_version", ["lake", "--version"], elan_env, 60),
    ]
    for name, cmd, env, timeout in probes:
        progress.emit("check_start", name=name, cmd=cmd)
        c, r = cmd_check(name, cmd, required=True, env=env, timeout=timeout)
        checks.append(c)
        tools[name] = (r["stdout"].strip() or r["stderr"].strip()
                       or ("ABSENT rc=" + str(r["exit_code"])))[:500]
        progress.emit("check_end", name=name, exit_code=c["exit_code"], ok=c["ok"],
                      duration_s=c["duration_s"])

    # Charter pass02 lanes. The python lane is run_tests.py (the repo-canonical
    # Phase 1 suite command, same as the ci.yml python-tests job).
    lanes = [
        ("python_run_tests", ["python", "run_tests.py"], ROOT, None, args.timeout),
        ("cargo_test", [os.path.join(CARGO_BIN, "cargo.exe"), "test", "--manifest-path", "rust/Cargo.toml"],
         ROOT, cargo_env, args.timeout),
        ("lake_build_stdlib", ["lake", "build"], ROOT / "lean", elan_env, args.timeout),
        ("lake_build_mathlib", ["lake", "build"], ROOT / "lean-mathlib", elan_env, args.timeout),
    ]
    for name, cmd, cwd, env, timeout in lanes:
        progress.emit("check_start", name=name, cmd=cmd, cwd=str(cwd), timeout_s=timeout)
        c, r = cmd_check(name, cmd, required=True, cwd=cwd, env=env, timeout=timeout)
        checks.append(c)
        progress.emit("check_end", name=name, exit_code=c["exit_code"], ok=c["ok"],
                      duration_s=c["duration_s"], stdout_sha256=c["stdout_sha256"])

    # Post-run tree integrity: only the runner's own outputs may appear.
    entries = git_status_entries()
    if entries is None:
        progress.emit("pass02_abort", reason="git status failed after run")
        print("FAIL git status failed after run; no receipt", file=sys.stderr)
        return 1
    unexpected = []
    for ln in entries:
        pathpart = ln[3:].strip().strip('"') if len(ln) > 3 else ln
        norm = pathpart.replace("\\", "/")
        if norm not in self_outputs:
            unexpected.append(ln)
    post_clean = (len(unexpected) == 0)
    checks.append({"name": "tree_unchanged_except_runner_outputs", "kind": "command",
                   "required": True, "ok": post_clean, "exit_code": 0 if post_clean else 1,
                   "detail": "unexpected entries: " + ("; ".join(unexpected)[:160] if unexpected else "none"),
                   "stdout_sha256": None, "duration_s": 0.0})

    failed_required = [c["name"] for c in checks if c["required"] and not c["ok"]]
    receipt = {
        "schema": SCHEMA,
        "pass": PASS02_NAME,
        "repo": args.repo,
        "base_commit": base_commit,
        "ts_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "tree_clean": post_clean,
        "pass01_remeasured_at_base": pass01_remeasure,
        "disclosure": ("pass01 re-measured at this base immediately before pass02 "
                       "(same-base co-measurement; the prior committed pass01 base became "
                       "unreachable after the squash merge of PR #8); both receipts land together"),
        "tools": tools,
        "checks": checks,
        "summary": {"passed": sum(1 for c in checks if c["ok"]),
                    "failed": sum(1 for c in checks if not c["ok"])},
        "all_ok": not failed_required,
        "previous_receipt": prev,
    }
    if failed_required:
        progress.emit("pass02_fail", failed_required=failed_required)
        print("FAIL pass02 failed required checks: " + ", ".join(failed_required), file=sys.stderr)
        return 1
    receipt_path.parent.mkdir(parents=True, exist_ok=True)
    receipt_path.write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + chr(10),
                            encoding="utf-8")
    progress.emit("pass02_ok",
                  receipt=str(receipt_path.relative_to(ROOT)).replace("\\", "/"),
                  receipt_sha256=sha_file(receipt_path))
    print("PASS02_OK receipt written to " + str(receipt_path.relative_to(ROOT)))
    return 0

def run_pass01(args):
    checks = []
    tools = {}

    head_c, head_r = cmd_check("git_rev_parse_head", ["git", "rev-parse", "HEAD"],
                               cwd=os.getcwd())
    checks.append(head_c)
    base_commit = head_r["stdout"].strip()
    if len(base_commit) != 40:
        print("FAIL could not read HEAD", file=sys.stderr)
        return 1

    status_c, status_r = cmd_check("git_status_porcelain", ["git", "status", "--porcelain"],
                                   cwd=os.getcwd())
    tree_clean = status_r["stdout"].strip() == ""
    if not tree_clean:
        print("FAIL worktree is dirty; receipts require a clean tree", file=sys.stderr)
        return 1
    checks.append({**status_c, "detail": "clean tree"})

    for name, cmd, req in [
        ("python_version", ["python", "--version"], True),
        ("cargo_version", ["cargo", "--version"], False),
        ("rustc_version", ["rustc", "--version"], False),
        ("elan_version", ["elan", "--version"], False),
        ("lean_version", ["lean", "--version"], False),
        ("lake_version", ["lake", "--version"], False),
    ]:
        c, r = cmd_check(name, cmd, required=req)
        checks.append(c)
        tools[name] = r["stdout"].strip() or ("ABSENT rc=" + str(r["exit_code"]))

    for rel in ["LICENSE", "README.md", "docs/PHASES.md", "docs/COFFEE-SPEC.md", "audit/charter.md",
                "audit/inventory/invariants.json", "audit/inventory/kernels.json", "audit/inventory/adapters.md"] + REQUIRED_RECEIPTS:
        checks.append(file_check("file_exists_" + rel, rel))

    checks.append(content_check("readme_says_phase1_complete", "README.md", "Phase 1 COMPLETE"))
    checks.append(content_check("phases_says_phase2_in_progress", "docs/PHASES.md", "IN PROGRESS"))
    checks.append(content_check("license_is_apache", "LICENSE", "Apache License"))
    inv = json.loads((ROOT / "audit/inventory/invariants.json").read_text(encoding="utf-8"))
    checks.append({"name": "inventory_parses_with_entries", "kind": "content", "required": True,
                    "ok": len(inv.get("entries", [])) >= 1, "exit_code": None,
                    "detail": str(len(inv.get("entries", []))) + " entries",
                    "stdout_sha256": None, "duration_s": 0.0})

    failed_required = [c["name"] for c in checks if c["required"] and not c["ok"]]
    receipt = {
        "schema": SCHEMA,
        "pass": PASS01_NAME,
        "repo": args.repo,
        "base_commit": base_commit,
        "ts_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "tree_clean": tree_clean,
        "tools": tools,
        "checks": checks,
        "summary": {"passed": sum(1 for c in checks if c["ok"]),
                    "failed": sum(1 for c in checks if not c["ok"])},
        "all_ok": not failed_required,
    }
    if failed_required:
        print("FAIL pass01 failed required checks: " + ", ".join(failed_required), file=sys.stderr)
        return 1
    out = ROOT / "audit" / "receipts" / args.repo / (PASS01_NAME + ".json")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + chr(10), encoding="utf-8")
    print("PASS01_OK receipt written to " + str(out.relative_to(ROOT)))
    return 0

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pass", dest="pass_no", required=True)
    ap.add_argument("--repo", required=True)
    ap.add_argument("--timeout", type=int, default=1800,
                    help="per-build-lane timeout in seconds (default 1800)")
    ap.add_argument("--evidence-dir", default=None,
                    help="ABSOLUTE external evidence dir, OUTSIDE the repo (required for passes 03-10)")
    ap.add_argument("--expect-base", default=None,
                    help="REQUIRED for passes 03-10: full 40-hex sha of the post-PR-A main tip; "
                         "HEAD must equal it and the checkout must be on main (the harness "
                         "never self-freezes a base from an unverified HEAD)")
    args = ap.parse_args()
    runners = {
        "01": run_pass01,
        "02": run_pass02,
        "03": run_pass03,
        "04": run_pass04,
        "05": run_pass05,
        "06": run_pass06,
        "07": run_pass07,
        "08": run_pass08,
        "09": run_pass09,
        "10": run_pass10,
    }
    runner = runners.get(args.pass_no)
    if runner is None:
        print("FAIL pass " + args.pass_no + " is not implemented in this harness revision; honest abort",
              file=sys.stderr)
        return 2
    if args.pass_no not in ("01", "02") and not args.evidence_dir:
        print("FAIL passes 03-10 require --evidence-dir (absolute, outside the repo)", file=sys.stderr)
        return 2
    return runner(args)

if __name__ == "__main__":
    sys.exit(main())
