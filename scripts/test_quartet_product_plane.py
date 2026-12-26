#!/usr/bin/env python3
"""Product plane contract tests (issue #69), key registry contract (issue #70),
and PROV read-only mapping (issue #71)."""
import base64
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from product.read_model import build_read_model, sign_read_model, verify_read_model, source_identity  # noqa: E402
from product.evidence import (  # noqa: E402
    COFFEE_PRIMARY, COFFEE_SECOND, COMPARISON, DEPLOYMENT, DEPLOYMENT_DOMAIN, DEPLOYMENT_SIGNATURE,
    DOMAIN, REGISTRY, SECOND_OBSERVATION, SECOND_SIGNATURE, evaluate_second_environment,
    load_deployment_record, load_product_evidence, verify_detached_signature)
from product.server import ProductState, make_handler  # noqa: E402
from quartet_receipts.key_registry import (  # noqa: E402
    SCHEMA, check_private_key_custody, validate_registry)
from quartet_receipts.signing import generate_keypair, key_id_for_private  # noqa: E402
from research.prov.prov_mapping import map_fixture  # noqa: E402
from http.server import ThreadingHTTPServer  # noqa: E402
from cryptography.hazmat.primitives import serialization  # noqa: E402


def public_entry(priv, purpose="production", revoked=False, **extra):
    pem = priv.public_key().public_bytes(serialization.Encoding.PEM,
                                         serialization.PublicFormat.SubjectPublicKeyInfo)
    entry = {
        "key_id": key_id_for_private(priv),
        "public_key_pem_b64": base64.b64encode(pem).decode(),
        "valid_from": "2026-01-01T00:00:00Z",
        "valid_to": "2027-01-01T00:00:00Z",
        "revoked": revoked,
        "purpose": purpose,
        "owner": "owner-controlled-test-fixture",
    }
    entry.update(extra)
    return entry


class ReadModelTests(unittest.TestCase):
    def test_overall_never_pass_while_gates_hold(self):
        model = build_read_model(ROOT)
        self.assertEqual(model["schema"], "szl.quartet.read-model.v1")
        self.assertNotEqual(model["overall"]["status"], "PASS")
        self.assertIsNone(model["signature"])
        self.assertEqual(model["signature_status"], "UNSIGNED_PRODUCTION_KEY_NOT_PROVISIONED")
        statuses = {g["status"] for g in model["gates"]}
        self.assertTrue(statuses <= {"PASS", "HOLD", "UNKNOWN", "NOT_READY"})

    def test_stale_replay_observation_is_ignored(self):
        model = build_read_model(ROOT, replay_observation={
            "source_commit": "0" * 40, "verdict": "PASS", "signed": True})
        gate = next(g for g in model["gates"] if g["id"] == "clean_machine_replay")
        self.assertEqual(gate["status"], "HOLD")
        self.assertIn("REPLAY_OBSERVATION_STALE", gate["reasons"])

    def test_unsigned_replay_cannot_pass(self):
        head = build_read_model(ROOT)["source"]["commit"]
        model = build_read_model(ROOT, replay_observation={
            "source_commit": head, "verdict": "PASS", "signed": False})
        gate = next(g for g in model["gates"] if g["id"] == "clean_machine_replay")
        self.assertNotEqual(gate["status"], "PASS")

    def test_sign_and_verify_roundtrip_and_tamper(self):
        priv, kid = generate_keypair()
        registry = {"keys": [public_entry(priv)]}
        signed = sign_read_model(build_read_model(ROOT), priv, kid)
        ok, reason = verify_read_model(signed, registry)
        self.assertTrue(ok, reason)
        tampered = json.loads(json.dumps(signed))
        tampered["overall"]["status"] = "PASS"
        ok, reason = verify_read_model(tampered, registry)
        self.assertFalse(ok)
        self.assertEqual(reason, "SIGNATURE_INVALID")
        ok, reason = verify_read_model(build_read_model(ROOT), registry)
        self.assertEqual(reason, "READ_MODEL_UNSIGNED")


class ApiTests(unittest.TestCase):
    def start(self, **kw):
        state = ProductState(ROOT, **kw)
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(state))
        t = threading.Thread(target=httpd.serve_forever, daemon=True)
        t.start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        return httpd.server_address[1]

    def get(self, port, path, headers=None, method="GET"):
        req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", headers=headers or {}, method=method)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, resp.read(), dict(resp.headers)
        except urllib.error.HTTPError as e:
            return e.code, e.read(), dict(e.headers)

    def test_read_model_and_ui_and_trace(self):
        port = self.start()
        code, body, headers = self.get(port, "/v1/read-model")
        self.assertEqual(code, 200)
        model = json.loads(body)
        self.assertEqual(model["schema"], "szl.quartet.read-model.v1")
        self.assertIn("X-Trace-Id", headers)
        self.assertEqual(headers["Cache-Control"], "no-store")
        code, body, _ = self.get(port, "/")
        self.assertEqual(code, 200)
        self.assertIn(b"/v1/read-model", body)
        code, _, _ = self.get(port, "/healthz")
        self.assertEqual(code, 200)
        code, body, _ = self.get(port, "/favicon.ico")
        self.assertEqual(code, 204)
        self.assertEqual(body, b"")
        code, body, _ = self.get(port, "/readyz")
        self.assertEqual(code, 503)
        self.assertFalse(json.loads(body)["ready"])

    def test_writes_rejected_and_unknown_route(self):
        port = self.start()
        code, _, headers = self.get(port, "/v1/read-model", method="POST")
        self.assertEqual(code, 405)
        code, _, _ = self.get(port, "/nope")
        self.assertEqual(code, 404)

    def test_auth_required_when_token_configured(self):
        port = self.start(token="test-token-not-a-secret")
        code, _, _ = self.get(port, "/v1/read-model")
        self.assertEqual(code, 401)
        code, _, _ = self.get(port, "/v1/read-model", {"Authorization": "Bearer wrong"})
        self.assertEqual(code, 401)
        code, _, _ = self.get(port, "/v1/read-model", {"Authorization": "Bearer test-token-not-a-secret"})
        self.assertEqual(code, 200)

    def test_rate_limit(self):
        port = self.start(rate_limit=3, window=60)
        codes = [self.get(port, "/healthz")[0] for _ in range(5)]
        self.assertEqual(codes[:3], [200, 200, 200])
        self.assertIn(429, codes[3:])

    def test_event_history_bounded_and_recorded(self):
        port = self.start()
        self.get(port, "/healthz")
        code, body, _ = self.get(port, "/v1/events")
        self.assertEqual(code, 200)
        doc = json.loads(body)
        self.assertLessEqual(len(doc["events"]), doc["bounded_to"])
        self.assertTrue(any(e["path"] == "/healthz" for e in doc["events"]))


class KeyRegistryTests(unittest.TestCase):
    def test_empty_registry_is_not_production(self):
        v = validate_registry({"schema": SCHEMA, "keys": []})
        self.assertEqual(v["status"], "NO_PRODUCTION_KEY")
        self.assertIn("PRODUCTION_KEY_NOT_PROVISIONED", v["reasons"])

    def test_ephemeral_test_key_is_not_production(self):
        priv, _ = generate_keypair()
        v = validate_registry({"schema": SCHEMA, "keys": [public_entry(priv, purpose="test-ephemeral")]})
        self.assertEqual(v["status"], "NO_PRODUCTION_KEY")

    def test_production_entry_registered(self):
        priv, _ = generate_keypair()
        v = validate_registry({"schema": SCHEMA, "keys": [public_entry(priv)]})
        self.assertEqual(v["status"], "PRODUCTION_KEY_REGISTERED", v)

    def test_rejects_private_material_duplicates_and_bad_windows(self):
        priv, _ = generate_keypair()
        entry = public_entry(priv)
        v = validate_registry({"schema": SCHEMA, "keys": [dict(entry, private_key="nope")]})
        self.assertEqual(v["status"], "INVALID")
        v = validate_registry({"schema": SCHEMA, "keys": [entry, dict(entry)]})
        self.assertTrue(any("DUPLICATE_KEY_ID" in r for r in v["reasons"]))
        bad = dict(entry, valid_to=entry["valid_from"])
        v = validate_registry({"schema": SCHEMA, "keys": [bad]})
        self.assertTrue(any("VALIDITY_WINDOW_EMPTY" in r for r in v["reasons"]))
        mismatch = dict(entry, key_id="a" * 64)
        v = validate_registry({"schema": SCHEMA, "keys": [mismatch]})
        self.assertTrue(any("KEY_ID_MISMATCH" in r for r in v["reasons"]))

    def test_custody_rules(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            inside = repo / "key.pem"
            inside.write_text("x")
            os.chmod(inside, 0o600)
            self.assertIn("PRIVATE_KEY_INSIDE_REPOSITORY", check_private_key_custody(inside, repo))
            outside = Path(tmp) / "outside.pem"
            outside.write_text("x")
            os.chmod(outside, 0o644)
            self.assertIn("PRIVATE_KEY_PERMISSIONS_TOO_OPEN", check_private_key_custody(outside, repo))
            os.chmod(outside, 0o600)
            self.assertEqual(check_private_key_custody(outside, repo), [])
            link = Path(tmp) / "link.pem"
            link.symlink_to(outside)
            self.assertEqual(check_private_key_custody(link, repo), ["PRIVATE_KEY_IS_SYMLINK"])


class ProvMappingTests(unittest.TestCase):
    def test_declared_but_unread_is_not_used_or_derived(self):
        result = map_fixture({
            "declared_inputs": ["A", "B"],
            "reads": [{"input": "A", "observed": True}],
            "influence_evidence": [],
            "generated_at": "2026-12-26T10:00:00Z",
            "downstream_uses": [{"at": "2026-12-26T10:00:01Z"}],
            "producer_account": "producer",
            "verifier_account": "verifier",
            "authorization": {"decision": "ALLOW"},
        })
        self.assertEqual(result["used"], ["A"])
        self.assertEqual(result["declared_but_not_read"], ["B"])
        self.assertNotIn("B", result["used"])
        self.assertNotIn("B", result["derived_from"])
        self.assertEqual(result["derived_from"], [])
        self.assertFalse(result["prov_compliance_claimed"])

    def test_derivation_requires_influence_of_a_read_input(self):
        result = map_fixture({
            "declared_inputs": ["A", "B"],
            "reads": [{"input": "A", "observed": True}],
            "influence_evidence": [
                {"from_input": "A", "kind": "influence"},
                {"from_input": "B", "kind": "influence"},
            ],
        })
        self.assertEqual(result["derived_from"], ["A"])
        self.assertIn("DERIVATION_WITHOUT_OBSERVED_USAGE:B", result["holds"])

    def test_use_before_generation_and_delegation_not_permission(self):
        result = map_fixture({
            "declared_inputs": ["A"],
            "reads": [{"input": "A", "observed": True}],
            "generated_at": "2026-12-26T10:00:00Z",
            "downstream_uses": [{"at": "2026-12-26T09:59:59Z"}],
            "producer_account": "same",
            "verifier_account": "same",
            "delegation": {"granted_by": "owner"},
            "authorization": {"decision": "DENY"},
        })
        self.assertIn("USE_PRECEDES_GENERATION", result["holds"])
        self.assertIn("PRODUCER_AND_VERIFIER_NOT_SEPARATE", result["holds"])
        self.assertIn("DELEGATION_LABEL_IS_NOT_PERMISSION", result["holds"])
        self.assertFalse(result["delegation_is_permission"])




class CommittedEvidenceTests(unittest.TestCase):
    def test_server_verifies_detached_signature_and_registers_production_key(self):
        port = ApiTests.start(self)
        code, body, _ = ApiTests.get(self, port, "/v1/read-model")
        self.assertEqual(code, 200)
        model = json.loads(body)
        replay = next(g for g in model["gates"] if g["id"] == "clean_machine_replay")
        key = next(g for g in model["gates"] if g["id"] == "production_signing_key")
        self.assertTrue(replay["evidence"]["detached_signature_verified"])
        binding = replay["evidence"]["commit_binding"]
        if binding["applies"] and replay["evidence"]["second_environment_recorded"]:
            self.assertEqual(replay["status"], "PASS", replay)
            self.assertIn(binding["reason"], {"EXACT_SOURCE_COMMIT", "EVIDENCE_ONLY_DESCENDANT"})
        elif binding["applies"]:
            self.assertEqual(replay["status"], "HOLD", replay)
        else:
            self.assertEqual(replay["status"], "HOLD", replay)
            self.assertIn("REPLAY_OBSERVATION_STALE", replay["reasons"])
        second = replay["evidence"]["second_environment_recorded"]
        self.assertEqual(second, (ROOT / SECOND_OBSERVATION).exists() and second)
        if binding["applies"] and not second:
            self.assertEqual(replay["status"], "HOLD", replay)
            self.assertIn("SECOND_ENVIRONMENT_NOT_RECORDED", replay["reasons"])
        self.assertEqual(key["status"], "PASS", key)
        self.assertNotEqual(model["overall"]["status"], "PASS")
        self.assertIsNone(model["signature"])

    def test_tampered_observation_does_not_pass(self):
        obs = (ROOT / "receipts/quartet/clean-replay-observation-forever-home.json").read_bytes()
        sig = json.loads((ROOT / "receipts/quartet/clean-replay-observation-forever-home.signature.json").read_text())
        registry = json.loads((ROOT / "registry/quartet-key-registry.json").read_text())
        ok, reason = verify_detached_signature(obs, sig, registry)
        self.assertTrue(ok, reason)
        ok, reason = verify_detached_signature(obs + b" ", sig, registry)
        self.assertFalse(ok)
        bad = dict(sig)
        bad["signature_b64url"] = "A" * len(sig["signature_b64url"])
        ok, reason = verify_detached_signature(obs, bad, registry)
        self.assertFalse(ok)
        self.assertEqual(reason, "SIGNATURE_INVALID")

    def test_unrelated_served_commit_does_not_pass(self):
        served = source_identity(ROOT)["commit"]
        observation, registry = load_product_evidence(ROOT, served)
        self.assertTrue(observation["detached_signature_verified"])
        self.assertEqual(registry["status"], "PRODUCTION_KEY_REGISTERED")
        stale = load_product_evidence(ROOT, "0" * 40)[0]
        self.assertNotEqual(stale.get("verdict"), "PASS")
        self.assertFalse(stale["commit_binding"]["applies"])


def detached(priv, data: bytes, domain: bytes, source_commit=None):
    import hashlib
    raw = priv.sign(domain + bytes([0]) + data)
    return {
        "schema": "szl.quartet.replay-observation-signature.v1",
        "algorithm": "Ed25519",
        "domain": domain.decode("ascii"),
        "key_id": key_id_for_private(priv),
        "observation_sha256": hashlib.sha256(data).hexdigest(),
        "observation_bytes": len(data),
        "signature_b64url": base64.urlsafe_b64encode(raw).decode().rstrip("="),
        "signed_at": "2026-06-01T00:00:00Z",
        "source_commit": source_commit,
    }


class SecondEnvironmentAndDeploymentTests(unittest.TestCase):
    COMMIT = "a" * 40

    def observation(self, host, coffee_sha):
        return {
            "schema": "szl.quartet.clean-replay-observation.v1",
            "source_commit": self.COMMIT,
            "checkout_clean_before": True,
            "checkout_clean_after": True,
            "hold_reasons": ["OWNER_SIGNER_UNAVAILABLE", "OBSERVATION_UNSIGNED"],
            "environment": {"hostname_sha256": host, "platform": "p-" + host},
            "steps": [{"id": "python-suite", "status": "PASS", "exit_code": 0}],
            "coffee_receipt_sha256": coffee_sha,
            "verdict": "HOLD",
        }

    def build(self, tmp: Path, *, second_host="h2", coffee_b_extra=None, sign_second=True):
        import hashlib
        priv, _ = generate_keypair()
        self.priv = priv
        registry = {"schema": SCHEMA, "keys": [public_entry(priv)]}
        (tmp / "registry").mkdir(parents=True, exist_ok=True)
        (tmp / "receipts/quartet").mkdir(parents=True, exist_ok=True)
        (tmp / REGISTRY).write_text(json.dumps(registry))
        coffee_a = json.dumps({"created_at": "x", "alpha": 1}).encode()
        coffee_b_doc = {"created_at": "y", "alpha": 1}
        coffee_b_doc.update(coffee_b_extra or {})
        coffee_b = json.dumps(coffee_b_doc).encode()
        (tmp / COFFEE_PRIMARY).write_bytes(coffee_a)
        (tmp / COFFEE_SECOND).write_bytes(coffee_b)
        sa, sb = hashlib.sha256(coffee_a).hexdigest(), hashlib.sha256(coffee_b).hexdigest()
        primary = self.observation("h1", sa)
        second_bytes = json.dumps(self.observation(second_host, sb)).encode()
        (tmp / SECOND_OBSERVATION).write_bytes(second_bytes)
        if sign_second:
            (tmp / SECOND_SIGNATURE).write_text(json.dumps(detached(priv, second_bytes, DOMAIN, self.COMMIT)))
        (tmp / COMPARISON).write_text(json.dumps({
            "schema": "szl.quartet.clean-replay-comparison.v1", "source_commit": self.COMMIT,
            "agreement": True, "environments_distinct": True,
            "coffee_receipt_sha256": {"a": sa, "b": sb}}))
        return primary, registry

    def test_signed_distinct_agreeing_second_environment_is_recorded(self):
        with tempfile.TemporaryDirectory() as d:
            primary, registry = self.build(Path(d))
            result = evaluate_second_environment(Path(d), primary, registry)
            self.assertTrue(result["recorded"], result)

    def test_same_host_is_not_independent(self):
        with tempfile.TemporaryDirectory() as d:
            primary, registry = self.build(Path(d), second_host="h1")
            result = evaluate_second_environment(Path(d), primary, registry)
            self.assertFalse(result["recorded"])
            self.assertIn("ENVIRONMENTS_NOT_DISTINCT", result["reasons"])

    def test_unsigned_or_tampered_second_environment_is_not_recorded(self):
        with tempfile.TemporaryDirectory() as d:
            primary, registry = self.build(Path(d), sign_second=False)
            self.assertIn("SECOND_SIGNATURE_ABSENT",
                          evaluate_second_environment(Path(d), primary, registry)["reasons"])
        with tempfile.TemporaryDirectory() as d:
            primary, registry = self.build(Path(d))
            path = Path(d) / SECOND_OBSERVATION
            path.write_bytes(path.read_bytes() + b" ")
            result = evaluate_second_environment(Path(d), primary, registry)
            self.assertFalse(result["recorded"])

    def test_coffee_content_divergence_is_not_hidden(self):
        with tempfile.TemporaryDirectory() as d:
            primary, registry = self.build(Path(d), coffee_b_extra={"alpha": 2})
            result = evaluate_second_environment(Path(d), primary, registry)
            self.assertIn("COFFEE_CONTENT_MISMATCH", result["reasons"])

    def deployment(self, tmp: Path, checks_ok=True, url="https://example.invalid/"):
        record = {"schema": "szl.quartet.product-plane-deployment.v1", "issue": 69,
                  "url": url, "deployed_commit": self.COMMIT,
                  "checks": {n: {"status": "PASS" if checks_ok else "FAIL"}
                             for n in ("healthz", "root_ui", "read_model", "edge_render")}}
        data = json.dumps(record).encode()
        (tmp / DEPLOYMENT).write_bytes(data)
        (tmp / DEPLOYMENT_SIGNATURE).write_text(json.dumps(detached(self.priv, data, DEPLOYMENT_DOMAIN)))

    def test_deployment_record_gates_product_plane(self):
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            self.build(tmp)
            self.assertIsNone(load_deployment_record(tmp, self.COMMIT))
            self.deployment(tmp)
            self.assertEqual(load_deployment_record(tmp, self.COMMIT)["status"], "PASS")
            self.assertEqual(load_deployment_record(tmp, "b" * 40)["status"], "HOLD")
            model = build_read_model(ROOT, deployment=load_deployment_record(tmp, self.COMMIT))
            gate = next(g for g in model["gates"] if g["id"] == "product_plane")
            self.assertEqual(gate["status"], "PASS")

    def test_failed_check_or_bad_signature_holds_deployment(self):
        with tempfile.TemporaryDirectory() as d:
            tmp = Path(d)
            self.build(tmp)
            self.deployment(tmp, checks_ok=False)
            res = load_deployment_record(tmp, self.COMMIT)
            self.assertEqual(res["status"], "HOLD")
            self.assertIn("DEPLOYMENT_CHECK_NOT_PASS:edge_render", res["reasons"])
            self.deployment(tmp)
            (tmp / DEPLOYMENT).write_bytes((tmp / DEPLOYMENT).read_bytes() + b" ")
            self.assertEqual(load_deployment_record(tmp, self.COMMIT)["status"], "HOLD")
            model = build_read_model(ROOT, deployment=load_deployment_record(tmp, self.COMMIT))
            gate = next(g for g in model["gates"] if g["id"] == "product_plane")
            self.assertEqual(gate["status"], "HOLD")


if __name__ == "__main__":
    unittest.main(verbosity=2)
