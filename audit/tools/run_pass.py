"""Phase 2 D audit pass runner (fail-closed, stdlib only).
Usage: python audit/tools/run_pass.py --pass 01 --repo szl-verified-frontier
       python audit/tools/run_pass.py --pass 02 --repo szl-verified-frontier
"""
import argparse, datetime, hashlib, json, os, subprocess, sys, time
from pathlib import Path

SCHEMA = "szl.audit.receipt/v1"
ROOT = Path(__file__).resolve().parents[2]

CARGO_BIN = r"C:\Users\steph\.cargo\bin"
ELAN_BIN = r"C:\Users\steph\.elan\bin"

PASS01_NAME = "pass01_provenance_and_doc_truth"
PASS02_NAME = "pass02_toolchain_and_builds"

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
        p = subprocess.run(cmd, cwd=str(cwd or ROOT), capture_output=True, text=True,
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

def sha_file(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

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
    r = run_cmd(["git", "status", "--porcelain"])
    if r["exit_code"] != 0:
        return None
    return [ln for ln in r["stdout"].splitlines() if ln.strip()]

def is_pass01_remeasure(ln, pass01_rel):
    return ln[:2] == " M" and ln[3:].strip().strip('"') == pass01_rel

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

    head_c, head_r = cmd_check("git_rev_parse_head", ["git", "rev-parse", "HEAD"])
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
    status_c, status_r = cmd_check("git_status_porcelain", ["git", "status", "--porcelain"])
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

    head_c, head_r = cmd_check("git_rev_parse_head", ["git", "rev-parse", "HEAD"])
    checks.append(head_c)
    base_commit = head_r["stdout"].strip()
    if len(base_commit) != 40:
        print("FAIL could not read HEAD", file=sys.stderr)
        return 1

    status_c, status_r = cmd_check("git_status_porcelain", ["git", "status", "--porcelain"])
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
                    help="per-build-lane timeout in seconds (pass02; default 1800)")
    args = ap.parse_args()
    if args.pass_no == "01":
        return run_pass01(args)
    if args.pass_no == "02":
        return run_pass02(args)
    print("FAIL pass " + args.pass_no + " is not implemented in this harness revision; honest abort", file=sys.stderr)
    return 2

if __name__ == "__main__":
    sys.exit(main())
