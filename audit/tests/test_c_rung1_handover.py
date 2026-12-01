"""Fail-closed checks for the rung-C PR#1 handover artifacts (stdlib only).

Verifies that the c-rung1 manifest pins match the committed repo blobs, that
every witnessed C invariant is grounded in a landed, green receipt with the
cited check names present and green, that KV-008 is honestly labeled as a
design target, and that the cache-key rule excludes volatile fields and
forbids raw receipt hashes as keys.

Standalone: python -m unittest audit.tests.test_c_rung1_handover -v
CI wiring arrives with the PR#2 harness (this PR is propose-only data).
"""
import hashlib
import json
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
C = ROOT / "audit" / "c"


def blob(repo_path):
    return subprocess.run(
        ["git", "cat-file", "blob", "HEAD:" + repo_path],
        capture_output=True, check=True, cwd=str(ROOT)).stdout


class TestCRung1Handover(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = json.loads((C / "c-rung1.manifest.json").read_text(encoding="utf-8"))
        cls.state_inv = json.loads((C / "state-invariants.json").read_text(encoding="utf-8"))
        cls.blockkv = json.loads((C / "blockkv.schema.json").read_text(encoding="utf-8"))

    def test_manifest_pins_match_committed_blobs(self):
        pins = self.manifest.get("pins", {})
        self.assertTrue(pins, "manifest pins empty")
        for path, sha in pins.items():
            self.assertEqual(
                hashlib.sha256(blob(path)).hexdigest(), sha,
                "pin mismatch for " + path)

    def test_this_pr_files_pinned_where_declared(self):
        for path, sha in self.manifest.get("this_pr_files", {}).items():
            if sha is None:
                continue
            self.assertEqual(
                hashlib.sha256(blob(path)).hexdigest(), sha,
                "pin mismatch for new file " + path)

    def test_every_witnessed_invariant_grounded_in_green_receipt(self):
        invs = self.state_inv.get("invariants", [])
        self.assertEqual(len(invs), 8, "expected KV-001..KV-008")
        seen = set()
        for e in invs:
            iid = e.get("invariant_id")
            self.assertNotIn(iid, seen)
            seen.add(iid)
            if e.get("status") != "witnessed_from_D":
                continue
            g = e.get("grounded_by", {})
            receipt = g.get("receipt")
            self.assertTrue(receipt, iid + " missing grounding receipt")
            doc = json.loads(blob(receipt))
            self.assertIs(doc.get("all_ok"), True, iid + " grounding receipt not green")
            self.assertIs(doc.get("tree_clean"), True, iid + " grounding receipt tree not clean")
            checks = {c.get("name"): c for c in doc.get("checks", [])}
            for name in g.get("checks", []):
                self.assertIn(name, checks, iid + " cites unknown check " + name)
                self.assertIs(checks[name].get("ok"), True,
                              iid + " cites non-green check " + name)

    def test_kv008_honestly_labeled_design_target(self):
        kv8 = [e for e in self.state_inv.get("invariants", [])
               if e.get("invariant_id") == "KV-008"]
        self.assertEqual(len(kv8), 1)
        self.assertEqual(kv8[0].get("status"), "design_target_not_yet_witnessed",
                         "KV-008 must not be claimed witnessed before the PR#3 differential measures it")

    def test_cache_key_rule(self):
        ck = self.blockkv.get("cache_key", {})
        self.assertIn("created_at", ck.get("volatile_fields_excluded_from_key", []),
                      "created_at must be excluded from cache keys")
        forbidden = " ".join(ck.get("forbidden_key_sources", []))
        self.assertIn("raw_receipt_sha256", forbidden,
                      "raw receipt hashes must be forbidden as cache keys")

    def test_cache_off_default_and_no_impl_claim(self):
        self.assertIs(self.blockkv.get("cache_off_default"), True)
        self.assertEqual(self.manifest.get("behavior_change"), "none")

    def test_frozen_base_consistent(self):
        self.assertEqual(self.manifest.get("frozen_d_base"),
                         "26bf6eebc29e756b1d3e37268965f3a4a3635d2d")
        p03 = json.loads(blob("audit/receipts/szl-verified-frontier/pass03_language_fail_closed.json"))
        self.assertEqual(p03.get("base_commit"), self.manifest.get("frozen_d_base"))


if __name__ == "__main__":
    unittest.main()
