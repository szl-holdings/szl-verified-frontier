#!/usr/bin/env python3
"""Bounded executable replay fixture. This is NOT a quartet replay receipt.

Runs the pinned COFFEE fixture as digest-linked stages, checks its certificate,
and compares canonical numeric outputs. Observations are unsigned and always
HOLD: there is no owner signer, exact-head CI attestation, or independently
executed second environment here. Only Python 3.8+ stdlib is required.
"""
import argparse
import copy
import datetime
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import math
import subprocess
import sys
import tempfile
import time

SCHEMA = "szl.quartet.replay-observation.v1"
HOLD_REASONS = [
    "OWNER_SIGNER_UNAVAILABLE",
    "EXACT_HEAD_CI_NOT_ATTESTED_LOCALLY",
    "INDEPENDENT_SECOND_ENVIRONMENT_NOT_EXECUTED_BY_THIS_DRIVER",
]


class Rejected(Exception):
    pass


def utcnow():
    return datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False).encode("utf-8")


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def file_digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(value, indent=2, ensure_ascii=True, allow_nan=False) + "\n")
        stream.flush()
        os.fsync(stream.fileno())
    os.replace(str(temporary), str(path))


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise Rejected("DUPLICATE_JSON_KEY:" + key)
        result[key] = value
    return result


def load_json(path):
    with Path(path).open("r", encoding="utf-8") as stream:
        value = json.load(stream, object_pairs_hook=unique_object)
    if not isinstance(value, dict):
        raise Rejected("JSON_OBJECT_REQUIRED:" + str(path))
    return value


def require(condition, reason):
    if not condition:
        raise Rejected(reason)


def relative_file(root, name):
    path = Path(name)
    require(not path.is_absolute() and ".." not in path.parts and "." not in path.parts,
            "UNSAFE_PATH:" + name)
    base = Path(root).resolve()
    resolved = base.joinpath(*path.parts).resolve()
    try:
        resolved.relative_to(base)
    except ValueError:
        raise Rejected("PATH_ESCAPE:" + name)
    return resolved


def command_identity(stage):
    return {"argv": stage["argv"], "cwd": stage["cwd"]}


def source_closure(fixture, repo):
    """All declared project source, not a claim of OS/stdlib/interpreter closure."""
    result = []
    seen = set()
    for declared in fixture["inputs"]:
        path = relative_file(repo, declared["path"])
        require(declared["path"] not in seen, "DUPLICATE_INPUT:" + declared["path"])
        seen.add(declared["path"])
        require(path.is_file(), "INPUT_MISSING:" + declared["path"])
        require(path.stat().st_size == declared["bytes"], "INPUT_SIZE_MISMATCH:" + declared["path"])
        require(file_digest(path) == declared["sha256"], "INPUT_DIGEST_MISMATCH:" + declared["path"])
        result.append({"path": declared["path"], "sha256": declared["sha256"]})
    return result


def closure_digest(fixture, repo):
    return digest({"hashAlgorithm": "sha256", "sourceFiles": source_closure(fixture, repo)})


def observed_execution_identity(fixture, repo, stage, execution_root=None):
    """Snapshot current bytes without accepting them as the declared fixture."""
    sealed_root = repo if execution_root is None else execution_root
    def snapshot(root):
        files = []
        for declared in fixture["inputs"]:
            path = relative_file(root, declared["path"])
            files.append({"path": declared["path"],
                          "sha256": file_digest(path) if path.is_file() else None})
        return files
    return digest({"command": command_identity(stage),
                   "sourceFiles": snapshot(repo), "sealedSourceFiles": snapshot(sealed_root),
                   "driverSha256": file_digest(Path(__file__).resolve()),
                   "executionCommit": subprocess.check_output(
                       ["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip(),
                   "pythonExecutableSha256": file_digest(sys.executable)})


def command_execution_identity(fixture, repo, stage, execution_root=None):
    # A detached execution copy is expected to have exactly the authenticated
    # checkout closure. During verification, recompute that expected closure;
    # never treat a stored copy digest as proof by itself.
    closure_digest(fixture, repo)
    if execution_root is not None:
        require(closure_digest(fixture, execution_root) == closure_digest(fixture, repo),
                "SEALED_EXECUTION_COPY_MISMATCH")
    return observed_execution_identity(fixture, repo, stage, execution_root)


def make_sealed_execution_copy(fixture, repo):
    """Copy declared inputs without symlinks; caller owns the temporary context."""
    temporary = tempfile.TemporaryDirectory(prefix="quartet-sealed-")
    root = Path(temporary.name)
    try:
        for declared in fixture["inputs"]:
            source = relative_file(repo, declared["path"])
            target = relative_file(root, declared["path"])
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(str(source), str(target))
        # Authenticate the actual copy before allowing a child to launch.
        require(closure_digest(fixture, root) == closure_digest(fixture, repo),
                "SEALED_EXECUTION_COPY_MISMATCH")
        return temporary, root
    except Exception:
        temporary.cleanup()
        raise


def verify_checkpoint_binding(fixture, repo, work):
    checkpoint = load_json(relative_file(work, fixture["checkpoint"]["path"]))
    require(checkpoint.get("schema") == fixture["checkpoint"]["schema"], "CHECKPOINT_SCHEMA_MISMATCH")
    require(checkpoint.get("fixtureSha256") == fixture["fixtureSha256"], "CHECKPOINT_FIXTURE_MISMATCH")
    require(checkpoint.get("driverSha256") == fixture["driverSha256"], "CHECKPOINT_DRIVER_MISMATCH")
    current = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()
    require(checkpoint.get("executionCommit") == current, "CHECKPOINT_EXECUTION_COMMIT_MISMATCH")
    require(checkpoint.get("sourceClosureSha256") == closure_digest(fixture, repo),
            "CHECKPOINT_SOURCE_CLOSURE_MISMATCH")
    sys.path.insert(0, str(repo))
    from coffee.canonical import canonical_bytes
    from coffee.parser import parse
    source = relative_file(repo, fixture["stages"][1]["input"]).read_text(encoding="utf-8")
    require(checkpoint.get("canonicalInputSha256") ==
            hashlib.sha256(canonical_bytes(parse(source))).hexdigest(), "CHECKPOINT_INPUT_MISMATCH")
    return checkpoint


def verify_fixture(fixture, repo, tamper_fixture=False):
    try:
        require(fixture.get("schema") == "szl.quartet.replay-fixture.v1", "BAD_FIXTURE_SCHEMA")
        for key in ("source", "backend", "floatMode", "numericTolerance", "canonicalInputSelector",
                    "canonicalOutputSelectors", "decisions", "rankings", "witnessDigestSelector",
                    "certificatePath", "checkpoint", "inputs", "stages", "recipeSha256", "driverSha256", "fixtureSha256"):
            require(key in fixture, "FIXTURE_FIELD_MISSING:" + key)
        require(isinstance(fixture["canonicalOutputSelectors"], list) and fixture["canonicalOutputSelectors"],
                "CANONICAL_SELECTORS_MISSING")
        require(isinstance(fixture["decisions"], dict) and isinstance(fixture["rankings"], list),
                "DECISIONS_OR_RANKINGS_MALFORMED")
        tolerance = fixture["numericTolerance"]
        require(isinstance(tolerance, (int, float)) and not isinstance(tolerance, bool)
                and math.isfinite(tolerance) and tolerance >= 0, "BAD_NUMERIC_TOLERANCE")
    except (KeyError, TypeError, ValueError) as error:
        raise Rejected("FIXTURE_MALFORMED:" + type(error).__name__)
    require(fixture["decisions"], "DECISION_SELECTORS_MISSING")
    require(isinstance(fixture.get("witnessDigestSelector"), str) and fixture["witnessDigestSelector"],
            "WITNESS_SELECTOR_MISSING")
    require(fixture.get("source", {}).get("repo") == "szl-holdings/szl-verified-frontier",
            "BAD_SOURCE_REPOSITORY")
    commit = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()
    # `source.commit` identifies the historical declared-input baseline. Every
    # declared byte is still pinned below; the separate executionCommit is the
    # exact HEAD. A committed fixture cannot contain its own commit hash.
    base = fixture["source"].get("commit")
    require(subprocess.run(["git", "-C", str(repo), "merge-base", "--is-ancestor", base, commit]).returncode == 0,
            "SOURCE_NOT_DESCENDED_FROM_BASE_COMMIT")
    if not tamper_fixture:
        changes = subprocess.run(["git", "-C", str(repo), "diff", "--quiet", commit, "--"] +
                                 [i["path"] for i in fixture["inputs"][1:]]).returncode
        require(changes == 0, "SOURCE_INPUT_DIFFERS_FROM_COMMIT")
    if not tamper_fixture:
        require(subprocess.run(["git", "-C", str(repo), "status", "--porcelain"],
                               stdout=subprocess.PIPE, text=True).stdout == "", "SOURCE_DIRTY")
    actual_recipe = file_digest(repo / "docs/quartet-replay-candidate.json")
    require(actual_recipe == fixture.get("recipeSha256"), "RECIPE_DIGEST_MISMATCH")
    actual_fixture = digest({k: v for k, v in fixture.items() if k != "fixtureSha256"})
    require(actual_fixture == fixture.get("fixtureSha256"), "FIXTURE_DIGEST_MISMATCH")
    source_closure(fixture, repo)
    inputs = fixture["inputs"]
    for stage in fixture.get("stages", []):
        require(stage["kind"] in ("fixture-checkpoint", "command", "certificate-check", "canonical-observation"),
                "UNKNOWN_STAGE_KIND:" + stage.get("id", "unknown"))
        if stage["kind"] == "command":
            require(digest(command_identity(stage)) == stage["commandSha256"],
                    "COMMAND_DIGEST_MISMATCH:" + stage["id"])
    require([s["kind"] for s in fixture["stages"]] ==
            ["fixture-checkpoint", "command", "certificate-check", "canonical-observation"],
            "FIXTURE_STAGE_SEQUENCE_UNSUPPORTED")
    driver_hash = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    require(driver_hash == fixture.get("driverSha256"), "DRIVER_DIGEST_MISMATCH")
    return inputs


def artifact_digest(path):
    require(path.is_file(), "ARTIFACT_MISSING:" + path.name)
    return file_digest(path)


def verify_stage(stage, work):
    output = stage.get("output")
    if output is None:
        return
    path = relative_file(work, output["path"])
    require(path.is_file(), "OUTPUT_MISSING:" + output["path"])
    require(path.stat().st_size == output["bytes"], "OUTPUT_SIZE_MISMATCH:" + output["path"])
    require(artifact_digest(path) == output["sha256"], "OUTPUT_DIGEST_MISMATCH:" + output["path"])
    if "jsonSha256" in output:
        document = load_json(path)
        require(digest(document) == output["jsonSha256"], "OUTPUT_JSON_MISMATCH:" + output["path"])


def pointer(document, name):
    value = document
    for token in name.lstrip("/").split("/"):
        token = token.replace("~1", "/").replace("~0", "~")
        value = value[token]
    return value


def verify_observation(observation, fixture, work, repo=None):
    unsigned = {k: v for k, v in observation.items() if k != "observationSha256"}
    require(digest(unsigned) == observation.get("observationSha256"), "OBSERVATION_DIGEST_MISMATCH")
    require(observation.get("schema") == SCHEMA, "BAD_OBSERVATION_SCHEMA")
    require(observation.get("status") == "HOLD", "UNAUTHORIZED_NON_HOLD_OBSERVATION")
    require(observation.get("signature") is None, "OBSERVATION_MUST_BE_UNSIGNED")
    require(observation.get("fixtureSha256") == fixture["fixtureSha256"], "FIXTURE_BINDING_MISMATCH")
    require(observation.get("driverSha256") == fixture["driverSha256"], "DRIVER_BINDING_MISMATCH")
    current = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()
    require(observation.get("executionCommit") == current, "EXECUTION_COMMIT_MISMATCH")
    require(observation.get("claim") == "BOUNDED_CPU_FIXTURE_OBSERVATION_NOT_QUARTET_REPLAY_OR_PROMOTION",
            "OBSERVATION_CLAIM_MISMATCH")
    require(observation.get("source") == fixture["source"], "SOURCE_BINDING_MISMATCH")
    require(observation.get("recipeSha256") == fixture["recipeSha256"], "RECIPE_BINDING_MISMATCH")
    require(observation.get("backend") == fixture["backend"], "BACKEND_MISMATCH")
    require(observation.get("floatMode") == fixture["floatMode"], "FLOAT_MODE_MISMATCH")
    require(observation.get("numericTolerance") == fixture["numericTolerance"], "TOLERANCE_MISMATCH")
    require(observation.get("holds") == HOLD_REASONS, "REQUIRED_HOLDS_MISSING")
    require(observation.get("fixtureExecution") == "COMPLETE", "FIXTURE_NOT_COMPLETE")
    stages = observation.get("stages", [])
    require([s["id"] for s in stages] == [s["id"] for s in fixture["stages"]],
            "STAGE_SEQUENCE_MISMATCH")
    previous = None
    for index, stage in enumerate(stages):
        record = {k: v for k, v in stage.items() if k != "recordSha256"}
        require(digest(record) == stage.get("recordSha256"), "OBSERVATION_STAGE_DIGEST_MISMATCH:" + stage["id"])
        require(stage.get("kind") == fixture["stages"][index]["kind"], "STAGE_KIND_MISMATCH:" + stage["id"])
        require(stage.get("previousStageSha256") == previous, "STAGE_LINK_MISMATCH:" + stage["id"])
        require(stage.get("status") == "PASS", "STAGE_NOT_COMPLETE:" + stage["id"])
        require(stage.get("exitCode") == 0, "STAGE_EXIT_CODE_NOT_ZERO:" + stage["id"])
        require(isinstance(stage.get("wallClockSeconds"), (int, float)) and stage["wallClockSeconds"] >= 0,
                "STAGE_WALL_CLOCK_MISSING:" + stage["id"])
        verify_stage(stage, work)
        expected_stage = fixture["stages"][index]
        if expected_stage["kind"] == "command":
            require(stage.get("commandSha256") == expected_stage["commandSha256"],
                    "COMMAND_BINDING_MISMATCH:" + stage["id"])
            output = relative_file(work, expected_stage["output"])
            substitutions = {"{python}": str(sys.executable), "{input}": expected_stage["input"],
                             "{output}": str(output)}
            expected_command = [substitutions.get(v, v) for v in expected_stage["argv"]]
            require(stage.get("command") == expected_command, "COMMAND_MISMATCH:" + stage["id"])
            require(stage.get("commandExecutionSha256") ==
                    command_execution_identity(fixture, repo, expected_stage),
                    "COMMAND_EXECUTION_IDENTITY_MISMATCH:" + stage["id"])
            require(stage.get("postCommandExecutionSha256") == stage.get("commandExecutionSha256"),
                    "POST_COMMAND_EXECUTION_IDENTITY_MISMATCH:" + stage["id"])
            monitor = stage.get("commandExecutionMonitor", {})
            require(monitor.get("boundary") == "DECLARED_SOURCE_AND_PYTHON_EXECUTABLE_ONLY"
                    and monitor.get("changedDuringExecution") is False
                    and monitor.get("terminatedAfterIdentityChange") is False
                    and isinstance(monitor.get("polls"), int) and monitor["polls"] >= 0,
                    "COMMAND_EXECUTION_MONITOR_INVALID:" + stage["id"])
            require(stage.get("output", {}).get("path") == expected_stage["output"],
                    "OUTPUT_PATH_MISMATCH:" + stage["id"])
        elif expected_stage["kind"] == "fixture-checkpoint":
            require(stage.get("output", {}).get("path") == fixture["checkpoint"]["path"],
                    "CHECKPOINT_PATH_MISMATCH")
            require(repo is not None, "REPOSITORY_REQUIRED_FOR_CHECKPOINT_CHECK")
            verify_checkpoint_binding(fixture, repo, work)
        elif expected_stage["kind"] == "certificate-check":
            require(isinstance(stage.get("certificateCheck"), dict), "CERTIFICATE_CHECK_NOT_RECORDED")
        previous = stage["recordSha256"]
    final = observation.get("canonicalOutputs")
    require(final is not None, "CANONICAL_OUTPUTS_MISSING")
    receipt = load_json(relative_file(work, fixture["certificatePath"]))
    require(digest(receipt) == final["certificateCanonicalSha256"], "CERTIFICATE_DIGEST_MISMATCH")
    require(repo is not None, "REPOSITORY_REQUIRED_FOR_CERTIFICATE_CHECK")
    sys.path.insert(0, str(repo))
    from coffee.checker import CertificateRejected, check_certificate
    source = relative_file(repo, fixture["stages"][1]["input"]).read_text(encoding="utf-8")
    try:
        fresh_check = check_certificate(receipt, source)
        from coffee.checker import _band_matrix
        from coffee.canonical import canonical_form, canonical_bytes
        from coffee.parser import parse
        tree = parse(source)
        require(hashlib.sha256(canonical_bytes(tree)).hexdigest() == receipt["inputs_sha256"]["coffee_program"],
                "CANONICAL_INPUT_BINDING_MISMATCH")
        independent_values = _band_matrix(canonical_form(tree), receipt["result"]["program"])
        for key in ("df_hz", "threshold"):
            require(abs(receipt["result"][key] - independent_values[key]) <= 1e-9,
                    "INDEPENDENT_GRID_BINDING_MISMATCH:" + key)
        require(abs(receipt["tolerances"]["band_edge_resolution_hz"] - independent_values["df_hz"] / 2) <= 1e-9,
                "INDEPENDENT_TOLERANCE_BINDING_MISMATCH")
    except (CertificateRejected, ArithmeticError, AttributeError, KeyError, TypeError, ValueError) as error:
        raise Rejected("CERTIFICATE_REJECTED:" + str(error))
    require(stages[2].get("certificateCheck") == fresh_check, "CERTIFICATE_CHECK_REPORT_MISMATCH")
    expected_values = {name: pointer(receipt, name) for name in fixture["canonicalOutputSelectors"]}
    expected_decisions = {name: pointer(receipt, name) for name in fixture["decisions"]}
    expected_witnesses = {fixture["witnessDigestSelector"]: pointer(receipt, fixture["witnessDigestSelector"])}
    # Independent reference values are recomputed, never selected twice from the receipt.
    independent = {"points": len(independent_values["freqs"]),
                   "alpha_min_grid": min(independent_values["alphas"]),
                   "alpha_peak_grid": max(independent_values["alphas"])}
    for field, claimed in independent.items():
        actual = pointer(receipt, "/result/" + field)
        require(isinstance(actual, (int, float)) and not isinstance(actual, bool) and math.isfinite(actual)
                and abs(actual - claimed) <= max(fixture["numericTolerance"], 1e-6),
                "INDEPENDENT_NUMERIC_MISMATCH:/result/" + field)
    require(receipt["result"]["certified"] is (independent_values["band"] is not None),
            "INDEPENDENT_DECISION_MISMATCH:/result/certified")
    for key in ("start_hz", "end_hz", "alpha_min", "alpha_peak"):
        selector = "/result/band/" + key
        if selector in expected_values:
            actual = pointer(receipt, selector)
            expected = independent_values["band"][key]
            require(isinstance(actual, (int, float)) and not isinstance(actual, bool)
                    and math.isfinite(actual) and abs(actual - expected) <= max(fixture["numericTolerance"], 1e-9),
                    "INDEPENDENT_NUMERIC_MISMATCH:" + selector)
    require(set(final.get("values", {})) == set(fixture["canonicalOutputSelectors"]),
            "CANONICAL_OUTPUT_SELECTORS_MISMATCH")
    require(final.get("values") == expected_values, "CANONICAL_VALUES_MISMATCH")
    require(set(final.get("decisions", {})) == set(fixture["decisions"]), "DECISION_SELECTORS_MISMATCH")
    require(final.get("decisions") == expected_decisions, "DECISIONS_MISMATCH")
    require(final.get("rankings") == fixture["rankings"], "RANKINGS_MISMATCH")
    require(final.get("witnessDigests") == expected_witnesses, "WITNESS_DIGEST_MISMATCH")
    require(stages[-1].get("canonicalOutputs") == final, "STAGE_CANONICAL_OUTPUT_MISMATCH")
    for name, expected in final["values"].items():
        observed = pointer(receipt, name)
        if isinstance(expected, (int, float)) and not isinstance(expected, bool):
            require(isinstance(observed, (int, float)) and not isinstance(observed, bool)
                    and math.isfinite(observed) and math.isfinite(expected), "OUTPUT_NONFINITE:" + name)
            require(observed == expected, "OUTPUT_RECORD_MISMATCH:" + name)
        else:
            require(observed == expected, "OUTPUT_DECISION_MISMATCH:" + name)
    return True


def execute_stage(stage, fixture, repo, work, pause_file=None):
    started = utcnow()
    started_monotonic = time.monotonic()
    result = {"id": stage["id"], "kind": stage["kind"], "startedAt": started,
              "backend": fixture["backend"], "floatMode": fixture["floatMode"]}
    if pause_file is not None:
        atomic_json(pause_file, {"ready": True, "stage": stage["id"], "pid": os.getpid(),
                                 "startedAt": utcnow()})
        while Path(pause_file).exists():
            time.sleep(0.02)
    try:
        if stage["kind"] == "command":
            output = relative_file(work, stage["output"])
            substitutions = {
                "{python}": str(sys.executable), "{input}": stage["input"],
                "{output}": str(output),
            }
            argv = [substitutions.get(v, v) for v in stage["argv"]]
            require(digest(command_identity(stage)) == stage["commandSha256"],
                    "COMMAND_DIGEST_MISMATCH:" + stage["id"])
            cwd = relative_file(repo, stage["cwd"])
            # Authenticate immediately before launch. Pre/post checks alone miss
            # a mutate-and-restore during the child, so also poll while it lives.
            # This is bounded fixture monitoring, not a general filesystem-race proof.
            sealed, execution_root = make_sealed_execution_copy(fixture, repo)
            try:
                execution_cwd = relative_file(execution_root, stage["cwd"])
                sealed_argv = [str(relative_file(execution_root, stage["input"]))
                               if value == stage["input"] else value for value in argv]
                before = command_execution_identity(fixture, repo, stage, execution_root)
                result["commandExecutionSha256"] = before
                result["command"] = argv
                result["commandSha256"] = stage["commandSha256"]
                proc = subprocess.Popen(sealed_argv, cwd=str(execution_cwd), stdout=subprocess.PIPE,
                                        stderr=subprocess.PIPE)
                deadline = time.monotonic() + 180
                monitor = {"polls": 0, "changedDuringExecution": False,
                           "terminatedAfterIdentityChange": False,
                           "boundary": "DECLARED_SOURCE_AND_PYTHON_EXECUTABLE_ONLY"}
                result["commandExecutionMonitor"] = monitor
                stdout = stderr = b""
                identity_changed = False
                try:
                    while True:
                        try:
                            stdout, stderr = proc.communicate(timeout=0.01)
                            break
                        except subprocess.TimeoutExpired:
                            monitor["polls"] += 1
                            try:
                                during = observed_execution_identity(fixture, repo, stage, execution_root)
                            except Exception as error:
                                during = None
                                monitor["identityCheckError"] = type(error).__name__ + ":" + str(error)
                            if during != before:
                                monitor["changedDuringExecution"] = True
                                identity_changed = True
                                monitor["detectedCommandExecutionSha256"] = during
                                proc.kill()
                                stdout, stderr = proc.communicate(timeout=10)
                                monitor["terminatedAfterIdentityChange"] = True
                                break
                            if time.monotonic() >= deadline:
                                proc.kill()
                                stdout, stderr = proc.communicate(timeout=10)
                                raise Rejected("STAGE_TIMEOUT:" + stage["id"])
                    result["exitCode"] = proc.returncode
                    result["stdoutSha256"] = hashlib.sha256(stdout).hexdigest()
                    result["stderrSha256"] = hashlib.sha256(stderr).hexdigest()
                    try:
                        after = observed_execution_identity(fixture, repo, stage, execution_root)
                    except Exception as error:
                        after = None
                        result["postIdentityCheckError"] = type(error).__name__ + ":" + str(error)
                    result["postCommandExecutionSha256"] = after
                    if identity_changed or after != before:
                        raise Rejected("COMMAND_EXECUTION_IDENTITY_CHANGED")
                    if proc.returncode != 0:
                        result["error"] = stderr.decode("utf-8", "replace")[-2000:]
                        raise Rejected("STAGE_EXIT_NONZERO:" + stage["id"])
                finally:
                    if proc.poll() is None:
                        proc.kill()
                        proc.communicate(timeout=10)
            finally:
                try:
                    sealed.cleanup()
                except PermissionError:
                    # A Windows child may briefly retain its executable mapping.
                    # Never erase the actual identity/result verdict for cleanup.
                    result["sealedCopyCleanup"] = "RETAINED_TEMPORARY_DIRECTORY"
        elif stage["kind"] == "fixture-checkpoint":
            # Bind the canonical source before any compute stage runs.
            sys.path.insert(0, str(repo))
            from coffee.canonical import canonical_bytes
            from coffee.parser import parse
            path = relative_file(work, fixture["checkpoint"]["path"])
            source = relative_file(repo, fixture["stages"][1]["input"]).read_text(encoding="utf-8")
            atomic_json(path, {"schema": fixture["checkpoint"]["schema"],
                               "fixtureSha256": fixture["fixtureSha256"],
                               "driverSha256": fixture["driverSha256"],
                               "executionCommit": subprocess.check_output(
                                   ["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip(),
                               "sourceClosureSha256": closure_digest(fixture, repo),
                               "canonicalInputSha256": hashlib.sha256(canonical_bytes(parse(source))).hexdigest()})
            result["exitCode"] = 0
        elif stage["kind"] == "certificate-check":
            sys.path.insert(0, str(repo))
            from coffee.checker import check_certificate
            receipt = load_json(relative_file(work, stage["receipt"]))
            source = relative_file(repo, fixture["stages"][1]["input"]).read_text(encoding="utf-8")
            result["certificateCheck"] = check_certificate(receipt, source)
            result["exitCode"] = 0
        elif stage["kind"] == "canonical-observation":
            receipt = load_json(relative_file(work, stage["receipt"]))
            result["canonicalOutputs"] = {
                "certificateCanonicalSha256": digest(receipt),
                "values": {name: pointer(receipt, name) for name in fixture["canonicalOutputSelectors"]},
                "decisions": {name: pointer(receipt, name) for name in fixture["decisions"]},
                "rankings": fixture["rankings"],
                "witnessDigests": {fixture["witnessDigestSelector"]: pointer(receipt, fixture["witnessDigestSelector"])},
            }
            result["exitCode"] = 0
        else:
            raise Rejected("UNKNOWN_STAGE_KIND:" + stage["kind"])
        result["status"] = "PASS"
    except Exception as error:
        # Invalid certificates are domain rejections, not unclassified CLI crashes.
        if type(error).__name__ == "CertificateRejected":
            reason = "CERTIFICATE_REJECTED:" + str(error)
        elif isinstance(error, Rejected):
            reason = str(error)
        else:
            reason = "STAGE_EXECUTION_ERROR:" + type(error).__name__ + ":" + str(error)
        result.update(status="FAIL", reason=reason)
        if "exitCode" not in result:
            result["exitCode"] = None
    result["endedAt"] = utcnow()
    result["wallClockSeconds"] = round(time.monotonic() - started_monotonic, 6)
    if stage["kind"] == "fixture-checkpoint":
        output = relative_file(work, fixture["checkpoint"]["path"])
    elif stage.get("output"):
        output = relative_file(work, stage["output"])
    else:
        output = None
    if output is not None and output.exists():
        result["output"] = {"path": output.name, "bytes": output.stat().st_size,
                            "sha256": file_digest(output)}
        if output.suffix == ".json":
            result["output"]["jsonSha256"] = digest(load_json(output))
    return result


def save_state(work, fixture, completed, interruptions):
    state = {"schema": "szl.quartet.replay-state.v1", "fixtureSha256": fixture["fixtureSha256"],
             "completed": completed, "interruptions": interruptions}
    state["stateSha256"] = digest(state)
    atomic_json(Path(work) / "state.json", state)


def new_run(fixture, repo, work, pause_file=None, pause_after_commits=0, tamper_fixture=False):
    inputs = verify_fixture(fixture, repo, tamper_fixture=tamper_fixture)
    require(not (Path(work) / "state.json").exists(), "RUN_STATE_ALREADY_EXISTS")
    save_state(work, fixture, [], [])
    completed = []
    for stage in fixture["stages"]:
        pause = pause_file if pause_file is not None and len(completed) == pause_after_commits else None
        result = execute_stage(stage, fixture, repo, work, pause_file=pause)
        result["previousStageSha256"] = completed[-1]["recordSha256"] if completed else None
        result["recordSha256"] = digest({k: v for k, v in result.items() if k != "recordSha256"})
        if result["status"] != "PASS":
            save_state(work, fixture, completed, [])
            return finish_observation(fixture, completed + [result], result["reason"], repo=repo)
        completed.append(result)
        save_state(work, fixture, completed, [])
    return finish_observation(fixture, completed, repo=repo)


def resume(fixture, repo, work):
    verify_fixture(fixture, repo)
    state = load_json(Path(work) / "state.json")
    require(digest({k: v for k, v in state.items() if k != "stateSha256"}) == state["stateSha256"],
            "CHECKPOINT_DIGEST_MISMATCH")
    require(state["fixtureSha256"] == fixture["fixtureSha256"], "CHECKPOINT_FIXTURE_MISMATCH")
    completed = state["completed"]
    require(isinstance(completed, list) and len(completed) < len(fixture["stages"]), "CHECKPOINT_NOT_RESUMABLE")
    require(isinstance(state.get("interruptions"), list), "CHECKPOINT_INTERRUPTIONS_MALFORMED")
    require([s["id"] for s in completed] == [s["id"] for s in fixture["stages"][:len(completed)]],
            "CHECKPOINT_STAGE_SEQUENCE_MISMATCH")
    previous = None
    for index, stage in enumerate(completed):
        require(stage["previousStageSha256"] == previous, "CHECKPOINT_LINK_MISMATCH:" + stage["id"])
        record = {k: v for k, v in stage.items() if k != "recordSha256"}
        require(digest(record) == stage["recordSha256"], "CHECKPOINT_RECORD_MISMATCH:" + stage["id"])
        verify_stage(stage, work)
        expected = fixture["stages"][index]
        require(stage["id"] == expected["id"] and stage["kind"] == expected["kind"], "CHECKPOINT_STAGE_MISMATCH")
        require(stage["status"] == "PASS" and stage["exitCode"] == 0, "CHECKPOINT_STAGE_NOT_PASS")
        if expected["kind"] == "fixture-checkpoint":
            verify_checkpoint_binding(fixture, repo, work)
        elif expected["kind"] == "command":
            require(stage.get("commandSha256") == expected["commandSha256"], "CHECKPOINT_COMMAND_MISMATCH")
            require(stage.get("commandExecutionSha256") ==
                    command_execution_identity(fixture, repo, expected),
                    "CHECKPOINT_COMMAND_EXECUTION_IDENTITY_MISMATCH")
            require(stage.get("postCommandExecutionSha256") == stage.get("commandExecutionSha256"),
                    "CHECKPOINT_POST_COMMAND_EXECUTION_IDENTITY_MISMATCH")
            monitor = stage.get("commandExecutionMonitor", {})
            require(monitor.get("boundary") == "DECLARED_SOURCE_AND_PYTHON_EXECUTABLE_ONLY"
                    and monitor.get("changedDuringExecution") is False
                    and monitor.get("terminatedAfterIdentityChange") is False
                    and isinstance(monitor.get("polls"), int) and monitor["polls"] >= 0,
                    "CHECKPOINT_COMMAND_EXECUTION_MONITOR_INVALID")
        previous = stage["recordSha256"]
    require(len(state["interruptions"]) == 1, "INTERRUPTION_LINEAGE_MISMATCH")
    for record in state["interruptions"]:
        require(record.get("mechanism") == "REAL_SUBPROCESS_KILL", "INTERRUPTION_MECHANISM_MISMATCH")
        require(record.get("completedStagesAtKill") == len(completed) and
                record.get("completedStageIds") == [stage["id"] for stage in completed], "INTERRUPTION_LINEAGE_MISMATCH")
        ready = record.get("ready", {})
        require(ready.get("ready") is True and ready.get("stage") == fixture["stages"][len(completed)]["id"],
                "INTERRUPTION_STAGE_MISMATCH")
        require(load_json(Path(work) / "interruption.json") == record, "INTERRUPTION_RECORD_MISMATCH")
    for stage in fixture["stages"][len(completed):]:
        result = execute_stage(stage, fixture, repo, work)
        result["previousStageSha256"] = previous
        result["recordSha256"] = digest({k: v for k, v in result.items() if k != "recordSha256"})
        if result["status"] != "PASS":
            save_state(work, fixture, completed, state["interruptions"])
            return finish_observation(fixture, completed + [result], result["reason"], repo=repo,
                                      resumed_from=state["interruptions"])
        completed.append(result)
        previous = result["recordSha256"]
        save_state(work, fixture, completed, state["interruptions"])
    observation = finish_observation(fixture, completed, resumed_from=state["interruptions"], repo=repo)
    verify_observation(observation, fixture, work, repo=repo)
    return observation


def finish_observation(fixture, completed, failure=None, resumed_from=None, repo=None):
    observation = {
        "schema": SCHEMA, "status": "HOLD", "signature": None,
        "claim": "BOUNDED_CPU_FIXTURE_OBSERVATION_NOT_QUARTET_REPLAY_OR_PROMOTION",
        "observedAt": utcnow(), "source": fixture["source"],
        "executionCommit": subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip(),
        "driverSha256": file_digest(Path(__file__).resolve()),
        "fixtureSha256": fixture["fixtureSha256"], "recipeSha256": fixture["recipeSha256"],
        "backend": fixture["backend"], "floatMode": fixture["floatMode"],
        "numericTolerance": fixture["numericTolerance"],
        "environment": {"platform": platform.platform(), "machine": platform.machine(),
                        "python": platform.python_version(), "kernel": platform.release(),
                        "cuda": None, "gpu": None},
        "stages": completed, "holds": HOLD_REASONS,
        "resumedFrom": resumed_from or [],
    }
    if failure:
        observation["failures"] = [failure]
    if completed and completed[-1]["kind"] == "canonical-observation" and completed[-1]["status"] == "PASS":
        observation["canonicalOutputs"] = completed[-1]["canonicalOutputs"]
        observation["fixtureExecution"] = "COMPLETE"
    else:
        observation["canonicalOutputs"] = None
        observation["fixtureExecution"] = "INCOMPLETE"
    observation["observationSha256"] = digest(observation)
    return observation


def rejected_observation(fixture, repo, work, reason):
    """Minimal durable early rejection; never presented as a resumable checkpoint."""
    observation = finish_observation(fixture, [], reason, repo=repo)
    observation["fixtureExecution"] = "REJECTED"
    observation["observationSha256"] = digest({k: v for k, v in observation.items()
                                              if k != "observationSha256"})
    if work is not None:
        atomic_json(Path(work) / "observation.json", observation)
    return observation


def verify_only(fixture, repo, work):
    verify_fixture(fixture, repo)
    observation = load_json(Path(work) / "observation.json")
    verify_observation(observation, fixture, work, repo=repo)
    return {"status": "HOLD", "verification": "ARTIFACTS_AND_CHAIN_MATCH",
            "observationSha256": observation["observationSha256"]}


def real_interrupt(repo, work, after_commits=1):
    fixture = load_json(repo / "scripts/fixtures/quartet_replay/coffee-fixture-v1.json")
    require(isinstance(after_commits, int) and not isinstance(after_commits, bool) and
            0 <= after_commits < len(fixture["stages"]), "BAD_INTERRUPTION_COMMIT_COUNT")
    work.mkdir(parents=True, exist_ok=True)
    pause = work / "driver-ready.json"
    require(not (work / "state.json").exists(), "RUN_STATE_ALREADY_EXISTS")
    command = [sys.executable, str(Path(__file__).resolve()), "run",
                                "--repo", str(repo), "--work", str(work),
                                "--pause-file", str(pause), "--pause-after-commits", str(after_commits)]
    process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    deadline = time.monotonic() + 10
    while not pause.exists():
        if process.poll() is not None:
            stdout, stderr = process.communicate(timeout=10)
            raise Rejected("DRIVER_EXITED_BEFORE_INTERRUPTION:STDOUT=" +
                           stdout.decode("utf-8", "replace")[-1000:] +
                           ":STDERR=" + stderr.decode("utf-8", "replace")[-1000:])
        require(time.monotonic() < deadline, "DRIVER_READY_TIMEOUT")
        time.sleep(0.01)
    ready = load_json(pause)
    process.kill()
    stdout, stderr = process.communicate(timeout=10)
    state = load_json(work / "state.json")
    require(len(state["completed"]) == after_commits, "INTERRUPTION_COMMIT_COUNT_MISMATCH")
    record = {"mechanism": "REAL_SUBPROCESS_KILL", "ready": ready,
              "exitCode": process.returncode, "stdoutSha256": hashlib.sha256(stdout).hexdigest(),
              "stderrSha256": hashlib.sha256(stderr).hexdigest(),
              "completedStagesAtKill": len(state["completed"]),
              "completedStageIds": [stage["id"] for stage in state["completed"]],
              "terminatedBeforeNextStageCompleted": ready["stage"]}
    require(record["exitCode"] < 0 if os.name != "nt" else record["exitCode"] is not None,
            "PROCESS_EXIT_STATUS_MISSING")
    record["windowsExitCodeNotKillProof"] = os.name == "nt"
    state["interruptions"] = [record]
    state["stateSha256"] = digest({k: v for k, v in state.items() if k != "stateSha256"})
    atomic_json(work / "state.json", state)
    atomic_json(work / "interruption.json", record)
    pause.unlink()
    return record


def self_test(repo):
    fixture = load_json(repo / "scripts/fixtures/quartet_replay/coffee-fixture-v1.json")
    verify_fixture(fixture, repo)
    with tempfile.TemporaryDirectory(prefix="quartet-replay-test-") as temporary:
        root = Path(temporary)
        tamper_repo = root / "tamper-repo"
        # Never copy a linked-worktree .git pointer: it would redirect checkouts
        # into the real source worktree. The tamper repository is self-contained.
        shutil.copytree(str(repo), str(tamper_repo), ignore=shutil.ignore_patterns(
            ".git", ".lake", "__pycache__", "target", "scripts/__pycache__"))
        for command in (["init", "--initial-branch=fixture-test"],
                        ["config", "core.autocrlf", "false"],
                        ["config", "commit.gpgsign", "false"],
                        ["config", "user.email", "fixture-test@example.invalid"],
                        ["config", "user.name", "Fixture Test"]):
            subprocess.run(["git", "-C", str(tamper_repo)] + command,
                           check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        subprocess.run(["git", "-C", str(tamper_repo), "add", "-A"],
                       check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        subprocess.run(["git", "-C", str(tamper_repo), "commit", "-m", "isolated tamper fixture"],
                       check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        execution_commit = subprocess.check_output(["git", "-C", str(tamper_repo), "rev-parse", "HEAD"], text=True).strip()
        tamper_fixture = copy.deepcopy(fixture)
        tamper_fixture["source"]["commit"] = execution_commit
        tamper_fixture["fixtureSha256"] = digest({k: v for k, v in tamper_fixture.items() if k != "fixtureSha256"})
        atomic_json(tamper_repo / "scripts/fixtures/quartet_replay/coffee-fixture-v1.json", tamper_fixture)
        subprocess.run(["git", "-C", str(tamper_repo), "add", "scripts/fixtures/quartet_replay/coffee-fixture-v1.json"],
                       check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        subprocess.run(["git", "-C", str(tamper_repo), "commit", "-m", "isolated fixture binding"],
                       check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        execution_commit = subprocess.check_output(["git", "-C", str(tamper_repo), "rev-parse", "HEAD"], text=True).strip()
        subprocess.run(["git", "-C", str(tamper_repo), "checkout", "--detach",
                        execution_commit], check=True, stdout=subprocess.PIPE,
                       stderr=subprocess.PIPE)
        subprocess.run(["git", "-C", str(tamper_repo), "reset", "--hard"], check=True,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        source_path = tamper_repo / "examples/multilayer_absorber.coffee"
        original = source_path.read_bytes()
        source_path.write_bytes(original[:-1] + bytes([original[-1] ^ 1]))
        try:
            new_run(tamper_fixture, tamper_repo, root / "tampered-input", tamper_fixture=True)
        except Rejected as error:
            require(str(error).startswith("INPUT_DIGEST_MISMATCH"), "WRONG_INPUT_TAMPER_REJECTION")
        else:
            raise Rejected("INPUT_TAMPER_ACCEPTED")
        source_path.write_bytes(original)
        control_work = root / "control"
        control = new_run(fixture, repo, control_work)
        atomic_json(control_work / "observation.json", control)
        verify_observation(control, fixture, control_work, repo=repo)
        require(control["fixtureExecution"] == "COMPLETE", "CONTROL_INCOMPLETE")
        receipt_path = control_work / "coffee-receipt.json"
        receipt_bytes = receipt_path.read_bytes()
        changed = bytearray(receipt_bytes)
        changed[0] = ord("{") if changed[0] != ord("{") else ord("[")
        receipt_path.write_bytes(bytes(changed))
        try:
            verify_observation(control, fixture, control_work, repo=repo)
        except Rejected as error:
            require(str(error).startswith("OUTPUT_DIGEST_MISMATCH"), "WRONG_OUTPUT_TAMPER_REJECTION")
        else:
            raise Rejected("OUTPUT_BYTES_TAMPER_ACCEPTED")
        receipt_path.write_bytes(receipt_bytes)
        def rehash_observation(value):
            for index, stage in enumerate(value["stages"]):
                stage["recordSha256"] = digest({k: v for k, v in stage.items() if k != "recordSha256"})
                if index + 1 < len(value["stages"]):
                    value["stages"][index + 1]["previousStageSha256"] = stage["recordSha256"]
            value["observationSha256"] = digest({k: v for k, v in value.items() if k != "observationSha256"})
        hash_tampered = copy.deepcopy(control)
        hash_tampered["stages"][1]["output"]["sha256"] = "0" * 64
        rehash_observation(hash_tampered)
        try:
            verify_observation(hash_tampered, fixture, control_work, repo=repo)
        except Rejected as error:
            require(str(error).startswith("OUTPUT_DIGEST_MISMATCH"), "WRONG_OUTPUT_HASH_REJECTION")
        else:
            raise Rejected("OUTPUT_HASH_TAMPER_ACCEPTED")
        stage_tampered = copy.deepcopy(control)
        stage_tampered["stages"][0]["wallClockSeconds"] += 1
        try:
            verify_observation(stage_tampered, fixture, control_work, repo=repo)
        except Rejected as error:
            require(str(error) == "OBSERVATION_DIGEST_MISMATCH", "WRONG_STAGE_TAMPER_REJECTION")
        else:
            raise Rejected("STAGE_RECORD_TAMPER_ACCEPTED")
        report_tampered = copy.deepcopy(control)
        report_tampered["stages"][2]["certificateCheck"]["independent_band"]["alpha_min"] += 1
        rehash_observation(report_tampered)
        try:
            verify_observation(report_tampered, fixture, control_work, repo=repo)
        except Rejected as error:
            require(str(error) == "CERTIFICATE_CHECK_REPORT_MISMATCH", "WRONG_CHECK_REPORT_REJECTION")
        else:
            raise Rejected("CHECK_REPORT_TAMPER_ACCEPTED")
        execution_tampered = copy.deepcopy(control)
        execution_tampered["executionCommit"] = fixture["source"]["commit"]
        execution_tampered["observationSha256"] = digest({k: v for k, v in execution_tampered.items() if k != "observationSha256"})
        try:
            verify_observation(execution_tampered, fixture, control_work, repo=repo)
        except Rejected as error:
            require(str(error) == "EXECUTION_COMMIT_MISMATCH", "WRONG_EXECUTION_COMMIT_REJECTION")
        else:
            raise Rejected("EXECUTION_COMMIT_TAMPER_ACCEPTED")
        killed_work = root / "killed"
        kill_record = real_interrupt(repo, killed_work)
        if kill_record["completedStagesAtKill"] != 1 or kill_record["completedStageIds"] != ["01-checkpoint"]:
            raise Rejected("INTERRUPTION_NOT_AFTER_ONE_COMMIT")
        killed_state = load_json(killed_work / "state.json")
        killed_checkpoint_record = killed_state["completed"][0]["recordSha256"]
        pristine_killed = root / "pristine-killed"
        shutil.copytree(str(killed_work), str(pristine_killed))
        for name in ("checkpoint", "lineage"):
            rejected_work = root / ("tampered-" + name)
            shutil.copytree(str(pristine_killed), str(rejected_work))
            if name == "checkpoint":
                path = rejected_work / "canonical-input.json"
                checkpoint = load_json(path)
                checkpoint["canonicalInputSha256"] = "0" * 64
                atomic_json(path, checkpoint)
                state = load_json(rejected_work / "state.json")
                record = state["completed"][0]
                record["output"]["sha256"] = file_digest(path)
                record["output"]["jsonSha256"] = digest(checkpoint)
                record["recordSha256"] = digest({k: v for k, v in record.items() if k != "recordSha256"})
            else:
                state = load_json(rejected_work / "state.json")
                state["interruptions"][0]["completedStageIds"] = ["wrong-stage"]
                atomic_json(rejected_work / "interruption.json", state["interruptions"][0])
            state["stateSha256"] = digest({k: v for k, v in state.items() if k != "stateSha256"})
            atomic_json(rejected_work / "state.json", state)
            try:
                resume(fixture, repo, rejected_work)
            except Rejected as error:
                expected = "CHECKPOINT_INPUT_MISMATCH" if name == "checkpoint" else "INTERRUPTION_LINEAGE_MISMATCH"
                require(str(error) == expected, "WRONG_" + name.upper() + "_REJECTION")
                require(not (rejected_work / "coffee-receipt.json").exists(), "RESUME_RAN_COMPUTE_AFTER_TAMPER")
            else:
                raise Rejected(name.upper() + "_TAMPER_ACCEPTED")
        resumed = resume(fixture, repo, killed_work)
        if resumed["stages"][0]["recordSha256"] != killed_checkpoint_record or resumed["resumedFrom"] != [kill_record]:
            raise Rejected("CHECKPOINT_REUSE_OR_LINEAGE_FAILED")
        atomic_json(killed_work / "observation.json", resumed)
        for key in ("values", "decisions", "rankings", "witnessDigests"):
            require(resumed["canonicalOutputs"][key] == control["canonicalOutputs"][key],
                    "RESUME_CANONICAL_OUTPUT_MISMATCH:" + key)
        require([s["id"] for s in resumed["stages"]] == [s["id"] for s in control["stages"]],
                "RESUME_STAGE_SEQUENCE_MISMATCH")
        tampered = copy.deepcopy(control)
        tampered["canonicalOutputs"]["values"]["/result/points"] += 1
        rehash_observation(tampered)
        try:
            verify_observation(tampered, fixture, control_work, repo=repo)
        except Rejected as error:
            require(str(error) == "CANONICAL_VALUES_MISMATCH", "WRONG_RECEIPT_FIELD_REJECTION")
        else:
            raise Rejected("RECEIPT_FIELD_TAMPER_ACCEPTED")
        return {"status": "HOLD", "fixture": "PASS", "controlStages": len(control["stages"]),
                "resumedStages": len(resumed["stages"]),
                "resumedFromReceiptedSteps": kill_record["completedStagesAtKill"],
                "realSubprocessKillExitCode": kill_record["exitCode"],
                "canonicalOutputsEqual": True,
                "inputTamperRejected": "INPUT_DIGEST_MISMATCH",
                "outputTamperRejected": "OUTPUT_DIGEST_MISMATCH",
                "outputHashTamperRejected": "OUTPUT_DIGEST_MISMATCH",
                "observationTamperRejected": "CANONICAL_VALUES_MISMATCH",
                "stageRecordTamperRejected": "OBSERVATION_DIGEST_MISMATCH",
                "certificateReportTamperRejected": "CERTIFICATE_CHECK_REPORT_MISMATCH",
                "executionCommitTamperRejected": "EXECUTION_COMMIT_MISMATCH",
                "checkpointBeforeResumeRejected": "CHECKPOINT_INPUT_MISMATCH",
                "interruptionLineageRejected": "INTERRUPTION_LINEAGE_MISMATCH",
                "computeAfterCheckpointTamper": False}


def execute_operation(args):
    repo = Path(args.repo).resolve()
    fixture = load_json(args.fixture)
    if args.operation == "self-test":
        return self_test(repo), None
    if args.work is None:
        raise Rejected("WORK_DIRECTORY_REQUIRED")
    args.work.mkdir(parents=True, exist_ok=True)
    if args.operation == "run":
        result = new_run(fixture, repo, args.work, pause_file=args.pause_file,
                         pause_after_commits=args.pause_after_commits)
    elif args.operation == "resume":
        result = resume(fixture, repo, args.work)
    elif args.operation == "verify":
        result = verify_only(fixture, repo, args.work)
    elif args.operation == "real-interrupt":
        result = real_interrupt(repo, args.work, after_commits=args.pause_after_commits)
    else:
        raise Rejected("UNKNOWN_OPERATION")
    if args.operation in ("run", "resume"):
        # Persist incomplete execution before returning the nonzero CLI verdict.
        atomic_json(args.work / "observation.json", result)
    return result, args.work


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("run", "resume", "verify", "real-interrupt", "self-test"))
    parser.add_argument("--fixture", default=str(Path(__file__).parent / "fixtures/quartet_replay/coffee-fixture-v1.json"))
    parser.add_argument("--repo", default=str(Path(__file__).resolve().parents[1]))
    parser.add_argument("--work", type=Path)
    parser.add_argument("--pause-file", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--pause-after-commits", type=int, default=1, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    try:
        result, _work = execute_operation(args)
        print(json.dumps(result, indent=2, ensure_ascii=True, allow_nan=False))
        return 0 if (result.get("fixtureExecution") == "COMPLETE" or result.get("fixture") == "PASS"
                     or result.get("verification") or result.get("mechanism") == "REAL_SUBPROCESS_KILL") else 2
    except (OSError, ValueError, TypeError, KeyError, IndexError, ArithmeticError, AttributeError,
            subprocess.SubprocessError) as error:
        reason = "EXECUTION_ERROR:" + type(error).__name__
        try:
            if args.operation in ("run", "resume") and args.work is not None:
                fixture = load_json(args.fixture)
                result = rejected_observation(fixture, Path(args.repo).resolve(), args.work, reason)
            else:
                result = {"schema": SCHEMA, "status": "HOLD", "signature": None,
                          "fixtureExecution": "REJECTED", "reason": reason}
        except Exception:
            result = {"schema": SCHEMA, "status": "HOLD", "signature": None,
                      "fixtureExecution": "REJECTED", "reason": reason,
                      "failureObservationPersistence": "FAILED"}
        print(json.dumps(result, indent=2, ensure_ascii=True, allow_nan=False))
        return 1
    except Rejected as error:
        try:
            if args.operation in ("run", "resume") and args.work is not None:
                fixture = load_json(args.fixture)
                result = rejected_observation(fixture, Path(args.repo).resolve(), args.work, str(error))
            else:
                result = {"schema": SCHEMA, "status": "HOLD", "signature": None,
                          "fixtureExecution": "REJECTED", "reason": str(error)}
        except Exception:
            result = {"schema": SCHEMA, "status": "HOLD", "signature": None,
                      "fixtureExecution": "REJECTED", "reason": str(error),
                      "failureObservationPersistence": "FAILED"}
        print(json.dumps(result, indent=2, ensure_ascii=True, allow_nan=False))
        return 1


if __name__ == "__main__":
    sys.exit(main())
