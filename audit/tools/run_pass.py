"""Phase 2 D audit pass runner (fail-closed, stdlib only).
Usage: python audit/tools/run_pass.py --pass 01 --repo szl-verified-frontier"""
import argparse, datetime, hashlib, json, subprocess, sys, time
from pathlib import Path

SCHEMA = "szl.audit.receipt/v1"
ROOT = Path(__file__).resolve().parents[2]

REQUIRED_RECEIPTS = [
    "receipts/kimi-cto-codesign-20261201.json",
    "receipts/lean-first-compile-20261201.json",
    "receipts/lean-mathlib-first-compile-20261201.json",
    "receipts/phase1-demo-certificate-20261201.json",
    "receipts/receipt-schema.v1.json",
    "receipts/rust-differential-dot-f64-20261201.json",
    "receipts/rust-tmm-differential-20261201.json",
]

def run_cmd(cmd):
    t0 = time.perf_counter()
    try:
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        rc, stdout, stderr = p.returncode, p.stdout, p.stderr
    except FileNotFoundError:
        rc, stdout, stderr = 127, "", "executable not found: " + cmd[0]
    return {"exit_code": rc, "stdout": stdout, "stderr": stderr,
            "duration_s": round(time.perf_counter() - t0, 3)}

def sha_text(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()

def cmd_check(name, cmd, required=True):
    r = run_cmd(cmd)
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
                "exit_code": None, "detail": "missing file " + relpath, "stdout_sha256": None, "duration_s": 0.0}
    text = p.read_text(encoding="utf-8", errors="replace")
    return {"name": name, "kind": "content", "required": True, "ok": needle in text,
            "exit_code": None, "detail": relpath + " contains '" + needle + "'",
            "stdout_sha256": sha_text(text), "duration_s": 0.0}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pass", dest="pass_no", required=True)
    ap.add_argument("--repo", required=True)
    args = ap.parse_args()
    if args.pass_no != "01":
        print("FAIL pass " + args.pass_no + " is not implemented in this harness revision; honest abort", file=sys.stderr)
        return 2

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
        "pass": "pass01_provenance_and_doc_truth",
        "repo": args.repo,
        "base_commit": base_commit,
        "ts_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "tree_clean": tree_clean,
        "tools": tools,
        "checks": checks,
        "summary": {"passed": sum(1 for c in checks if c["ok"]), "failed": sum(1 for c in checks if not c["ok"])},
        "all_ok": not failed_required,
    }
    if failed_required:
        print("FAIL pass01 failed required checks: " + ", ".join(failed_required), file=sys.stderr)
        return 1
    out = ROOT / "audit" / "receipts" / args.repo / "pass01_provenance_and_doc_truth.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + chr(10), encoding="utf-8")
    print("PASS01_OK receipt written to " + str(out.relative_to(ROOT)))
    return 0

if __name__ == "__main__":
    sys.exit(main())
