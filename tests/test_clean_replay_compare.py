"""Synthetic, file-only regressions for the clean replay comparison CLI."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

DRIVER = Path(__file__).resolve().parents[1] / "scripts" / "quartet_clean_replay.py"
BASELINE = (
    "python-suite", "receipt-canonicalisation", "coffee-demo", "quartet-receipts",
    "quartet-verifier", "quartet-integration", "quartet-hf-binding",
    "replay-fixture-self-test", "rust-kernel", "lean-stdlib", "lean-mathlib",
)


def observation(host):
    steps = [{"id": name, "status": "PASS", "exit_code": 0} for name in BASELINE]
    for step in steps:
        if step["id"].startswith("lean-"):
            step.update(cmd=["lake", "build"], log_sha256="a" * 64)
    return {
        "schema": "szl.quartet.clean-replay-observation.v1",
        "source_commit": "b" * 40,
        "environment": {"hostname_sha256": host * 64},
        "checkout_clean_before": True,
        "checkout_clean_after": True,
        "steps": steps,
        "verdict": "HOLD",
        "hold_reasons": ["OWNER_SIGNER_UNAVAILABLE", "OBSERVATION_UNSIGNED"],
    }


class CleanReplayCompareTests(unittest.TestCase):
    def compare(self, a, b, *, agreement=False):
        with tempfile.TemporaryDirectory() as tmp:
            paths = []
            for tag, obs in (("a", a), ("b", b)):
                directory = Path(tmp) / tag
                directory.mkdir()
                (directory / "coffee-receipt.json").write_text('{"alpha": 1}')
                paths.append(directory / "observation.json")
                paths[-1].write_text(json.dumps(obs))
            proc = subprocess.run(
                [sys.executable, "-B", "-S", str(DRIVER), "compare", *paths],
                capture_output=True, text=True, timeout=30,
            )
        self.assertEqual(proc.returncode, 0 if agreement else 1, proc.stderr or proc.stdout)
        result = json.loads(proc.stdout)
        self.assertIs(result["agreement"], agreement)
        self.assertIs(result["signed"], False)
        self.assertEqual(result["verdict"], "HOLD")
        self.assertEqual(result["independent_proof_status"], "UNKNOWN")
        return result

    def test_full_agreement_does_not_verify_a_theorem(self):
        result = self.compare(observation("a"), observation("b"), agreement=True)
        self.assertEqual(result["hold_reasons"], ["OWNER_SIGNER_UNAVAILABLE"])
        self.assertEqual(result["steps"]["lean-stdlib"]["a"], "PASS")

    def test_matching_omissions_cannot_agree(self):
        for missing in (set(BASELINE), {"lean-stdlib", "lean-mathlib"}, {"rust-kernel"}):
            with self.subTest(missing=missing):
                a, b = observation("a"), observation("b")
                for obs in (a, b):
                    obs["steps"] = [s for s in obs["steps"] if s["id"] not in missing]
                result = self.compare(a, b)
                for sid in missing:
                    self.assertIn("MISSING_STEP:A:" + sid, result["hold_reasons"])
                    self.assertEqual(result["steps"][sid],
                                     {"a": "UNKNOWN", "b": "UNKNOWN", "exit_equal": False})

    def test_preserve_unavailable_status_opposite_missing_stage(self):
        for status in ("UNKNOWN", "UNSUPPORTED", "PROOF_OWED", "NOT_RUN"):
            with self.subTest(status=status):
                a, b = observation("a"), observation("b")
                a["steps"].pop()
                b["steps"][-1] = {"id": "lean-mathlib", "status": status}
                result = self.compare(a, b)
                self.assertIn("STEP_SET_MISMATCH", result["hold_reasons"])
                self.assertEqual(result["steps"]["lean-mathlib"]["b"], status)

    def test_later_pass_cannot_hide_duplicate(self):
        a = observation("a")
        a["steps"].insert(0, {"id": "lean-stdlib", "status": "FAIL", "exit_code": 1})
        result = self.compare(a, observation("b"))
        self.assertIn("DUPLICATE_STEP:A:lean-stdlib", result["hold_reasons"])
        self.assertEqual(result["steps"]["lean-stdlib"]["a"], "UNKNOWN")

    def test_matching_invalid_pass_records(self):
        for change in ({"exit_code": 1}, {"exit_code": False}, {"exit_code": None},
                       {"cmd": ["echo", "ok"]}, {"log_sha256": None}):
            with self.subTest(change=change):
                a, b = observation("a"), observation("b")
                for obs in (a, b):
                    obs["steps"][-1].update(change)
                result = self.compare(a, b)
                self.assertEqual(result["steps"]["lean-mathlib"]["a"], "UNKNOWN")

    def test_partial_hold_and_malformed_steps(self):
        a = observation("a")
        a["hold_reasons"].append("BASELINE_PARTIALLY_SKIPPED")
        result = self.compare(a, observation("b"))
        self.assertIn("OBSERVATION_ON_HOLD:A", result["hold_reasons"])
        b = observation("b")
        b["steps"] = None
        result = self.compare(observation("a"), b)
        self.assertIn("INVALID_STEPS:B", result["hold_reasons"])
