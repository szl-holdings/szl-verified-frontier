"""Independence tests for verifier/verify.py.

The verifier must:
  - never import the producer package (checked by source inspection),
  - carry a byte-identical pinned schema copy (checked by hash),
  - reach the right verdict on valid, tampered, revoked, and dishonest-PASS receipts,
  - work when run as a plain subprocess with no producer on sys.path.
"""
import base64
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
VERIFIER = os.path.join(ROOT, "verifier", "verify.py")
SCHEMA = os.path.join(ROOT, "schemas", "receipt-v1.json")
SCHEMA_COPY = os.path.join(ROOT, "verifier", "receipt-v1.schema.json")


def make_key_and_registry(path_prefix, revoked=False, valid_to="2099-01-01T00:00:00Z"):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    priv = Ed25519PrivateKey.generate()
    der = priv.public_key().public_bytes(serialization.Encoding.DER,
                                        serialization.PublicFormat.SubjectPublicKeyInfo)
    kid = hashlib.sha256(der).hexdigest()
    pem = priv.public_key().public_bytes(serialization.Encoding.PEM,
                                         serialization.PublicFormat.SubjectPublicKeyInfo)
    reg = {"keys": [{"key_id": kid,
                     "public_key_pem_b64": base64.b64encode(pem).decode("ascii"),
                     "valid_from": "2026-01-01T00:00:00Z", "valid_to": valid_to,
                     "revoked": revoked, "note": "ephemeral test key"}]}
    reg_path = path_prefix + ".registry.json"
    with open(reg_path, "w") as f:
        json.dump(reg, f)
    return priv, kid, reg_path


def signed_fixture(path, priv, kid, mutate=None, **over):
    sys.path.insert(0, ROOT)
    from quartet_receipts.receipt import build, derive_status
    from quartet_receipts.signing import sign_receipt
    actor = {"kind": "agent", "id": "cto-seat", "version": "lap267"}
    delegation = {"granted_by": "stephenlutar2-hash", "scope": "propose-only",
                  "issued_at": "2026-12-22T00:00:00Z", "expires_at": "2026-12-23T00:00:00Z"}
    authorization = {"policy_sha256": "3c162cdde461c58bdb77085e56018821df57eedb85f527b79c4b2cdf5207c6a8",
                     "decision": "ALLOW", "reason": "owner directive 2026-12-22, propose-only scope"}
    source = {"repo": "szl-holdings/szl-verified-frontier",
              "commit": "0e239cc7f2292fed116c63c0b2749b1cf9e7c790", "dirty": False}
    inputs = [{"uri": "in://x", "sha256": "bb" * 32, "bytes": 10, "license": "Apache-2.0"}]
    env = {"os": "linux", "python": "3.12", "cuda": None, "gpu": None, "kernel": "6.8.0"}
    stages = [{"name": "s", "started_at": "2026-12-22T03:00:00Z",
               "ended_at": "2026-12-22T03:00:10Z", "status": "PASS", "output_sha256": "cc" * 32}]
    stages_over = over.pop("stages", None) if "stages" in over else stages
    r = build(actor, delegation, authorization, source, inputs, env, stages_over,
              parity={"semantic": "PASS", "numeric_tolerance": 0.0})
    # honest status derivation before signing (never a defaulted PASS)
    status, _ = derive_status(r)
    r["status"] = status
    for k, v in over.items():
        r[k] = v
    signed = sign_receipt(r, priv, kid)
    if mutate:
        mutate(signed)
    with open(path, "w") as f:
        json.dump(signed, f)
    return path


def run_verifier(receipt, registry, at_time="2026-12-22T06:00:00Z"):
    env = dict(os.environ)
    env["PYTHONPATH"] = ""  # no producer on the path: verifier must stand alone
    p = subprocess.run([sys.executable, VERIFIER, receipt, registry, "--at-time", at_time],
                       capture_output=True, text=True, env=env)
    return json.loads(p.stdout)


class TestIndependence(unittest.TestCase):
    def test_verifier_never_imports_producer(self):
        src = open(VERIFIER, encoding="utf-8").read()
        imports = re.findall(r"^\s*(?:import|from)\s+quartet_receipts.*$", src, re.M)
        self.assertEqual(imports, [], "verifier imports the producer: %r" % imports)

    def test_schema_copy_pinned(self):
        a = open(SCHEMA, "rb").read()
        b = open(SCHEMA_COPY, "rb").read()
        self.assertEqual(hashlib.sha256(a).hexdigest(), hashlib.sha256(b).hexdigest())


class TestVerdicts(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="qverify_")
        self.priv, self.kid, self.reg = make_key_and_registry(os.path.join(self.tmp, "k"))

    def test_valid_receipt(self):
        p = signed_fixture(os.path.join(self.tmp, "ok.json"), self.priv, self.kid)
        v = run_verifier(p, self.reg)
        self.assertEqual(v["decision"], "VALID", v)
        self.assertEqual(v["reported_status"], "PASS")

    def test_tampered_receipt(self):
        p = signed_fixture(os.path.join(self.tmp, "bad.json"), self.priv, self.kid,
                           mutate=lambda r: r["metrics"].update({"evil": 1}))
        v = run_verifier(p, self.reg)
        self.assertEqual(v["decision"], "INVALID")
        self.assertIn("SIGNATURE_INVALID", v["reasons"])

    def test_dishonest_pass(self):
        stages = [{"name": "s", "started_at": None, "ended_at": None,
                   "status": "NOT_RUN", "output_sha256": None}]
        p = signed_fixture(os.path.join(self.tmp, "lying.json"), self.priv, self.kid,
                           stages=stages)  # build defaults status NOT_READY? force PASS after
        d = json.load(open(p))
        d["status"] = "PASS"
        # re-sign not possible here without producer; mutate-and-break signature is
        # itself a detectable lie, so assert the honesty check on an unsigned receipt:
        d["signature"] = {"algorithm": "Ed25519", "key_id": self.kid, "value": "A" * 86}
        json.dump(d, open(p, "w"))
        v = run_verifier(p, self.reg)
        self.assertEqual(v["decision"], "INVALID")
        self.assertTrue(any(x.startswith("PASS_WITH") for x in v["reasons"]), v)

    def test_signed_vacuous_or_unbound_pass_rejected(self):
        stage = {"name": "s", "started_at": "2026-12-22T03:00:00Z",
                 "ended_at": "2026-12-22T03:00:10Z", "status": "PASS",
                 "output_sha256": "cc" * 32}
        cases = [
            ([], "PASS_WITHOUT_STAGE_EVIDENCE"),
            ([dict(stage, output_sha256=None)], "PASS_STAGE_WITHOUT_OUTPUT_HASH:s"),
            ([dict(stage, ended_at=None)], "PASS_STAGE_TIME_INVALID:s"),
            ([dict(stage, ended_at="2026-12-22T02:00:00Z")], "PASS_STAGE_TIME_REVERSED:s"),
            ([stage, dict(stage)], "PASS_WITH_INVALID_OR_DUPLICATE_STAGE_NAME"),
        ]
        for i, (stages, reason) in enumerate(cases):
            with self.subTest(reason=reason):
                p = signed_fixture(os.path.join(self.tmp, "case-%d.json" % i),
                                   self.priv, self.kid, stages=stages, status="PASS")
                verdict = run_verifier(p, self.reg)
                self.assertEqual(verdict["decision"], "INVALID", verdict)
                self.assertIn(reason, verdict["reasons"], verdict)
                self.assertNotIn("SIGNATURE_INVALID", verdict["reasons"], verdict)

    def test_revoked_key(self):
        priv2, kid2, reg2 = make_key_and_registry(os.path.join(self.tmp, "r"), revoked=True)
        p = signed_fixture(os.path.join(self.tmp, "rev.json"), priv2, kid2)
        v = run_verifier(p, reg2)
        self.assertEqual(v["decision"], "INVALID")
        self.assertIn("KEY_REVOKED", v["reasons"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
