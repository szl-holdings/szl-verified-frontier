"""Load committed quartet replay evidence for the read-only product plane.

The clean-replay driver writes an unsigned HOLD observation. A detached
Ed25519 signature can authenticate those exact bytes. This loader verifies
that signature against the public key registry and never reads a private key.

A verified observation may inform the replay gate when:
  * every recorded step passed and the checkout was clean,
  * the only hold reasons are the driver's unsigned-observation reasons, and
  * the observation names the served commit, or the served commit is a
    descendant whose diff contains only committed evidence files.

Missing history, a bad signature, or a source change stays fail-closed.
An independent second environment is reported separately and is not invented:
it counts only when its own observation carries a verified detached signature,
names the same source commit, ran on a different host, passed every step, and a
committed comparison (with both COFFEE receipts) agrees. The replay gate passes
only with both environments (docs/replay-runbook.md step 7).

A product-plane deployment record (issue #69) counts only when it carries a
verified detached signature, every recorded live check passed, and the deployed
commit is the served commit or an evidence-only ancestor of it.
"""
from __future__ import annotations

import base64
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from quartet_receipts.key_registry import load_and_validate, validate_registry

OBSERVATION = Path("receipts/quartet/clean-replay-observation-forever-home.json")
SIGNATURE = Path("receipts/quartet/clean-replay-observation-forever-home.signature.json")
REGISTRY = Path("registry/quartet-key-registry.json")
SECOND_OBSERVATION = Path("receipts/quartet/clean-replay-observation-second-environment.json")
SECOND_SIGNATURE = Path("receipts/quartet/clean-replay-observation-second-environment.signature.json")
COMPARISON = Path("receipts/quartet/clean-replay-comparison.json")
COFFEE_PRIMARY = Path("receipts/quartet/clean-replay-coffee-receipt-forever-home.json")
COFFEE_SECOND = Path("receipts/quartet/clean-replay-coffee-receipt-second-environment.json")
DEPLOYMENT = Path("receipts/quartet/product-plane-deployment.json")
DEPLOYMENT_SIGNATURE = Path("receipts/quartet/product-plane-deployment.signature.json")
DOMAIN = b"szl.quartet.clean-replay-observation.v1"
DEPLOYMENT_DOMAIN = b"szl.quartet.product-plane-deployment.v1"
DEPLOYMENT_SCHEMA = "szl.quartet.product-plane-deployment.v1"
DEPLOYMENT_CHECKS = ("healthz", "root_ui", "read_model", "edge_render")
COMPARISON_SCHEMA = "szl.quartet.clean-replay-comparison.v1"
UNSIGNED_HOLD_REASONS = {"OWNER_SIGNER_UNAVAILABLE", "OBSERVATION_UNSIGNED"}
EVIDENCE_ONLY_PREFIXES = ("receipts/", "registry/")
EVIDENCE_ONLY_FILES = {".gitleaks.toml"}


def _git(repo: Path, *args: str) -> tuple[int, str]:
    try:
        out = subprocess.run(["git", "-C", str(repo), *args], capture_output=True,
                             text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return 1, ""
    return out.returncode, out.stdout


def _read_json(path: Path):
    if path.is_symlink() or not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def load_registry_status(repo: Path) -> dict | None:
    path = Path(repo) / REGISTRY
    if not path.exists():
        return None
    return load_and_validate(path)


def _production_entry(registry: dict, key_id: str, signed_at: str | None):
    if validate_registry(registry).get("status") != "PRODUCTION_KEY_REGISTERED":
        return None, "REGISTRY_NOT_PRODUCTION"
    entry = next((k for k in registry.get("keys", []) if k.get("key_id") == key_id), None)
    if entry is None:
        return None, "KEY_NOT_IN_REGISTRY"
    if entry.get("purpose") != "production":
        return None, "KEY_NOT_PRODUCTION"
    if entry.get("revoked"):
        return None, "KEY_REVOKED"
    if signed_at:
        if not (entry.get("valid_from", "") <= signed_at <= entry.get("valid_to", "")):
            return None, "KEY_OUTSIDE_VALIDITY_WINDOW"
    return entry, None


def verify_detached_signature(observation_bytes: bytes, signature: dict, registry: dict,
                              domain: bytes = DOMAIN) -> tuple[bool, str | None]:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    if not isinstance(signature, dict):
        return False, "SIGNATURE_UNREADABLE"
    if signature.get("schema") != "szl.quartet.replay-observation-signature.v1":
        return False, "SIGNATURE_SCHEMA_MISMATCH"
    if signature.get("algorithm") != "Ed25519":
        return False, "SIGNATURE_ALGORITHM_UNSUPPORTED"
    if signature.get("domain") != domain.decode("ascii"):
        return False, "SIGNATURE_DOMAIN_MISMATCH"
    digest = hashlib.sha256(observation_bytes).hexdigest()
    if signature.get("observation_sha256") != digest:
        return False, "OBSERVATION_HASH_MISMATCH"
    if signature.get("observation_bytes") != len(observation_bytes):
        return False, "OBSERVATION_LENGTH_MISMATCH"
    entry, reason = _production_entry(registry, signature.get("key_id"), signature.get("signed_at"))
    if entry is None:
        return False, reason
    try:
        pub = serialization.load_pem_public_key(base64.b64decode(entry["public_key_pem_b64"]))
        if not isinstance(pub, Ed25519PublicKey):
            return False, "KEY_NOT_ED25519"
        der = pub.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
        if hashlib.sha256(der).hexdigest() != signature.get("key_id"):
            return False, "KEY_ID_MISMATCH"
        value = signature.get("signature_b64url") or ""
        raw = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
        pub.verify(raw, domain + bytes([0]) + observation_bytes)
    except Exception:
        return False, "SIGNATURE_INVALID"
    return True, None


def commit_binding(repo: Path, observation_commit: str | None, served_commit: str | None) -> dict:
    if not observation_commit or not served_commit:
        return {"applies": False, "reason": "SOURCE_COMMIT_UNREADABLE"}
    if observation_commit == served_commit:
        return {"applies": True, "reason": "EXACT_SOURCE_COMMIT", "changed_paths": []}
    code, _ = _git(repo, "merge-base", "--is-ancestor", observation_commit, served_commit)
    if code != 0:
        return {"applies": False, "reason": "REPLAY_OBSERVATION_STALE"}
    code, diff = _git(repo, "diff", "--name-only", observation_commit, served_commit)
    if code != 0:
        return {"applies": False, "reason": "REPLAY_OBSERVATION_STALE"}
    changed = [line for line in diff.splitlines() if line]
    unexpected = [
        path for path in changed
        if path not in EVIDENCE_ONLY_FILES and not path.startswith(EVIDENCE_ONLY_PREFIXES)
    ]
    if unexpected:
        return {"applies": False, "reason": "REPLAY_OBSERVATION_STALE", "changed_paths": changed,
                "unexpected_paths": unexpected}
    return {"applies": True, "reason": "EVIDENCE_ONLY_DESCENDANT", "changed_paths": changed}


def _steps_ok(observation: dict) -> tuple[bool, bool, bool]:
    steps = observation.get("steps") if isinstance(observation.get("steps"), list) else []
    steps_pass = bool(steps) and all(
        isinstance(step, dict) and step.get("status") == "PASS" and step.get("exit_code") == 0
        for step in steps
    )
    clean = observation.get("checkout_clean_before") is True and observation.get("checkout_clean_after") is True
    hold_reasons = [r for r in observation.get("hold_reasons", []) if isinstance(r, str)]
    return steps_pass, clean, set(hold_reasons) <= UNSIGNED_HOLD_REASONS


def _read_bytes(path: Path) -> bytes | None:
    if path.is_symlink() or not path.is_file():
        return None
    try:
        return path.read_bytes()
    except OSError:
        return None


def evaluate_second_environment(repo: Path, primary: dict, registry: dict | None) -> dict:
    """Decide whether a second, distinct, signed environment replayed the same commit.

    Fail closed: any missing or inconsistent piece leaves recorded False with reasons.
    """
    repo = Path(repo)
    reasons: list[str] = []
    second_bytes = _read_bytes(repo / SECOND_OBSERVATION)
    if second_bytes is None:
        return {"recorded": False, "reasons": ["SECOND_OBSERVATION_ABSENT"]}
    try:
        second = json.loads(second_bytes.decode("utf-8"))
    except (ValueError, UnicodeError):
        return {"recorded": False, "reasons": ["SECOND_OBSERVATION_UNREADABLE"]}
    if not isinstance(second, dict) or not isinstance(primary, dict):
        return {"recorded": False, "reasons": ["SECOND_OBSERVATION_NOT_OBJECT"]}
    signature = _read_json(repo / SECOND_SIGNATURE)
    if signature is None:
        reasons.append("SECOND_SIGNATURE_ABSENT")
    elif not isinstance(registry, dict):
        reasons.append("REGISTRY_ABSENT")
    else:
        ok, why = verify_detached_signature(second_bytes, signature, registry)
        if not ok:
            reasons.append("SECOND_" + (why or "SIGNATURE_INVALID"))
        elif signature.get("source_commit") != second.get("source_commit"):
            reasons.append("SECOND_SIGNATURE_SOURCE_COMMIT_MISMATCH")
    if second.get("schema") != primary.get("schema"):
        reasons.append("SECOND_SCHEMA_MISMATCH")
    if not second.get("source_commit") or second.get("source_commit") != primary.get("source_commit"):
        reasons.append("SECOND_SOURCE_COMMIT_MISMATCH")
    steps_pass, clean, unsigned_only = _steps_ok(second)
    if not steps_pass:
        reasons.append("SECOND_REPLAY_STEP_NOT_PASS")
    if not clean:
        reasons.append("SECOND_CHECKOUT_NOT_CLEAN")
    if not unsigned_only:
        reasons.append("SECOND_REPLAY_HOLD_REASONS_REMAIN")
    ids_a = sorted(s.get("id") for s in primary.get("steps", []) if isinstance(s, dict))
    ids_b = sorted(s.get("id") for s in second.get("steps", []) if isinstance(s, dict))
    if ids_a != ids_b:
        reasons.append("SECOND_STEP_SET_MISMATCH")
    env_a = primary.get("environment") or {}
    env_b = second.get("environment") or {}
    if not env_b.get("hostname_sha256") or env_a.get("hostname_sha256") == env_b.get("hostname_sha256"):
        reasons.append("ENVIRONMENTS_NOT_DISTINCT")
    comparison = _read_json(repo / COMPARISON)
    coffee_a = _read_bytes(repo / COFFEE_PRIMARY)
    coffee_b = _read_bytes(repo / COFFEE_SECOND)
    if not isinstance(comparison, dict):
        reasons.append("COMPARISON_ABSENT")
    else:
        if comparison.get("schema") != COMPARISON_SCHEMA:
            reasons.append("COMPARISON_SCHEMA_MISMATCH")
        if comparison.get("source_commit") != primary.get("source_commit"):
            reasons.append("COMPARISON_SOURCE_COMMIT_MISMATCH")
        if comparison.get("agreement") is not True or comparison.get("environments_distinct") is not True:
            reasons.append("COMPARISON_NOT_AGREED")
        expected = {"a": primary.get("coffee_receipt_sha256"), "b": second.get("coffee_receipt_sha256")}
        if comparison.get("coffee_receipt_sha256") != expected:
            reasons.append("COMPARISON_OBSERVATION_MISMATCH")
    if coffee_a is None or coffee_b is None:
        reasons.append("COFFEE_RECEIPTS_ABSENT")
    else:
        if hashlib.sha256(coffee_a).hexdigest() != primary.get("coffee_receipt_sha256"):
            reasons.append("COFFEE_PRIMARY_HASH_MISMATCH")
        if hashlib.sha256(coffee_b).hexdigest() != second.get("coffee_receipt_sha256"):
            reasons.append("COFFEE_SECOND_HASH_MISMATCH")
        try:
            ca, cb = json.loads(coffee_a), json.loads(coffee_b)
        except ValueError:
            ca = cb = None
        if not isinstance(ca, dict) or not isinstance(cb, dict):
            reasons.append("COFFEE_RECEIPT_UNREADABLE")
        else:
            keys = (set(ca) | set(cb)) - {"created_at"}
            if any(ca.get(k) != cb.get(k) for k in keys):
                reasons.append("COFFEE_CONTENT_MISMATCH")
    return {
        "recorded": not reasons,
        "reasons": sorted(set(reasons)),
        "label": second.get("label"),
        "observation_sha256": hashlib.sha256(second_bytes).hexdigest(),
        "platform": env_b.get("platform"),
    }


def load_deployment_record(repo: Path, served_commit: str | None) -> dict | None:
    """Return the product-plane deployment evidence, or None when no record exists."""
    repo = Path(repo)
    record_bytes = _read_bytes(repo / DEPLOYMENT)
    if record_bytes is None:
        return None
    reasons: list[str] = []
    try:
        record = json.loads(record_bytes.decode("utf-8"))
    except (ValueError, UnicodeError):
        return {"status": "HOLD", "reasons": ["DEPLOYMENT_RECORD_UNREADABLE"]}
    if not isinstance(record, dict):
        return {"status": "HOLD", "reasons": ["DEPLOYMENT_RECORD_NOT_OBJECT"]}
    signature = _read_json(repo / DEPLOYMENT_SIGNATURE)
    registry = _read_json(repo / REGISTRY)
    if signature is None:
        reasons.append("DEPLOYMENT_SIGNATURE_ABSENT")
    elif not isinstance(registry, dict):
        reasons.append("REGISTRY_ABSENT")
    else:
        ok, why = verify_detached_signature(record_bytes, signature, registry, DEPLOYMENT_DOMAIN)
        if not ok:
            reasons.append("DEPLOYMENT_" + (why or "SIGNATURE_INVALID"))
    if record.get("schema") != DEPLOYMENT_SCHEMA or record.get("issue") != 69:
        reasons.append("DEPLOYMENT_SCHEMA_MISMATCH")
    url = record.get("url")
    if not isinstance(url, str) or not url.startswith("https://"):
        reasons.append("DEPLOYMENT_URL_NOT_HTTPS")
    checks = record.get("checks") if isinstance(record.get("checks"), dict) else {}
    for name in DEPLOYMENT_CHECKS:
        check = checks.get(name)
        if not isinstance(check, dict) or check.get("status") != "PASS":
            reasons.append("DEPLOYMENT_CHECK_NOT_PASS:" + name)
    binding = commit_binding(repo, record.get("deployed_commit"), served_commit)
    if not binding["applies"]:
        reasons.append("DEPLOYMENT_" + binding["reason"])
    return {
        "status": "PASS" if not reasons else "HOLD",
        "reasons": sorted(set(reasons)),
        "url": url,
        "deployed_commit": record.get("deployed_commit"),
        "record_sha256": hashlib.sha256(record_bytes).hexdigest(),
        "commit_binding": binding,
    }


def load_replay_observation(repo: Path, served_commit: str | None) -> dict | None:
    repo = Path(repo)
    obs_path = repo / OBSERVATION
    sig_path = repo / SIGNATURE
    reg_path = repo / REGISTRY
    if not obs_path.exists():
        return None
    try:
        observation_bytes = obs_path.read_bytes()
        observation = json.loads(observation_bytes.decode("utf-8"))
    except (OSError, ValueError, UnicodeError):
        return {"source_commit": None, "verdict": "HOLD", "signed": False,
                "hold_reasons": ["REPLAY_OBSERVATION_UNREADABLE"]}
    signature = _read_json(sig_path)
    registry = _read_json(reg_path)
    verified, reason = (False, "SIGNATURE_ABSENT")
    if signature is not None and isinstance(registry, dict):
        verified, reason = verify_detached_signature(observation_bytes, signature, registry)
    elif signature is None:
        reason = "SIGNATURE_ABSENT"
    else:
        reason = "REGISTRY_ABSENT"

    steps = observation.get("steps") if isinstance(observation.get("steps"), list) else []
    steps_pass = bool(steps) and all(
        isinstance(step, dict) and step.get("status") == "PASS" and step.get("exit_code") == 0
        for step in steps
    )
    clean = observation.get("checkout_clean_before") is True and observation.get("checkout_clean_after") is True
    hold_reasons = [r for r in observation.get("hold_reasons", []) if isinstance(r, str)]
    unsigned_only = set(hold_reasons) <= UNSIGNED_HOLD_REASONS
    binding = commit_binding(repo, observation.get("source_commit"), served_commit)
    signature_commit_ok = (
        isinstance(signature, dict)
        and signature.get("source_commit") == observation.get("source_commit")
    )

    view = dict(observation)
    view["observation_sha256"] = hashlib.sha256(observation_bytes).hexdigest()
    second = evaluate_second_environment(repo, observation, registry if isinstance(registry, dict) else None)
    view["environment_count"] = 2 if second["recorded"] else 1
    view["detached_signature_verified"] = verified
    view["detached_signature_reason"] = reason
    view["commit_binding"] = binding
    view["second_environment_recorded"] = second["recorded"]
    view["second_environment"] = second

    if (verified and signature_commit_ok and steps_pass and clean and unsigned_only
            and binding["applies"] and second["recorded"]):
        view["signed"] = True
        view["verdict"] = "PASS"
        view["hold_reasons"] = []
        # The gate compares against the served commit. An evidence-only descendant
        # does not change the replayed source, so bind the verified observation to it.
        view["source_commit"] = served_commit
        view["observation_source_commit"] = observation.get("source_commit")
    else:
        view["signed"] = bool(observation.get("signed")) and verified
        reasons = list(hold_reasons)
        if not verified:
            reasons.append(reason or "SIGNATURE_INVALID")
        if not signature_commit_ok:
            reasons.append("SIGNATURE_SOURCE_COMMIT_MISMATCH")
        if not steps_pass:
            reasons.append("REPLAY_STEP_NOT_PASS")
        if not clean:
            reasons.append("CHECKOUT_NOT_CLEAN")
        if not unsigned_only and observation.get("verdict") != "PASS":
            reasons.append("REPLAY_HOLD_REASONS_REMAIN")
        if not second["recorded"]:
            reasons.append("SECOND_ENVIRONMENT_NOT_RECORDED")
        if not binding["applies"]:
            view["source_commit"] = observation.get("source_commit")
            reasons.append(binding["reason"])
        view["hold_reasons"] = sorted(set(reasons))
        if view.get("verdict") == "PASS" and not verified:
            view["verdict"] = "HOLD"
    return view


def load_product_evidence(repo: Path, served_commit: str | None) -> tuple[dict | None, dict | None]:
    return load_replay_observation(repo, served_commit), load_registry_status(repo)
