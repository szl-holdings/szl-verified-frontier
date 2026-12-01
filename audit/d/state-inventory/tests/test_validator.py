"""Golden-vector tests for the szl-state-inventory/v1 validator.

Runs the real validator over positive and negative goldens plus the actual
pass-01 inventory. Fail-closed: every negative golden MUST be rejected with
the expected error class; the positive golden and the real inventory MUST
validate with zero errors.
"""

import copy
import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).parent
AUDIT = HERE.parent
sys.path.insert(0, str(AUDIT / "validator"))

import validate as V  # noqa: E402

GOLDEN = AUDIT / "golden"
INVENTORY = AUDIT / "pass-01.inventory.json"


def load_golden(name):
    return json.loads((GOLDEN / name).read_text(encoding="utf-8"))


def make_minimal():
    """A tiny valid inventory used as the base for mutations."""
    sha = "a" * 40
    fact = {
        "id": "F-1",
        "repo": "demo",
        "statement": "demo fact",
        "source": {
            "kind": "code",
            "repo": "demo",
            "commit_sha": sha,
            "path": "src/demo.py",
            "line_start": 1,
            "line_end": 2,
            "blob_sha": sha,
        },
    }
    inv = {
        "id": "INV-1",
        "kind": "atomic_single_key_write",
        "params": {},
        "statement": "demo invariant",
        "status": "fact",
        "basis_ids": ["F-1"],
        "c_eligible": True,
    }
    return {
        "schema_version": "szl-state-inventory/v1",
        "audit": {
            "rung": "D",
            "pass": 1,
            "generated_utc": "2026-12-01T00:00:00Z",
            "generated_by": "test",
            "complete": False,
            "scope_note": "golden vector",
        },
        "repos": [
            {
                "repo": "demo",
                "default_branch": "main",
                "commit_sha": sha,
                "pinned_at_utc": "2026-12-01T00:00:00Z",
                "lane_policy": "read-only-audit",
                "coverage": {"complete": False, "include_paths": ["src/demo.py"], "note": "golden"},
                "state_classes": [
                    {
                        "id": "demo:state",
                        "kind": "file",
                        "role": "demo",
                        "storage": "demo",
                        "key_model": "demo",
                        "value_model": "demo",
                        "operations": ["demo"],
                        "concurrency": "demo",
                        "lifecycle": "demo",
                        "failure_semantics": "demo",
                        "provenance": {"basis_ids": ["F-1"]},
                        "invariants": [inv],
                    }
                ],
            }
        ],
        "facts": [fact],
        "inferences": [],
        "unknowns": [],
    }


class TestGoldens(unittest.TestCase):
    def test_positive_minimal_accepts(self):
        g = load_golden("positive-minimal.json")
        errors = V.validate_inventory(g["inventory"])
        self.assertEqual(errors, [], f"positive golden must validate: {errors}")

    def test_all_negative_goldens_rejected(self):
        negatives = sorted(p.name for p in GOLDEN.glob("negative-*.json"))
        self.assertGreaterEqual(len(negatives), 5, "expected at least 5 negative goldens")
        for name in negatives:
            with self.subTest(golden=name):
                g = load_golden(name)
                errors = V.validate_inventory(g["inventory"])
                self.assertTrue(errors, f"{name} must be rejected")
                expected = g["expected_error_substr"]
                self.assertTrue(
                    any(expected in e for e in errors),
                    f"{name}: expected an error containing {expected!r}, got {errors}",
                )


class TestRealInventory(unittest.TestCase):
    def test_real_inventory_validates(self):
        errors, digest = V.validate_canonical_file(INVENTORY)
        self.assertEqual(errors, [], f"pass-01 inventory must validate: {errors}")
        self.assertEqual(len(digest), 64)

    def test_real_inventory_c_eligible_derivation(self):
        inv = json.loads(INVENTORY.read_text(encoding="utf-8"))
        fact_ids = {f["id"] for f in inv["facts"]}
        c_eligible = []
        for r in inv["repos"]:
            for sc in r["state_classes"]:
                for iv in sc["invariants"]:
                    derived = V.derive_c_eligible(iv, fact_ids)
                    self.assertEqual(iv["c_eligible"], derived, f"{iv['id']} c_eligible mismatch")
                    self.assertNotEqual(derived and iv["kind"] == "other", True)
                    if derived:
                        c_eligible.append(iv["id"])
        self.assertGreaterEqual(len(c_eligible), 15, "expected a substantive c_eligible set")
        self.assertTrue(all(iv["status"] == "fact" for id_ in c_eligible for iv in [next(x for r in inv["repos"] for sc in r["state_classes"] for x in sc["invariants"] if x["id"] == id_)]))

    def test_canonical_serialization_stable(self):
        obj = json.loads(INVENTORY.read_text(encoding="utf-8"))
        again = json.loads(V.canonical(obj))
        self.assertEqual(V.canonical(obj), V.canonical(again), "canonical form must be idempotent")


class TestCoverageIntegrity(unittest.TestCase):
    """The coverage file's numbers must be recomputed from the inventory."""

    def test_coverage_matches_inventory(self):
        cov = json.loads((AUDIT / "pass-01.coverage.json").read_text(encoding="utf-8"))
        inv = json.loads(INVENTORY.read_text(encoding="utf-8"))
        classes = [sc for r in inv["repos"] for sc in r["state_classes"]]
        ivs = [iv for sc in classes for iv in sc["invariants"]]
        summary = cov["summary"]
        self.assertEqual(summary["facts"], len(inv["facts"]))
        self.assertEqual(summary["state_classes"], len(classes))
        self.assertEqual(summary["invariants_total"], len(ivs))
        self.assertEqual(summary["invariants_c_eligible"], len([iv for iv in ivs if iv["c_eligible"]]))
        self.assertEqual(summary["inferences"], len(inv["inferences"]))
        self.assertEqual(summary["unknowns"], len(inv["unknowns"]))
        self.assertEqual(summary["unknowns_blocking_c"], len([u for u in inv["unknowns"] if u["blocks_c"]]))
        self.assertEqual(summary["complete"], inv["audit"]["complete"])
        cov_repos = {r["repo"]: r for r in cov["repos"]}
        self.assertEqual(set(cov_repos), {r["repo"] for r in inv["repos"]}, "coverage repo set must match inventory")
        for r in inv["repos"]:
            self.assertEqual(cov_repos[r["repo"]]["commit_sha"], r["commit_sha"])
            self.assertEqual(set(cov_repos[r["repo"]]["state_classes"]), {sc["id"] for sc in r["state_classes"]})
            self.assertEqual(set(cov_repos[r["repo"]]["audited_paths"]), set(r["coverage"]["include_paths"]))


class TestDerivedRejections(unittest.TestCase):
    """Mutations of the minimal inventory, rejected by the validator."""

    def _inv(self):
        return copy.deepcopy(make_minimal())

    def _iv(self, inv):
        return inv["repos"][0]["state_classes"][0]["invariants"][0]

    def test_inference_promotion_rejected(self):
        inv = self._inv()
        inv["inferences"].append({"id": "I-1", "statement": "demo inference", "based_on_fact_ids": ["F-1"]})
        iv = self._iv(inv)
        iv["basis_ids"] = ["I-1"]  # fact-status invariant grounded in an inference
        errors = V.validate_inventory(inv)
        self.assertTrue(any("INFERENCE-TO-C PROMOTION" in e for e in errors), errors)

    def test_missing_basis_rejected(self):
        inv = self._inv()
        self._iv(inv)["basis_ids"] = []
        errors = V.validate_inventory(inv)
        self.assertTrue(any("c_eligible" in e for e in errors), errors)

    def test_kind_other_c_eligible_rejected(self):
        inv = self._inv()
        iv = self._iv(inv)
        iv["kind"] = "other"
        errors = V.validate_inventory(inv)
        self.assertTrue(any("c_eligible" in e for e in errors), errors)

    def test_bad_sha_rejected(self):
        inv = self._inv()
        inv["repos"][0]["commit_sha"] = "not-a-sha"
        errors = V.validate_inventory(inv)
        self.assertTrue(any("40-hex" in e for e in errors), errors)

    def test_duplicate_id_rejected(self):
        inv = self._inv()
        inv["facts"].append(copy.deepcopy(inv["facts"][0]))
        errors = V.validate_inventory(inv)
        self.assertTrue(any("duplicate" in e.lower() for e in errors), errors)

    def test_c_mismatch_declared_false_rejected(self):
        inv = self._inv()
        self._iv(inv)["c_eligible"] = False  # derived true
        errors = V.validate_inventory(inv)
        self.assertTrue(any("c_eligible" in e for e in errors), errors)

    def test_unpinned_commit_mismatch_rejected(self):
        inv = self._inv()
        inv["facts"][0]["source"]["commit_sha"] = "b" * 40  # differs from repo pin
        errors = V.validate_inventory(inv)
        self.assertTrue(any("pinned commit" in e for e in errors), errors)

    def test_dangling_basis_rejected(self):
        inv = self._inv()
        self._iv(inv)["basis_ids"] = ["F-does-not-exist"]
        errors = V.validate_inventory(inv)
        self.assertTrue(any("unknown id" in e for e in errors), errors)

    def test_complete_true_rejected_for_partial_pass(self):
        inv = self._inv()
        inv["audit"]["complete"] = True
        errors = V.validate_inventory(inv)
        self.assertTrue(any("complete" in e for e in errors), errors)

    def test_bad_kind_rejected(self):
        inv = self._inv()
        self._iv(inv)["kind"] = "teleportation"
        errors = V.validate_inventory(inv)
        self.assertTrue(any("unknown kind" in e for e in errors), errors)

    def test_bounded_size_requires_params(self):
        inv = self._inv()
        iv = self._iv(inv)
        iv["kind"] = "bounded_size"
        iv["params"] = {}  # missing max_bytes
        iv["c_eligible"] = False
        errors = V.validate_inventory(inv)
        self.assertTrue(any("max_bytes" in e for e in errors), errors)


if __name__ == "__main__":
    unittest.main()
