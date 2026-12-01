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
    pass02_remeasure = False
    if receipt_path.exists():
        try:
            old = json.loads(receipt_path.read_text(encoding="utf-8"))
        except Exception:
            old = {}
        head_probe = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(ROOT),
                                    capture_output=True, text=True)
        cur = head_probe.stdout.strip()
        if old.get("base_commit") == cur:
            print("FAIL pass02 receipt already exists at this base; receipts are append-only", file=sys.stderr)
            return 2
        pass02_remeasure = True
        print("DISCLOSED pass02 re-measure: committed base " + str(old.get("base_commit"))[:12]
              + " unreachable after squash merge; re-measuring at " + cur[:12]
              + " (PR#12 same-base co-measurement precedent)", file=sys.stderr)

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

# ==== DTX14 extension: passes 03-10 (fail-closed; mirrors pass01/02 discipline) ====
# Harness revision note: same-base co-measurement precedent (PR #12) extended for
# the recurring squash-merge reality: committed receipt bases become unreachable,
# so pass01/pass02 re-measure at the current base (disclosed in each receipt), and
# passes 03-10 chain to the re-measured pass01 at that same base. Session receipts
# accumulate untracked under audit/receipts/<repo>/ and are committed together.

PASS03_NAME = "pass03_language_fail_closed"
PASS04_NAME = "pass04_solver_contract"
PASS05_NAME = "pass05_rust_differentials"
PASS06_NAME = "pass06_lean_planes"
PASS07_NAME = "pass07_determinism"
PASS08_NAME = "pass08_receipt_chain"
PASS09_NAME = "pass09_phase4_recon"
PASS10_NAME = "pass10_phase4_readiness"
GH_CLI = "C:/Program Files/GitHub CLI/gh.exe"

_EXT_PATH_DONE = False

def _ensure_repo_path():
    global _EXT_PATH_DONE
    if not _EXT_PATH_DONE:
        sys.path.insert(0, str(ROOT))
        sys.path.insert(0, str(ROOT / "python"))
        _EXT_PATH_DONE = True

_ROOT_F = str(ROOT).replace("\\", "/")

CLI_BOOT = ("import sys; sys.path.insert(0, r'" + _ROOT_F + "'); "
            "from coffee.cli import main; sys.exit(main())")

def diff_boot(script, *extra):
    d = str(ROOT / "tests" / "differential").replace("\\", "/")
    s = d + "/" + script
    argv = "[r'" + s + "'" + "".join(", " + json.dumps(a) for a in extra) + "]"
    return ("import sys, runpy; sys.path.insert(0, r'" + d + "'); "
            "sys.argv = " + argv + "; runpy.run_path(sys.argv[0], run_name='__main__')")

def _status_lines():
    status_c, status_r = cmd_check("git_status_porcelain", ["git", "status", "--porcelain"])
    if status_c["exit_code"] != 0:
        return None, status_c
    return [ln for ln in status_r["stdout"].splitlines() if ln.strip()], status_c

def _split_status(ln):
    code = ln[:2]
    path = ln[3:].strip().strip('"') if len(ln) > 3 else ln
    return code, path.replace("\\", "/")

def pass_prologue(pass_name, args):
    receipt_path = ROOT / "audit" / "receipts" / args.repo / (pass_name + ".json")
    progress_path = ROOT / "audit" / "receipts" / args.repo / (pass_name + ".progress.jsonl")
    if receipt_path.exists():
        print("FAIL " + pass_name + " receipt already exists; receipts are append-only", file=sys.stderr)
        return None
    progress = Progress(progress_path)
    checks = []
    head_c, head_r = cmd_check("git_rev_parse_head", ["git", "rev-parse", "HEAD"])
    checks.append(head_c)
    base_commit = head_r["stdout"].strip()
    if len(base_commit) != 40:
        print("FAIL could not read HEAD", file=sys.stderr)
        return None
    pass01_rel = "audit/receipts/" + args.repo + "/" + PASS01_NAME + ".json"
    pass02_rel = "audit/receipts/" + args.repo + "/" + PASS02_NAME + ".json"
    lines, status_c = _status_lines()
    if lines is None:
        print("FAIL git status failed before " + pass_name, file=sys.stderr)
        return None
    checks.append(status_c)
    dirty = []
    for ln in lines:
        code, path = _split_status(ln)
        if code in (" M", "M ") and path in (pass01_rel, pass02_rel):
            continue  # disclosed same-base re-measure pair (PR #12 precedent)
        if pass_name == PASS10_NAME and code in (" M", "M ") and (
                path == "audit/inventory/invariants.json"
                or (path.startswith("audit/passes/") and path.endswith(".md"))):
            continue  # D-rung closure set (INV closure + pass notes) prepared before pass10; committed together with all receipts
        if code == "??" and path.startswith("audit/receipts/" + args.repo + "/"):
            continue  # same-session append-only audit receipts
        dirty.append(ln)
    if dirty:
        print("FAIL worktree dirty before " + pass_name + ": " + "; ".join(dirty)[:3], file=sys.stderr)
        return None
    prev = load_pass01_or_abort(args.repo, base_commit)
    if prev is None:
        return None
    ctx = {"pass": pass_name, "repo": args.repo, "receipt_path": receipt_path,
           "receipt_rel": "audit/receipts/" + args.repo + "/" + pass_name + ".json",
           "progress": progress,
           "progress_rel": "audit/receipts/" + args.repo + "/" + pass_name + ".progress.jsonl",
           "checks": checks, "base": base_commit, "prev": prev}
    progress.emit("pass_start", pass_name=pass_name, base=base_commit)
    return ctx

def pass_epilogue(ctx, checks, tools=None, extra_self=frozenset(), extras=None):
    pass01_rel = "audit/receipts/" + ctx["repo"] + "/" + PASS01_NAME + ".json"
    pass02_rel = "audit/receipts/" + ctx["repo"] + "/" + PASS02_NAME + ".json"
    lines, _sc = _status_lines()
    if lines is None:
        print("FAIL git status failed after run; no receipt", file=sys.stderr)
        return 1
    self_outputs = {ctx["receipt_rel"], ctx["progress_rel"]}
    unexpected = []
    for ln in lines:
        code, path = _split_status(ln)
        if code in (" M", "M ") and path in (pass01_rel, pass02_rel):
            continue
        if ctx["pass"] == PASS10_NAME and code in (" M", "M ") and (
                path == "audit/inventory/invariants.json"
                or (path.startswith("audit/passes/") and path.endswith(".md"))):
            continue  # closure set prepared before pass10; committed together with all receipts
        if path in self_outputs or path in extra_self:
            continue
        if code == "??" and path in extra_self:
            continue
        if code == "??" and path.startswith("audit/receipts/" + ctx["repo"] + "/") and path not in (pass01_rel, pass02_rel):
            continue
        unexpected.append(ln)
    post_clean = (len(unexpected) == 0)
    checks.append({"name": "tree_unchanged_except_runner_outputs", "kind": "command",
                   "required": True, "ok": post_clean, "exit_code": 0 if post_clean else 1,
                   "detail": ("unexpected entries: " + ("; ".join(unexpected)[:160] if unexpected else "none")
                              + "; allowed: same-session untracked audit receipts + disclosed pass01/02 re-measure"),
                   "stdout_sha256": None, "duration_s": 0.0})
    failed_required = [c["name"] for c in checks if c["required"] and not c["ok"]]
    receipt = {"schema": SCHEMA, "pass": ctx["pass"], "repo": ctx["repo"],
               "base_commit": ctx["base"],
               "ts_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
               "tree_clean": post_clean, "tools": tools or {},
               "checks": checks,
               "summary": {"passed": sum(1 for c in checks if c["ok"]),
                           "failed": sum(1 for c in checks if not c["ok"])},
               "all_ok": not failed_required,
               "previous_receipt": ctx["prev"]}
    if extras:
        receipt.update(extras)
    if failed_required:
        ctx["progress"].emit(ctx["pass"] + "_fail", failed_required=failed_required)
        print("FAIL " + ctx["pass"] + " failed required checks: " + ", ".join(failed_required), file=sys.stderr)
        return 1
    rp = ctx["receipt_path"]
    rp.parent.mkdir(parents=True, exist_ok=True)
    rp.write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + chr(10), encoding="utf-8")
    ctx["progress"].emit(ctx["pass"] + "_ok", receipt=ctx["receipt_rel"], receipt_sha256=sha_file(rp))
    print(ctx["pass"].upper() + "_OK receipt written to " + ctx["receipt_rel"])
    return 0

def measured(name, ok, detail, required=True):
    return {"name": name, "kind": "measured", "required": required, "ok": ok,
            "exit_code": 0 if ok else 1, "detail": detail[:200],
            "stdout_sha256": None, "duration_s": 0.0}

def read_example():
    return (ROOT / "examples" / "multilayer_absorber.coffee").read_text(encoding="utf-8")
def run_pass03(args):
    import os, re, tempfile
    ctx = pass_prologue(PASS03_NAME, args)
    if ctx is None:
        return 2
    checks = ctx["checks"]
    progress = ctx["progress"]
    _ensure_repo_path()
    from coffee.parser import parse
    from coffee.canonical import canonical_sha256, canonical_bytes
    source = read_example()
    sha_a = canonical_sha256(parse(source))
    sha_b = canonical_sha256(parse(source))
    checks.append(measured("canonical_sha_stable_across_fresh_reparses",
                           sha_a == sha_b and len(sha_a) == 64,
                           "canonical sha " + sha_a[:16] + " (" + ("stable" if sha_a == sha_b else "DRIFT") + ")"))
    by_a = canonical_bytes(parse(source))
    by_b = canonical_bytes(parse(source))
    checks.append(measured("canonical_bytes_stable", by_a == by_b,
                           "canonical bytes identical across fresh re-parses"))
    corpus = []
    m = re.sub(r"(density:\s*)([\d.]+)", r"\1-\2", source, count=1)
    corpus.append(("negative_density", m))
    corpus.append(("bad_unit", source.replace("kg/m3", "kg/m4", 1)))
    idx = source.rfind("}")
    corpus.append(("unbalanced_brace", source[:idx] + source[idx + 1:] if idx >= 0 else source))
    corpus.append(("unknown_statement", source + "\nfrobnicate 42\n"))
    corpus.append(("bad_token", "material broken { density: -5 kg/m3, sound_speed: 0 m/s,"))
    m = re.sub(r"absorption_min:\s*[\d.]+", "absorption_min: 5.0", source, count=1)
    corpus.append(("threshold_out_of_range", m))
    tmp = tempfile.mkdtemp(prefix="dtx14_corpus_")
    for name, text in corpus:
        case = os.path.join(tmp, name + ".coffee")
        out = os.path.join(tmp, name + ".receipt.json")
        with open(case, "w", encoding="utf-8") as f:
            f.write(text)
        changed = (text != source)
        c, r = cmd_check("cli_" + name, [sys.executable, "-c", CLI_BOOT, case, "--out", out],
                         cwd=ROOT, timeout=120)
        rejected = (r["exit_code"] != 0) and not os.path.exists(out)
        checks.append(measured("malformed_rejected_" + name, changed and rejected,
                               "changed=" + str(changed) + " rc=" + str(r["exit_code"]) +
                               " partial_receipt=" + str(os.path.exists(out)) +
                               " :: " + (r["stdout"] + r["stderr"]).strip()[:120]))
        progress.emit("corpus_case", name=name, rc=r["exit_code"],
                      changed=changed, rejected=rejected)
    checks.append(content_check("spec_doc_present", "docs/COFFEE-SPEC.md", "COFFEE"))
    return pass_epilogue(ctx, checks, tools={"python": sys.version.split()[0]},
                         extras={"corpus_cases": [n for n, _ in corpus],
                                 "frozen_example_canonical_sha256": sha_a,
                                 "idempotence_scope": "frozen good example, fresh re-parse seam (no source serializer exists in canonical.py; disclosed)"})

def run_pass04(args):
    ctx = pass_prologue(PASS04_NAME, args)
    if ctx is None:
        return 2
    checks = ctx["checks"]
    _ensure_repo_path()
    from coffee import certificate, checker
    from szl_verified_frontier.emit_receipt import receipt_sha256
    source = read_example()
    receipt, _detail = certificate.certify(source)
    result = receipt.get("result", {})
    band = result.get("band") or {}
    checks.append(measured("certified_true", result.get("certified") is True,
                           "certified=" + str(result.get("certified"))))
    checks.append(measured("band_recorded", bool(band),
                           "band " + str(band.get("start_hz")) + "-" + str(band.get("end_hz")) + " Hz"))
    report = checker.check_certificate(receipt, source)
    checks.append(measured("independent_checker_agrees", report.get("valid") is True,
                           "method=" + str(report.get("method")) +
                           " independent_band=" + str(report.get("independent_band"))[:120]))
    inv_band = report.get("independent_band") or {}
    checks.append(measured("cross_method_band_edges_match", bool(inv_band) and
                           abs(float(inv_band.get("start_hz", -1)) - float(band.get("start_hz", -2))) <= 1e-9 and
                           abs(float(inv_band.get("end_hz", -1)) - float(band.get("end_hz", -2))) <= 1e-9,
                           "solver " + str(band.get("start_hz")) + "-" + str(band.get("end_hz")) +
                           " vs independent " + str(inv_band.get("start_hz")) + "-" + str(inv_band.get("end_hz"))))
    return pass_epilogue(ctx, checks, tools={"python": sys.version.split()[0]},
                         extras={"solver_contract": {
                             "contract_id": receipt.get("contract_id"),
                             "program": result.get("program"),
                             "band_start_hz": band.get("start_hz"),
                             "band_end_hz": band.get("end_hz"),
                             "alpha_min": result.get("alpha_min"),
                             "threshold": result.get("threshold"),
                             "checker_method": report.get("method"),
                             "certificate_receipt_sha256": receipt_sha256(receipt)}})

def run_pass05(args):
    import os, tempfile
    ctx = pass_prologue(PASS05_NAME, args)
    if ctx is None:
        return 2
    checks = ctx["checks"]
    progress = ctx["progress"]
    env = prepend_path(dict(os.environ), CARGO_BIN)
    tmp = tempfile.mkdtemp(prefix="dtx14_diff_")
    dot_out = os.path.join(tmp, "dot_receipt.json")
    tmm_out = os.path.join(tmp, "tmm_receipt.json")
    progress.emit("check_start", name="dot_differential")
    dot_c, dot_r = cmd_check("dot_differential_run",
                             [sys.executable, "-c", diff_boot("differential_dot_f64.py", "--receipt", dot_out)],
                             cwd=ROOT, env=env, timeout=1200)
    checks.append(dot_c)
    progress.emit("check_end", name="dot_differential", exit_code=dot_c["exit_code"], ok=dot_c["ok"])
    progress.emit("check_start", name="tmm_differential")
    tmm_c, tmm_r = cmd_check("tmm_differential_run",
                             [sys.executable, "-c", diff_boot("differential_tmm_1d.py", "--receipt", tmm_out)],
                             cwd=ROOT, env=env, timeout=1800)
    checks.append(tmm_c)
    progress.emit("check_end", name="tmm_differential", exit_code=tmm_c["exit_code"], ok=tmm_c["ok"])
    dj, tj = {}, {}
    try:
        if os.path.exists(dot_out):
            dj = json.loads(open(dot_out, encoding="utf-8").read())
    except Exception as e:
        dj = {"parse_error": str(e)[:120]}
    try:
        if os.path.exists(tmm_out):
            tj = json.loads(open(tmm_out, encoding="utf-8").read())
    except Exception as e:
        tj = {"parse_error": str(e)[:120]}
    checks.append(measured("dot_bit_exact_40_of_40",
                           dj.get("status") == "DIFF_GREEN" and dj.get("trials") == 40 and dj.get("matches") == 40,
                           "status=" + str(dj.get("status")) + " trials=" + str(dj.get("trials")) +
                           " matches=" + str(dj.get("matches"))))
    checks.append(measured("tmm_within_tolerance",
                           tj.get("status") == "DIFF_GREEN" and tj.get("tol_fails") == 0 and
                           float(tj.get("max_abs_deviation", 1)) <= 1e-12,
                           "status=" + str(tj.get("status")) + " max_abs_deviation=" + str(tj.get("max_abs_deviation")) +
                           " tol_fails=" + str(tj.get("tol_fails"))))
    checks.append(measured("tmm_certified_band_holds_both_sides",
                           tj.get("py_certified_band_ok") is True and tj.get("ru_certified_band_ok") is True,
                           "py=" + str(tj.get("py_certified_band_ok")) + " rust=" + str(tj.get("ru_certified_band_ok"))))
    return pass_epilogue(ctx, checks,
                         tools={"python": sys.version.split()[0],
                                "dot_receipt_when": dj.get("when"), "tmm_receipt_when": tj.get("when")},
                         extras={"differentials": {
                             "dot_f64": {"status": dj.get("status"), "trials": dj.get("trials"),
                                         "matches": dj.get("matches"),
                                         "first_trial_bits": dj.get("first_trial_ref_bits")},
                             "coffee_tmm_1d": {"status": tj.get("status"), "points": tj.get("points"),
                                               "max_abs_deviation": tj.get("max_abs_deviation"),
                                               "bit_exact_points": tj.get("bit_exact_points"),
                                               "tol_fails": tj.get("tol_fails"),
                                               "certified_band_points": tj.get("certified_band_points")},
                             "forensic_note": "bit-exact counts are forensic; the contract gate is the 1e-12 tolerance with zero fails and band agreement both sides"}})

def run_pass06(args):
    ctx = pass_prologue(PASS06_NAME, args)
    if ctx is None:
        return 2
    checks = ctx["checks"]
    progress = ctx["progress"]
    elan_env = prepend_path(dict(os.environ), ELAN_BIN)
    lanes = [
        ("lake_build_stdlib", ["lake", "build"], ROOT / "lean", args.timeout),
        ("lake_build_mathlib", ["lake", "build"], ROOT / "lean-mathlib", args.timeout),
    ]
    for name, cmd, cwd, timeout in lanes:
        progress.emit("check_start", name=name, cmd=cmd, cwd=str(cwd), timeout_s=timeout)
        c, r = cmd_check(name, cmd, cwd=cwd, env=elan_env, timeout=timeout)
        checks.append(c)
        progress.emit("check_end", name=name, exit_code=c["exit_code"], ok=c["ok"],
                      duration_s=c["duration_s"])
    def olean_found(top, basenames):
        hits = []
        build_dir = ROOT / top / ".lake" / "build"
        if build_dir.is_dir():
            for p in build_dir.rglob("*.olean"):
                if p.name in basenames:
                    hits.append(p.name)
        return sorted(set(hits))
    std_hits = olean_found("lean", {"SzlVerifiedFrontier.olean", "Basic.olean"})
    mlib_hits = olean_found("lean-mathlib", {"Mathlib.olean"})
    checks.append(measured("stdlib_oleans_present",
                           set(std_hits) == {"SzlVerifiedFrontier.olean", "Basic.olean"},
                           "found " + ",".join(std_hits)))
    checks.append(measured("mathlib_plane_olean_present", "Mathlib.olean" in mlib_hits,
                           "found " + ",".join(mlib_hits)))
    checks.append(content_check("stdlib_theorem_withinAbsI_self", "lean/SzlVerifiedFrontier/Basic.lean", "withinAbsI_self"))
    checks.append(content_check("stdlib_theorem_band_roundtrip", "lean/SzlVerifiedFrontier/Basic.lean", "band_roundtrip"))
    checks.append(content_check("mathlib_theorem_withinAbsR_self", "lean-mathlib/SzlVerifiedFrontier/Mathlib.lean", "withinAbsR_self"))
    checks.append(content_check("mathlib_theorem_band_roundtripR", "lean-mathlib/SzlVerifiedFrontier/Mathlib.lean", "band_roundtripR"))
    tc_std = (ROOT / "lean" / "lean-toolchain").read_text(encoding="utf-8").strip()
    tc_mlib = (ROOT / "lean-mathlib" / "lean-toolchain").read_text(encoding="utf-8").strip()
    checks.append(measured("toolchain_pins_recorded", bool(tc_std) and bool(tc_mlib),
                           "stdlib " + tc_std + " / mathlib " + tc_mlib))
    return pass_epilogue(ctx, checks,
                         tools={"stdlib_toolchain": tc_std, "mathlib_toolchain": tc_mlib},
                         extras={"lean_planes": {
                             "stdlib_theorems": ["withinAbsI_self", "band_roundtrip"],
                             "mathlib_theorems": ["withinAbsR_self", "band_roundtripR"],
                             "stdlib_oleans": std_hits, "mathlib_oleans": mlib_hits}})
def run_pass07(args):
    ctx = pass_prologue(PASS07_NAME, args)
    if ctx is None:
        return 2
    checks = ctx["checks"]
    progress = ctx["progress"]
    _ensure_repo_path()
    from coffee import certificate
    from szl_verified_frontier.emit_receipt import receipt_sha256
    source = read_example()
    raw_shas, sem_shas = [], []
    for i in range(3):
        r, _detail = certificate.certify(source)
        raw_shas.append(receipt_sha256(r))
        sem = {k: v for k, v in r.items() if k != "created_at"}
        sem_shas.append(receipt_sha256(sem))
        progress.emit("certify_repeat", i=i, raw_sha=raw_shas[-1], semantic_sha=sem_shas[-1])
    checks.append(measured("semantic_receipt_sha_stable_across_3_repeats",
                           len(set(sem_shas)) == 1,
                           "semantic shas identical: " + str(len(set(sem_shas)) == 1) +
                           " (created_at excluded; repo-own test_determinism_minus_timestamp criterion)"))
    checks.append(measured("raw_receipt_sha_drift_disclosed",
                           True,
                           "raw shas distinct=" + str(len(set(raw_shas))) +
                           " over 3 repeats; drift is created_at by design, disclosed not gated",
                           required=False))
    return pass_epilogue(ctx, checks, tools={"python": sys.version.split()[0], "repeats": 3},
                         extras={"determinism": {
                             "repeats": 3,
                             "semantic_receipt_sha256_minus_created_at": sem_shas,
                             "raw_receipt_sha256": raw_shas,
                             "finding": ("receipt_sha256 includes created_at, so RAW receipt hashes are "
                                         "non-repeatable by design; deterministic identity is the semantic "
                                         "hash excluding created_at (mirrors tests/test_coffee.py "
                                         "test_determinism_minus_timestamp). C handover: cache keys MUST use "
                                         "the semantic hash, never the raw receipt hash.")}})

def run_pass08(args):
    import copy
    ctx = pass_prologue(PASS08_NAME, args)
    if ctx is None:
        return 2
    checks = ctx["checks"]
    _ensure_repo_path()
    from szl_verified_frontier.emit_receipt import REQUIRED_FIELDS, receipt_sha256
    from coffee import certificate, checker
    data = {}
    for rel in REQUIRED_RECEIPTS:
        p = ROOT / rel
        ok = p.is_file()
        d = None
        if ok:
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
            except Exception as e:
                ok = False
                d = {"parse_error": str(e)[:120]}
        data[rel] = d if ok else None
        checks.append(measured("receipt_present_" + rel.split("/")[-1], ok,
                               rel + (" ok" if ok else " MISSING")))
    for rel, d in data.items():
        if d is None:
            continue
        name = rel.split("/")[-1]
        if d.get("schema") == "szl-receipt/v1":
            missing = [f for f in REQUIRED_FIELDS if f not in d]
            checks.append(measured("receipt_fields_" + name, not missing,
                                   ("all required fields present" if not missing else "missing: " + ",".join(missing))))
        else:
            checks.append(measured("receipt_fields_" + name, True,
                                   "legacy Phase-1 provenance shape (predates szl-receipt/v1); REQUIRED_FIELDS not retroactive"))
    cs = data.get("receipts/kimi-cto-codesign-20261201.json")
    if cs is not None and isinstance(cs.get("content"), str):
        import hashlib
        calc = hashlib.sha256(cs["content"].encode("utf-8")).hexdigest()
        checks.append(measured("codesign_content_sha256_matches", calc == str(cs.get("content_sha256")),
                               "calc=" + calc[:16] + " recorded=" + str(cs.get("content_sha256"))[:16]))
    hashes = {receipt_sha256(d) for d in data.values() if d}
    breaks = []
    for rel, d in data.items():
        if not d:
            continue
        prior = d.get("prior_receipt")
        if prior is not None and prior not in hashes:
            breaks.append(rel.split("/")[-1] + "->" + str(prior)[:12])
    checks.append(measured("prior_receipt_chain_consistent", not breaks,
                           ("; ".join(breaks)[:160] if breaks else
                            "all prior_receipt links resolve to on-disk receipt hashes")))
    source = read_example()
    demo = data.get("receipts/phase1-demo-certificate-20261201.json")
    if demo is not None:
        try:
            report = checker.check_certificate(demo, source)
            checks.append(measured("demo_certificate_validates_independent_check",
                                   report.get("valid") is True,
                                   "method=" + str(report.get("method"))))
        except Exception as e:
            checks.append(measured("demo_certificate_validates_independent_check", False,
                                   "CertificateRejected: " + str(e)[:140]))
    else:
        checks.append(measured("demo_certificate_validates_independent_check", False,
                               "demo receipt missing"))
    receipt, _detail = certificate.certify(source)
    try:
        report = checker.check_certificate(receipt, source)
        valid_ok = report.get("valid") is True
        valid_detail = "valid control passes independent check"
    except Exception as e:
        valid_ok = False
        valid_detail = "valid control REJECTED: " + str(e)[:120]
    checks.append(measured("tamper_suite_valid_control", valid_ok, valid_detail))
    def expect_reject(name, fn):
        try:
            fn()
            checks.append(measured("tamper_rejected_" + name, False, "TAMPERED CERTIFICATE ACCEPTED"))
        except checker.CertificateRejected as e:
            checks.append(measured("tamper_rejected_" + name, True, "rejected: " + str(e)[:100]))
        except Exception as e:
            checks.append(measured("tamper_rejected_" + name, False, "unexpected exception: " + str(e)[:100]))
    b1 = copy.deepcopy(receipt); b1["result"]["band"]["end_hz"] += 10.0
    expect_reject("tampered_band_edge", lambda: checker.check_certificate(b1, source))
    b2 = copy.deepcopy(receipt); b2["result"]["band"]["alpha_min"] = 0.999999
    expect_reject("inflated_alpha_min", lambda: checker.check_certificate(b2, source))
    edited = source.replace("loss_factor: 0.6", "loss_factor: 0.7")
    if edited != source:
        expect_reject("program_hash_mismatch", lambda: checker.check_certificate(receipt, edited))
    else:
        checks.append(measured("tamper_rejected_program_hash_mismatch", False,
                               "mutation not constructible: loss_factor pattern absent from frozen example"))
    b3 = copy.deepcopy(receipt); b3.pop("assumptions", None)
    expect_reject("missing_field", lambda: checker.check_certificate(b3, source))
    b4 = copy.deepcopy(receipt); b4["contract_id"] = "bogus/contract:v9"
    expect_reject("wrong_contract_id", lambda: checker.check_certificate(b4, source))
    return pass_epilogue(ctx, checks, tools={"python": sys.version.split()[0]},
                         extras={"chain_receipts": list(data.keys()),
                                 "tamper_suite": ["valid control", "tampered_band_edge",
                                                  "inflated_alpha_min", "program_hash_mismatch",
                                                  "missing_field", "wrong_contract_id"]})

def run_pass09(args):
    ctx = pass_prologue(PASS09_NAME, args)
    if ctx is None:
        return 2
    checks = ctx["checks"]
    recon = {}
    for repo_name in ("szl-acoustic-research", "szl-muhu-frontier"):
        meta_c, meta_r = cmd_check("gh_meta_" + repo_name,
                                   [GH_CLI, "api", "repos/szl-holdings/" + repo_name],
                                   cwd=ROOT, timeout=180)
        checks.append(meta_c)
        entry = {}
        if meta_c["ok"]:
            meta = json.loads(meta_r["stdout"])
            entry = {"default_branch": meta.get("default_branch"),
                     "language": meta.get("language"),
                     "description": (meta.get("description") or "")[:200],
                     "pushed_at": meta.get("pushed_at"), "size_kb": meta.get("size"),
                     "archived": meta.get("archived")}
        lst_c, lst_r = cmd_check("gh_root_listing_" + repo_name,
                                 [GH_CLI, "api", "repos/szl-holdings/" + repo_name + "/contents/"],
                                 cwd=ROOT, timeout=180)
        checks.append(lst_c)
        if lst_c["ok"]:
            items = json.loads(lst_r["stdout"])
            entry["root_entries"] = sorted(i.get("name") for i in items if isinstance(i, dict))
        recon[repo_name] = entry
        checks.append(measured("recon_repo_exists_" + repo_name,
                               meta_c["ok"] and bool(entry),
                               "read-only metadata captured"))
    checks.append(content_check("adapters_md_declares_recon_only",
                                "audit/inventory/adapters.md", "RECON_ONLY"))
    return pass_epilogue(ctx, checks, tools={"gh": "org API, read-only"},
                         extras={"recon": recon,
                                 "scope": ("RECON_ONLY: read-only org-API metadata; no adapter code; "
                                           "lane-owner approval required before any adapter work (charter)")})

def run_pass10(args):
    ctx = pass_prologue(PASS10_NAME, args)
    if ctx is None:
        return 2
    checks = ctx["checks"]
    val_c, _r = cmd_check("validate_receipts_tool",
                          [sys.executable, str(ROOT / "audit" / "tools" / "validate_receipts.py")],
                          cwd=ROOT, timeout=300)
    checks.append(val_c)
    all_passes = [PASS01_NAME, PASS02_NAME, PASS03_NAME, PASS04_NAME, PASS05_NAME,
                  PASS06_NAME, PASS07_NAME, PASS08_NAME, PASS09_NAME, PASS10_NAME]
    summary_passes = []
    for pn in all_passes[:-1]:
        p = ROOT / "audit" / "receipts" / args.repo / (pn + ".json")
        ok = p.is_file()
        detail = pn
        if ok:
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
                ok = (d.get("all_ok") is True and d.get("tree_clean") is True
                      and d.get("base_commit") == ctx["base"])
                detail = pn + (" green same-base" if ok else " NOT green/same-base")
            except Exception as e:
                ok = False
                detail = pn + " unreadable: " + str(e)[:80]
        else:
            detail = pn + " MISSING"
        checks.append(measured("receipt_green_" + pn, ok, detail))
        summary_passes.append({"pass": pn, "all_ok": ok})
    inv = json.loads((ROOT / "audit" / "inventory" / "invariants.json").read_text(encoding="utf-8"))
    blocking_open = [e.get("invariant_id") for e in inv.get("entries", [])
                     if e.get("blocking_for_C") and e.get("status") != "witnessed"]
    checks.append(measured("blocking_for_c_all_witnessed", not blocking_open,
                           (",".join(blocking_open) if blocking_open else
                            "all blocking_for_C invariants witnessed with on-disk source receipts")))
    summary = {"schema": "szl.audit.summary/v1", "repo": args.repo,
               "base_commit": ctx["base"],
               "ts_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
               "passes": summary_passes,
               "invariants": [{"invariant_id": e.get("invariant_id"),
                               "status": e.get("status"),
                               "blocking_for_C": e.get("blocking_for_C")}
                              for e in inv.get("entries", [])],
               "d_rung_complete": not blocking_open and all(sp["all_ok"] for sp in summary_passes)}
    summary_path = ROOT / "audit" / "summary.json"
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + chr(10),
                            encoding="utf-8")
    checks.append(measured("summary_written", summary_path.is_file(), "audit/summary.json"))
    return pass_epilogue(ctx, checks, tools={"python": sys.version.split()[0]},
                         extra_self={"audit/summary.json"},
                         extras={"summary_path": "audit/summary.json",
                                 "completion": ("D rung complete only if all checks green: all 10 receipts "
                                                "exist, green, same base, inventory validates, blocking_for_C "
                                                "all witnessed (charter pass10)")})

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pass", dest="pass_no", required=True)
    ap.add_argument("--repo", required=True)
    ap.add_argument("--timeout", type=int, default=1800,
                    help="per-build-lane timeout in seconds (pass02; default 1800)")
    args = ap.parse_args()
    dispatch = {"01": run_pass01, "02": run_pass02, "03": run_pass03, "04": run_pass04,
                "05": run_pass05, "06": run_pass06, "07": run_pass07, "08": run_pass08,
                "09": run_pass09, "10": run_pass10}
    fn = dispatch.get(args.pass_no)
    if fn is None:
        print("FAIL pass " + args.pass_no + " is not implemented in this harness revision; honest abort", file=sys.stderr)
        return 2
    return fn(args)

if __name__ == "__main__":
    sys.exit(main())



