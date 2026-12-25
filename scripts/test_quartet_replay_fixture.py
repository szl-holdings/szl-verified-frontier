"""Portable fixture regressions; no owner keys or machine-local receipts required."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import quartet_replay_fixture as replay


class FixtureExecutionTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="quartet-fixture-regression-")
        self.repo = Path(self.temporary.name) / "repo"
        shutil.copytree(ROOT, self.repo, ignore=shutil.ignore_patterns(
            ".git", ".lake", "target", "__pycache__", "node_modules"))
        self.run_git("init", "--initial-branch=fixture-test")
        self.run_git("config", "user.email", "fixture-test@example.invalid")
        self.run_git("config", "user.name", "Fixture Test")
        self.run_git("config", "core.autocrlf", "false")
        self.run_git("config", "commit.gpgsign", "false")
        self.run_git("config", "tag.gpgsign", "false")
        # Create a self-contained checkout, not a copy of linked-worktree internals.
        self.run_git("add", "-A")
        self.run_git("commit", "-m", "isolated fixture source baseline")
        # All current source bytes, including the new LF attributes, are committed
        # only inside this temporary repository before computing bindings.
        self.rebind()

    def tearDown(self):
        self.temporary.cleanup()

    def run_git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.repo)] + list(args), text=True).strip()

    def rebind(self):
        path = self.repo / "scripts/fixtures/quartet_replay/coffee-fixture-v1.json"
        fixture = json.loads(path.read_text())
        for declared in fixture["inputs"]:
            source = self.repo / declared["path"]
            declared["sha256"] = hashlib.sha256(source.read_bytes()).hexdigest()
            declared["bytes"] = source.stat().st_size
        fixture["source"]["commit"] = self.run_git("rev-parse", "HEAD")
        fixture["driverSha256"] = hashlib.sha256(
            (self.repo / "scripts/quartet_replay_fixture.py").read_bytes()).hexdigest()
        fixture["fixtureSha256"] = replay.digest(
            {k: v for k, v in fixture.items() if k != "fixtureSha256"})
        replay.atomic_json(path, fixture)
        # Only `path` is inside the temporary repository; ROOT is never staged.
        self.run_git("add", "-A")
        if subprocess.run(["git", "-C", str(self.repo), "diff", "--cached", "--quiet"]).returncode:
            self.run_git("commit", "-m", "temporary fixture test mutation")
        return fixture

    def test_early_checkpoint_rejection_persists_minimal_hold(self):
        # A valid canonical checkpoint with a changed binding must be rejected
        # before compute on a real resume, and the rejection must be durable.
        work = Path(self.temporary.name) / "early-rejection"
        self.assertEqual(self.invoke("real-interrupt", work), 0)
        checkpoint = json.loads((work / "canonical-input.json").read_text())
        checkpoint["sourceClosureSha256"] = "0" * 64
        replay.atomic_json(work / "canonical-input.json", checkpoint)
        state = json.loads((work / "state.json").read_text())
        record = state["completed"][0]
        record["output"]["sha256"] = replay.file_digest(work / "canonical-input.json")
        record["output"]["jsonSha256"] = replay.digest(checkpoint)
        record["recordSha256"] = replay.digest({k: v for k, v in record.items() if k != "recordSha256"})
        state["stateSha256"] = replay.digest({k: v for k, v in state.items() if k != "stateSha256"})
        replay.atomic_json(work / "state.json", state)
        self.assertEqual(self.invoke("resume", work), 1)
        observation = json.loads((work / "observation.json").read_text())
        self.assertEqual(observation["fixtureExecution"], "REJECTED")
        self.assertEqual(observation["failures"], ["CHECKPOINT_SOURCE_CLOSURE_MISMATCH"])
        self.assertEqual(observation["stages"], [])
        self.assertIsNone(observation["signature"])
        # Two stages completed before the tamper. Rejection must not perform the
        # remaining certificate-check or canonical-observation stages.
        self.assertEqual(len(state["completed"]), 2)
        self.assertIsNone(observation["canonicalOutputs"])

    def reject_checker(self):
        path = self.repo / "coffee/checker.py"
        with path.open("ab") as stream:
            stream.write(b"\ndef check_certificate(receipt, source):\n    raise CertificateRejected('PORTABLE_REGRESSION')\n")
        self.rebind()

    def invoke(self, operation, work):
        # Each fixture repository owns its Python import graph. Never reuse the
        # parent test runner's coffee modules for a different source checkout.
        command = [sys.executable, "-B", "-S", str(self.repo / "scripts/quartet_replay_fixture.py"),
                   operation, "--repo", str(self.repo), "--work", str(work)]
        if operation == "real-interrupt":
            command.extend(["--pause-after-commits", "2"])
        return subprocess.run(command, cwd=self.repo).returncode

    def test_initial_certificate_rejection_is_persisted_and_nonzero(self):
        self.reject_checker()
        work = Path(self.temporary.name) / "failed-run"
        self.assertEqual(self.invoke("run", work), 2)
        observation = json.loads((work / "observation.json").read_text())
        self.assertEqual(observation["status"], "HOLD")
        self.assertIsNone(observation["signature"])
        self.assertEqual(observation["fixtureExecution"], "INCOMPLETE")
        self.assertEqual(observation["failures"], ["CERTIFICATE_REJECTED:PORTABLE_REGRESSION"])
        self.assertEqual(len(observation["stages"]), 3)
        self.assertEqual(observation["stages"][-1]["status"], "FAIL")
        self.assertEqual(observation["stages"][-1]["reason"], "CERTIFICATE_REJECTED:PORTABLE_REGRESSION")
        state = json.loads((work / "state.json").read_text())
        self.assertEqual(len(state["completed"]), 2)
        self.assertTrue((work / "coffee-receipt.json").is_file())

    def test_resume_certificate_rejection_is_persisted_and_nonzero(self):
        self.reject_checker()
        work = Path(self.temporary.name) / "failed-resume"
        self.assertEqual(self.invoke("real-interrupt", work), 0)
        self.assertEqual(self.invoke("resume", work), 2)
        observation = json.loads((work / "observation.json").read_text())
        self.assertEqual(observation["fixtureExecution"], "INCOMPLETE")
        self.assertEqual(observation["failures"], ["CERTIFICATE_REJECTED:PORTABLE_REGRESSION"])
        self.assertEqual(observation["resumedFrom"][0]["mechanism"], "REAL_SUBPROCESS_KILL")
        self.assertEqual(len(observation["stages"]), 3)
        self.assertEqual(observation["stages"][-1]["status"], "FAIL")
        self.assertEqual(len(json.loads((work / "state.json").read_text())["completed"]), 2)

    def test_command_checkpoint_identity_tamper_prevents_resume(self):
        work = Path(self.temporary.name) / "tampered-resume"
        self.assertEqual(self.invoke("real-interrupt", work), 0)
        state = json.loads((work / "state.json").read_text())
        state["completed"][1]["commandExecutionSha256"] = "0" * 64
        record = state["completed"][1]
        record["recordSha256"] = replay.digest({k: v for k, v in record.items() if k != "recordSha256"})
        state["stateSha256"] = replay.digest({k: v for k, v in state.items() if k != "stateSha256"})
        replay.atomic_json(work / "state.json", state)
        self.assertEqual(self.invoke("resume", work), 1)
        observation = json.loads((work / "observation.json").read_text())
        self.assertEqual(observation["fixtureExecution"], "REJECTED")
        self.assertEqual(observation["failures"], ["CHECKPOINT_COMMAND_EXECUTION_IDENTITY_MISMATCH"])
        self.assertEqual(len(json.loads((work / "state.json").read_text())["completed"]), 2)

    def driver_subprocess(self, work, mutate=False):
        # The launcher patch targets the actual Popen child, not identity or
        # communicate. It leaves the real COFFEE process alive until the monitor
        # observes changed source, then restores source before returning it.
        helper = r'''
import hashlib
import importlib.util
from pathlib import Path
import subprocess
import sys
import time
repo = Path(sys.argv[1])
sys.path.insert(0, str(repo / "scripts"))
spec = importlib.util.spec_from_file_location("temporary_replay_driver", repo / "scripts/quartet_replay_fixture.py")
driver = importlib.util.module_from_spec(spec)
spec.loader.exec_module(driver)
if sys.argv[4] == "race":
    original_popen = driver.subprocess.Popen
    original_communicate = subprocess.Popen.communicate
    observed = {"pre": None, "during": None, "after": None,
                "mutationRestored": False}
    def gated_communicate(process, *args, **kwargs):
        timeout = kwargs.get("timeout", args[0] if args else None)
        if observed["during"] is not None and timeout == 0.01 and observed["during"] != observed["pre"]:
            time.sleep(0.03)
            raise subprocess.TimeoutExpired(process.args, timeout)
        if timeout == 10 and not observed["mutationRestored"]:
            path = repo / "coffee/cli.py"
            path.write_bytes(path.read_bytes().split(b"\n# mutation during actual child\n")[0])
            observed["mutationRestored"] = True
            observed["after"] = driver.observed_execution_identity(
                driver.load_json(repo / "scripts/fixtures/quartet_replay/coffee-fixture-v1.json"),
                repo, driver.load_json(repo / "scripts/fixtures/quartet_replay/coffee-fixture-v1.json")["stages"][1])
            (repo.parent / "race-control.json").write_text(driver.json.dumps(observed))
        return original_communicate(process, *args, **kwargs)
    original_popen.communicate = gated_communicate
    def child_mutation(argv, *args, **kwargs):
        process = original_popen(argv, *args, **kwargs)
        if isinstance(argv, list) and "-m" in argv and "coffee.cli" in argv:
            fixture = driver.load_json(repo / "scripts/fixtures/quartet_replay/coffee-fixture-v1.json")
            stage = fixture["stages"][1]
            path = repo / "coffee/cli.py"
            original = path.read_bytes()
            observed["pre"] = driver.observed_execution_identity(fixture, repo, stage)
            path.write_bytes(original + b"\n# mutation during actual child\n")
            observed["during"] = driver.observed_execution_identity(fixture, repo, stage)
        return process
    driver.subprocess.Popen = child_mutation
sys.exit(driver.main(["run", "--repo", str(repo), "--work", sys.argv[3]]))
'''
        return subprocess.run([sys.executable, "-B", "-S", "-c", helper, str(self.repo),
                               "run", str(work), "race" if mutate else "control"],
                              cwd=self.repo).returncode

    def test_mid_command_mutate_and_restore_cannot_complete(self):
        control = Path(self.temporary.name) / "unchanged-control"
        self.assertEqual(self.driver_subprocess(control), 0)
        control_observation = json.loads((control / "observation.json").read_text())
        self.assertEqual(control_observation["fixtureExecution"], "COMPLETE")

        work = Path(self.temporary.name) / "mutate-restore"
        self.assertEqual(self.driver_subprocess(work, mutate=True), 2)
        race = json.loads((Path(self.temporary.name) / "race-control.json").read_text())
        self.assertEqual(race["pre"], race["after"])
        self.assertNotEqual(race["during"], race["pre"])
        self.assertTrue(race["mutationRestored"])
        observation = json.loads((work / "observation.json").read_text())
        stage = observation["stages"][-1]
        self.assertTrue(stage["commandExecutionMonitor"]["changedDuringExecution"])
        self.assertTrue(stage["commandExecutionMonitor"]["terminatedAfterIdentityChange"])
        self.assertGreater(stage["commandExecutionMonitor"]["polls"], 0)
        self.assertEqual(observation["fixtureExecution"], "INCOMPLETE")
        self.assertEqual(observation["failures"], ["COMMAND_EXECUTION_IDENTITY_CHANGED"])
        self.assertEqual(observation["stages"][-1]["status"], "FAIL")
        self.assertEqual(len(json.loads((work / "state.json").read_text())["completed"]), 1)

    def test_duplicate_keys_and_malformed_resume_fail_closed(self):
        duplicate = Path(self.temporary.name) / "duplicate.json"
        duplicate.write_text('{"schema":"szl.quartet.replay-fixture.v1","schema":"bad"}')
        with self.assertRaisesRegex(replay.Rejected, "DUPLICATE_JSON_KEY"):
            replay.load_json(duplicate)
        work = Path(self.temporary.name) / "malformed-resume"
        self.assertEqual(self.invoke("real-interrupt", work), 0)
        state = replay.load_json(work / "state.json")
        state["completed"] = {}
        state["stateSha256"] = replay.digest({k: v for k, v in state.items() if k != "stateSha256"})
        replay.atomic_json(work / "state.json", state)
        self.assertEqual(self.invoke("resume", work), 1)
        observation = replay.load_json(work / "observation.json")
        self.assertEqual(observation["fixtureExecution"], "REJECTED")
        self.assertEqual(observation["failures"], ["CHECKPOINT_NOT_RESUMABLE"])

    def test_declared_source_closure_contains_actual_jcs_dependency(self):
        fixture = json.loads((ROOT / "scripts/fixtures/quartet_replay/coffee-fixture-v1.json").read_text())
        names = {item["path"] for item in replay.source_closure(fixture, ROOT)}
        self.assertIn("python/szl_verified_frontier/canonical_jcs.py", names)
        self.assertIn("coffee/cli.py", names)
        self.assertNotIn("coffee/__main__.py", names)


if __name__ == "__main__":
    unittest.main(verbosity=2)
