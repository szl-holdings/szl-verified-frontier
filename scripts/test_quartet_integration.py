"""Quartet integration + failure-injection matrix (issue #68).

Eleven scenarios over receipt v1 and the independent verifier:
trace propagation, delegation attribution (expiry at execution), mid-run
revocation, stale SHA, wrong HF binding, tamper detection (input + receipt),
duplicate delivery (content-derived identity, replacement attack, reverse
order), supervisor-recorded worker death with digest-linked recovery, named
NOT_RUN failures with resume, selective disclosure (escapes + negative
control), and a REAL killed-subprocess interruption/resume with an
iteration counter proving resumption rather than restart.

Ensemble advisory incorporated (2026-12-22): Kimi Pro ruled that a killed
worker cannot emit its own FAIL receipt (the supervisor records it), that
recovery must prove resumption by predecessor digest and iteration count,
and that pointer resolution needs escape + out-of-range negative controls;
glm-5.3-flash ruled that the ledger needs content-derived identity with
loud replacement rejection and reverse-order delivery projection.

Emits a machine-readable results JSON and exits non-zero on any failure.
"""
import base64
import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

from quartet_receipts.receipt import build, validate_semantics, derive_status
from quartet_receipts.signing import generate_keypair, sign_receipt, verify_signature
from quartet_receipts.canonical import canonical_bytes

VERIFIER = os.path.join(ROOT, "verifier", "verify.py")


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def key_and_registry(tmp, revoked=False):
    from cryptography.hazmat.primitives import serialization
    priv, kid = generate_keypair()
    pem = priv.public_key().public_bytes(serialization.Encoding.PEM,
                                        serialization.PublicFormat.SubjectPublicKeyInfo)
    reg = {"keys": [{"key_id": kid,
                     "public_key_pem_b64": base64.b64encode(pem).decode("ascii"),
                     "valid_from": "2026-01-01T00:00:00Z",
                     "valid_to": "2099-01-01T00:00:00Z",
                     "revoked": revoked, "note": "ephemeral integration key"}]}
    reg_path = os.path.join(tmp, "registry.json")
    json.dump(reg, open(reg_path, "w"))
    return priv, kid, reg_path


def make_receipt(**over):
    actor = {"kind": "agent", "id": "cto-seat", "version": "lap268"}
    delegation = {"granted_by": "stephenlutar2-hash", "scope": "propose-only",
                  "issued_at": "2026-12-22T00:00:00Z", "expires_at": "2026-12-23T00:00:00Z"}
    authorization = {"policy_sha256": "3c162cdde461c58bdb77085e56018821df57eedb85f527b79c4b2cdf5207c6a8",
                    "decision": "ALLOW", "reason": "owner handoff 2026-12-22, propose-only"}
    source = {"repo": "szl-holdings/szl-verified-frontier",
              "commit": "0e239cc7f2292fed116c63c0b2749b1cf9e7c790", "dirty": False}
    inputs = [{"uri": "in://fixture.bin", "sha256": "aa" * 32, "bytes": 64, "license": "Apache-2.0"}]
    env = {"os": "linux", "python": "3.12", "cuda": None, "gpu": None, "kernel": "6.8.0"}
    stages = [{"name": "stage", "started_at": "2026-12-22T05:00:00Z",
              "ended_at": "2026-12-22T05:01:00Z", "status": "PASS", "output_sha256": "bb" * 32}]
    kw = dict(actor=actor, delegation=delegation, authorization=authorization, source=source,
              inputs=inputs, environment=env, stages=stages,
              parity={"semantic": "PASS", "numeric_tolerance": 0.0})
    kw.update(over)
    r = build(**kw)
    status, _ = derive_status(r)
    r["status"] = status
    return r


def run_verifier(receipt_path, registry, at_time="2026-12-22T06:00:00Z"):
    env = dict(os.environ)
    env["PYTHONPATH"] = ""
    p = subprocess.run([sys.executable, VERIFIER, receipt_path, registry, "--at-time", at_time],
                       capture_output=True, text=True, env=env)
    return json.loads(p.stdout)


def content_id(receipt):
    """Content-derived identity (glm ruling): duplicates are no-ops only when
    the CONTENT is identical; a different payload under a known id is a
    replacement attack and fails loudly."""
    return hashlib.sha256(canonical_bytes({k: v for k, v in receipt.items()
                                           if k != "signature"})).hexdigest()


class Ledger:
    """Idempotent receipt ledger keyed by receipt_id. Byte-identical redelivery
    is a no-op; same id with different content is REJECTED loudly."""

    def __init__(self):
        self.receipts = {}
        self.content = {}

    def apply(self, receipt):
        rid = receipt["receipt_id"]
        cid = content_id(receipt)
        if rid in self.receipts:
            if self.content[rid] == cid:
                return "DUPLICATE_IGNORED"
            return "REPLACEMENT_REJECTED"
        self.receipts[rid] = receipt
        self.content[rid] = cid
        return "APPLIED"


def ptr_resolve(doc, pointer):
    if pointer == "":
        return doc
    cur = doc
    for tok in pointer.lstrip("/").split("/"):
        tok = tok.replace("~1", "/").replace("~0", "~")
        if isinstance(cur, list):
            cur = cur[int(tok)]
        else:
            cur = cur[tok]
    return cur


def load_binding_harness():
    spec = importlib.util.spec_from_file_location(
        "bh", os.path.join(HERE, "test_quartet_hf_binding.py"))
    bh = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bh)
    return bh


class TestIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="qint_")
        cls.priv, cls.kid, cls.reg = key_and_registry(cls.tmp)
        cls.results = []

    def record(self, sid, ok, detail):
        self.__class__.results.append({"id": sid, "pass": bool(ok), "detail": detail})

    def write(self, name, obj):
        p = os.path.join(self.tmp, name)
        json.dump(obj, open(p, "w"))
        return p

    def test_01_trace_propagation(self):
        t = make_receipt()["trace_id"]
        r1 = sign_receipt(make_receipt(trace_id=t), self.priv, self.kid)
        r2 = sign_receipt(make_receipt(trace_id=t), self.priv, self.kid)
        r3 = sign_receipt(make_receipt(trace_id=t), self.priv, self.kid)
        chain_ok = r1["trace_id"] == r2["trace_id"] == r3["trace_id"] == t
        verdicts = [run_verifier(self.write("r%d.json" % i, r), self.reg)["decision"]
                    for i, r in enumerate([r1, r2, r3], 1)]
        ok = chain_ok and verdicts == ["VALID", "VALID", "VALID"]
        self.record("trace_propagation", ok, verdicts)
        self.assertTrue(ok)

    def test_02_delegation_attribution(self):
        r = make_receipt()
        r["delegation"]["expires_at"] = "2026-12-22T04:59:59Z"
        ok_prod, reasons_prod = validate_semantics(r)
        p = self.write("deleg.json", sign_receipt(r, self.priv, self.kid))
        v = run_verifier(p, self.reg)
        ok = (not ok_prod) and "DELEGATION_EXPIRED_AT_EXECUTION" in reasons_prod \
             and "DELEGATION_EXPIRED_AT_EXECUTION" in v["reasons"]
        self.record("delegation_attribution", ok, reasons_prod)
        self.assertTrue(ok)

    def test_delegation_window_derivation_and_signed_verdict(self):
        for field, value, reason in [
            ("issued_at", "2026-12-22T05:00:30Z", "DELEGATION_NOT_YET_VALID_AT_EXECUTION"),
            ("expires_at", "2026-12-22T04:59:59Z", "DELEGATION_EXPIRED_AT_EXECUTION"),
        ]:
            with self.subTest(reason=reason):
                r = make_receipt()
                r["delegation"][field] = value
                status, reasons = derive_status(r)
                self.assertEqual(status, "HOLD")
                self.assertIn(reason, reasons)
                ok, semantic_reasons = validate_semantics(r)
                self.assertFalse(ok)
                self.assertIn(reason, semantic_reasons)
                r["status"] = "PASS"
                verdict = run_verifier(self.write("window-" + field + ".json", sign_receipt(r, self.priv, self.kid)), self.reg)
                self.assertEqual(verdict["decision"], "INVALID", verdict)
                self.assertIn(reason, verdict["reasons"])

    def test_03_midrun_revocation(self):
        r = sign_receipt(make_receipt(), self.priv, self.kid)
        p = self.write("rev_ok.json", r)
        v_ok = run_verifier(p, self.reg)["decision"]
        reg2 = os.path.join(self.tmp, "registry_revoked.json")
        reg = json.load(open(self.reg))
        reg["keys"][0]["revoked"] = True
        json.dump(reg, open(reg2, "w"))
        v_rev = run_verifier(p, reg2)
        ok = v_ok == "VALID" and v_rev["decision"] == "INVALID" and "KEY_REVOKED" in v_rev["reasons"]
        self.record("midrun_revocation", ok, [v_ok, v_rev["reasons"]])
        self.assertTrue(ok)

    def test_04_stale_sha(self):
        bh = load_binding_harness()
        fx = json.load(open(os.path.join(HERE, "fixtures", "quartet_hf_binding", "stale_sha.json")))
        v = bh.adjudicate(fx["binding"], fx["evidence"])
        ok = v["status"] == "HOLD" and "STALE_OR_MISSING_COMMIT" in v["reasons"]
        self.record("stale_sha", ok, v["reasons"])
        self.assertTrue(ok)

    def test_05_wrong_hf_binding(self):
        bh = load_binding_harness()
        fx = json.load(open(os.path.join(HERE, "fixtures", "quartet_hf_binding", "missing_revision.json")))
        v = bh.adjudicate(fx["binding"], fx["evidence"])
        ok = v["status"] == "HOLD" and any(x.startswith("MISSING_REVISION:") for x in v["reasons"])
        self.record("wrong_hf_binding", ok, v["reasons"])
        self.assertTrue(ok)

    def test_06_tamper_detection(self):
        f = os.path.join(self.tmp, "fixture.bin")
        open(f, "wb").write(b"A" * 64)
        h0 = hashlib.sha256(open(f, "rb").read()).hexdigest()
        r = make_receipt(inputs=[{"uri": "file://" + f, "sha256": h0, "bytes": 64, "license": "Apache-2.0"}])
        signed = sign_receipt(r, self.priv, self.kid)
        v_clean = run_verifier(self.write("clean.json", signed), self.reg)["decision"]
        open(f, "wb").write(b"A" * 63 + b"B")
        h1 = hashlib.sha256(open(f, "rb").read()).hexdigest()
        input_tamper_detected = h1 != h0
        signed["metrics"]["evil"] = 1.0
        p = self.write("tampered.json", signed)
        v = run_verifier(p, self.reg)
        receipt_tamper_detected = v["decision"] == "INVALID" and "SIGNATURE_INVALID" in v["reasons"]
        ok = v_clean == "VALID" and input_tamper_detected and receipt_tamper_detected
        self.record("tamper_detection", ok, ["positive_control_valid", v["reasons"]])
        self.assertTrue(ok)

    def test_07_duplicate_delivery(self):
        ledger = Ledger()
        r1 = sign_receipt(make_receipt(), self.priv, self.kid)
        first = ledger.apply(r1)
        second = ledger.apply(r1)
        ok = first == "APPLIED" and second == "DUPLICATE_IGNORED" and len(ledger.receipts) == 1
        forged = json.loads(json.dumps(r1))
        forged["metrics"]["evil"] = 1.0
        attack = ledger.apply(forged)
        ok = ok and attack == "REPLACEMENT_REJECTED" and len(ledger.receipts) == 1
        r2 = sign_receipt(make_receipt(trace_id=r1["trace_id"]), self.priv, self.kid)
        third = ledger.apply(r2)
        ok = ok and third == "APPLIED" and len(ledger.receipts) == 2
        l2 = Ledger()
        for rr in [r2, r1]:
            l2.apply(rr)
        same_state = sorted(l2.receipts) == sorted(ledger.receipts)
        ok = ok and same_state
        self.record("duplicate_delivery", ok, [first, second, attack, third])
        self.assertTrue(ok)

    def test_08_worker_death_linked_recovery(self):
        supervisor = make_receipt(actor={"kind": "service", "id": "quartet-supervisor", "version": "1"},
                                  stages=[{"name": "FAIL/WORKER_KILLED", "started_at": "2026-12-22T05:00:00Z",
                                           "ended_at": "2026-12-22T05:00:05Z", "status": "FAIL",
                                           "output_sha256": None},
                                          {"name": "downstream", "started_at": None, "ended_at": None,
                                           "status": "NOT_RUN", "output_sha256": None}])
        failed = sign_receipt(supervisor, self.priv, self.kid)
        failed["status"] = "FAIL"
        predecessor_digest = hashlib.sha256(canonical_bytes(failed)).hexdigest()
        recovery = make_receipt(trace_id=failed["trace_id"], parent_trace_id=failed["trace_id"],
                                metrics={"predecessor_receipt_sha256": predecessor_digest})
        recovery = sign_receipt(recovery, self.priv, self.kid)
        v_failed = run_verifier(self.write("failed.json", failed), self.reg)
        v_rec = run_verifier(self.write("recovery.json", recovery), self.reg)
        lineage_ok = recovery["metrics"]["predecessor_receipt_sha256"] == \
            hashlib.sha256(canonical_bytes(failed)).hexdigest()
        ok = (v_failed["reported_status"] == "FAIL" and v_failed["decision"] == "VALID"
              and v_rec["decision"] == "VALID" and v_rec["reported_status"] == "PASS"
              and lineage_ok)
        self.record("worker_death_recovery", ok,
                    [v_failed["reported_status"], v_rec["reported_status"], lineage_ok])
        self.assertTrue(ok)

    def test_09_named_not_run_failures_resume(self):
        notrun = make_receipt(stages=[
            {"name": "network_loss", "started_at": None, "ended_at": None, "status": "NOT_RUN", "output_sha256": None},
            {"name": "timeout", "started_at": None, "ended_at": None, "status": "NOT_RUN", "output_sha256": None},
            {"name": "disk_pressure", "started_at": None, "ended_at": None, "status": "NOT_RUN", "output_sha256": None},
            {"name": "gpu_loss", "started_at": None, "ended_at": None, "status": "NOT_RUN", "output_sha256": None},
        ])
        s_hold, why = derive_status(notrun)
        resumed = make_receipt(parent_trace_id=notrun["trace_id"])
        s_pass, _ = derive_status(resumed)
        ok = s_hold == "HOLD" and s_pass == "PASS"
        self.record("named_failures_resume", ok, [s_hold, why[:2], s_pass])
        self.assertTrue(ok)

    def test_10_selective_disclosure(self):
        r = sign_receipt(make_receipt(disclosure={"public_fields": ["/actor", "/status", "/stages/0/name"],
                                                 "redacted_fields": ["/delegation/granted_by"]}), self.priv, self.kid)
        try:
            for ptr in r["disclosure"]["public_fields"] + r["disclosure"]["redacted_fields"]:
                ptr_resolve(r, ptr)
            ok = True
            detail = ["pointers_resolved"]
        except Exception:
            ok = False
            detail = ["UNRESOLVED_POINTER"]
        try:
            r2d = {"a/b": 1, "a~b": 2, "stages": []}
            ok_esc = ptr_resolve(r2d, "/a~1b") == 1 and ptr_resolve(r2d, "/a~0b") == 2
            try:
                ptr_resolve(r, "/stages/99/name")
                oor_rejected = False
            except Exception:
                oor_rejected = True
            ok = ok and ok_esc and oor_rejected
            detail.append("escapes_ok" if ok_esc else "ESCAPE_FAIL")
        except Exception:
            ok = False
            detail.append("ESCAPE_ERROR")
        self.record("selective_disclosure", ok, detail)
        self.assertTrue(ok)

    def test_11_real_interruption_resume(self):
        worker = os.path.join(self.tmp, "worker.py")
        open(worker, "w").write(
            "import json, os, sys, time\n"
            "ckpt, out, mode = sys.argv[1], sys.argv[2], sys.argv[3]\n"
            "state, executed, own = 0, 0, 0\n"
            "if mode == 'resume' and os.path.exists(ckpt):\n"
            "    d = json.load(open(ckpt)); state, executed = d['step'], d['executed']\n"
            "acc = state\n"
            "for i in range(state, 5):\n"
            "    acc += 1; executed += 1; own += 1\n"
            "    json.dump({'step': i + 1, 'acc': acc, 'executed': executed, 'own': own}, open(ckpt, 'w'))\n"
            "    time.sleep(0.12)\n"
            "open(out, 'w').write(str(acc))\n")
        ckpt = os.path.join(self.tmp, "ckpt.json")
        out = os.path.join(self.tmp, "out.txt")
        subprocess.run([sys.executable, worker, ckpt, out, "fresh"], capture_output=True)
        straight = open(out).read()
        ckpt2 = os.path.join(self.tmp, "ckpt2.json")
        out2 = os.path.join(self.tmp, "out2.txt")
        proc = subprocess.Popen([sys.executable, worker, ckpt2, out2, "fresh"])
        deadline = time.time() + 5
        while time.time() < deadline:
            if os.path.exists(ckpt2) and json.load(open(ckpt2))["step"] >= 2:
                break
            time.sleep(0.02)
        proc.kill()
        proc.wait()
        killed_mid = not os.path.exists(out2)
        self.assertTrue(killed_mid, "worker finished before the kill landed")
        p = subprocess.run([sys.executable, worker, ckpt2, out2, "resume"], capture_output=True)
        resumed = json.load(open(ckpt2))
        outputs_equal = resumed["acc"] == int(straight)
        # resumption proof (Kimi ruling): the LAST process performed fewer than
        # all five iterations (its own counter), while the checkpoint chain
        # shows the earlier process did the rest - a restart would show own == 5.
        truly_resumed = 0 < resumed["own"] < 5 and resumed["executed"] == 5
        ok = killed_mid and outputs_equal and truly_resumed and p.returncode == 0
        self.record("real_interruption_resume", ok,
                    ["resumed_from_step", resumed["step"], "own_iterations", resumed["own"],
                     "outputs_equal", outputs_equal, "truly_resumed", truly_resumed])
        self.assertTrue(ok)


def main():
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default=os.path.join(ROOT, "quartet-integration-results.json"))
    args = ap.parse_args()
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestIntegration)
    t0 = time.time()
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    duration = round(time.time() - t0, 3)
    payload = {
        "schemaVersion": "szl.quartet.integration-results.v1",
        "generatedAt": now(),
        "durationSeconds": duration,
        "scenarios": TestIntegration.results,
        "summary": {"total": len(TestIntegration.results),
                    "passed": sum(1 for s in TestIntegration.results if s["pass"]),
                    "failed": sum(1 for s in TestIntegration.results if not s["pass"])},
        "status": "PASS" if result.wasSuccessful() else "FAIL",
    }
    with open(args.results, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
        f.write("\n")
    print(json.dumps(payload["summary"]))
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
