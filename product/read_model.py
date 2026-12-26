"""Versioned quartet read model (szl.quartet.read-model.v1).

Built only from committed repository state plus explicitly supplied, verified
observations. Fail-closed rules:

  * A status is one of PASS, HOLD, UNKNOWN, NOT_READY. Anything else is UNKNOWN.
  * The overall status is PASS only if every gate is PASS. Missing evidence is
    never PASS.
  * A replay observation can inform the replay gate only when it names the exact
    source commit being served. A stale observation is reported STALE and ignored.
  * The read model is signed only when the caller supplies a key that the key
    registry contract accepts as a production key. Otherwise the signature block
    is null and signature_status says why. No signature is ever fabricated.
"""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import json
import re
import subprocess
from pathlib import Path

SCHEMA = "szl.quartet.read-model.v1"
DOMAIN = SCHEMA.encode("ascii")
STATUSES = ("PASS", "HOLD", "UNKNOWN", "NOT_READY")
HEX40 = re.compile(r"^[0-9a-f]{40}$")


def canonical_bytes(obj) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False).encode("utf-8")


def signed_message(model: dict) -> bytes:
    payload = dict(model)
    sig = payload.get("signature")
    if isinstance(sig, dict):
        payload["signature"] = {k: v for k, v in sig.items() if k != "value"}
    return DOMAIN + b"\x00" + canonical_bytes(payload)


def sha256_file(path: Path) -> str | None:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError:
        return None


def _git(repo: Path, *args: str) -> str | None:
    try:
        out = subprocess.run(["git", "-C", str(repo), *args], capture_output=True,
                             text=True, timeout=20)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() if out.returncode == 0 else None


def source_identity(repo: Path) -> dict:
    commit = _git(repo, "rev-parse", "HEAD")
    dirty_out = _git(repo, "status", "--porcelain")
    return {
        "repo": "szl-holdings/szl-verified-frontier",
        "commit": commit if commit and HEX40.match(commit) else None,
        "dirty": None if dirty_out is None else bool(dirty_out),
    }


def _norm(value) -> str:
    if isinstance(value, str):
        token = value.strip().split()[0] if value.strip() else ""
        if token in STATUSES:
            return token
        if token == "PARTIAL":
            return "HOLD"
    return "UNKNOWN"


def read_manifest_planes(repo: Path) -> dict:
    """Read the planes block of quartet/manifest.yaml without a YAML dependency."""
    path = repo / "quartet" / "manifest.yaml"
    planes = {}
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return {"_error": "MANIFEST_UNREADABLE"}
    inside = False
    for line in lines:
        if line.startswith("planes:"):
            inside = True
            continue
        if inside:
            if line and not line.startswith(" "):
                break
            m = re.match(r"^\s+([a-z_]+):\s*([A-Z_]+)", line)
            if m:
                planes[m.group(1)] = _norm(m.group(2))
    if not planes:
        planes["_error"] = "MANIFEST_PLANES_ABSENT"
    return planes


def read_binding(repo: Path) -> dict:
    path = repo / "docs" / "quartet-hf-binding.json"
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"status": "UNKNOWN", "reasons": ["BINDING_UNREADABLE"], "sha256": None}
    return {
        "status": _norm(doc.get("status")),
        "reasons": [r for r in doc.get("reasons", []) if isinstance(r, str)],
        "bound_commit": (doc.get("github") or {}).get("commit"),
        "sha256": sha256_file(path),
    }


def _gate(gate_id, issue, status, reasons, evidence=None):
    return {
        "id": gate_id,
        "issue": issue,
        "status": _norm(status),
        "reasons": list(reasons),
        "evidence": evidence,
    }


def replay_gate(source_commit, observation: dict | None) -> dict:
    if observation is None:
        return _gate("clean_machine_replay", 67, "HOLD", ["REPLAY_OBSERVATION_NOT_SUPPLIED"])
    obs_commit = observation.get("source_commit")
    if not source_commit or obs_commit != source_commit:
        return _gate("clean_machine_replay", 67, "HOLD", ["REPLAY_OBSERVATION_STALE"],
                     {"observation_commit": obs_commit, "served_commit": source_commit})
    verdict = observation.get("verdict")
    reasons = [r for r in observation.get("hold_reasons", []) if isinstance(r, str)]
    # An unsigned replay observation can never be PASS.
    if verdict == "PASS" and observation.get("signed") is True:
        status = "PASS"
    elif verdict in ("HOLD", "FAIL"):
        status = "HOLD" if verdict == "HOLD" else "HOLD"
        if verdict == "FAIL":
            reasons = ["REPLAY_FAILED"] + reasons
    else:
        status = "HOLD"
        reasons = ["REPLAY_UNSIGNED_OR_INCOMPLETE"] + reasons
    return _gate("clean_machine_replay", 67, status, reasons,
                 {"observation_sha256": observation.get("observation_sha256"),
                  "environments": observation.get("environment_count")})


def build_read_model(repo: Path, *, replay_observation: dict | None = None,
                     key_registry_status: dict | None = None,
                     deployment: dict | None = None,
                     now: dt.datetime | None = None) -> dict:
    repo = Path(repo)
    now = now or dt.datetime.now(dt.timezone.utc)
    source = source_identity(repo)
    planes = read_manifest_planes(repo)
    binding = read_binding(repo)

    gates = [replay_gate(source["commit"], replay_observation)]

    if not (repo / "product" / "server.py").is_file():
        gates.append(_gate("product_plane", 69, "NOT_READY", ["PRODUCT_PLANE_ABSENT"]))
    elif isinstance(deployment, dict) and deployment.get("status") == "PASS":
        gates.append(_gate("product_plane", 69, "PASS", [],
                           {"url": deployment.get("url"),
                            "deployed_commit": deployment.get("deployed_commit"),
                            "record_sha256": deployment.get("record_sha256")}))
    else:
        reasons = ["PRODUCT_PLANE_IMPLEMENTED_NOT_DEPLOYED_READINESS_FOLLOWS_SIGNED_BACKEND_STATE"]
        if isinstance(deployment, dict):
            reasons += [r for r in deployment.get("reasons", []) if isinstance(r, str)]
        gates.append(_gate("product_plane", 69, "HOLD", reasons))

    if key_registry_status is None:
        kr = {"status": "NOT_READY", "reasons": ["PRODUCTION_KEY_REGISTRY_NOT_SUPPLIED"]}
    else:
        kr = key_registry_status
    gates.append(_gate("production_signing_key", 70,
                       "PASS" if kr.get("status") == "PRODUCTION_KEY_REGISTERED" else "NOT_READY",
                       kr.get("reasons", [])))

    study = repo / "research" / "prov" / "w3c-prov-dm-study.json"
    if study.is_file():
        try:
            sdoc = json.loads(study.read_text(encoding="utf-8"))
            sstatus = "PASS" if sdoc.get("study_status") == "READ" else "HOLD"
            sreasons = [] if sstatus == "PASS" else ["PROV_STUDY_NOT_READ"]
        except ValueError:
            sstatus, sreasons = "UNKNOWN", ["PROV_STUDY_UNREADABLE"]
    else:
        sstatus, sreasons = "NOT_READY", ["PROV_STUDY_ABSENT"]
    gates.append(_gate("w3c_prov_dm_study", 71, sstatus, sreasons,
                       {"sha256": sha256_file(study)} if study.is_file() else None))

    gates.append(_gate("hf_binding", None, binding["status"], binding["reasons"],
                       {"sha256": binding["sha256"], "bound_commit": binding.get("bound_commit")}))

    if source["commit"] is None:
        overall, overall_reasons = "UNKNOWN", ["SOURCE_COMMIT_UNREADABLE"]
    elif source["dirty"]:
        overall, overall_reasons = "HOLD", ["SOURCE_DIRTY"]
    elif all(g["status"] == "PASS" for g in gates):
        overall, overall_reasons = "PASS", []
    else:
        overall = "HOLD"
        overall_reasons = [f"{g['id']}:{g['status']}" for g in gates if g["status"] != "PASS"]

    model = {
        "schema": SCHEMA,
        "version": 1,
        "generated_at": now.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": source,
        "overall": {"status": overall, "reasons": overall_reasons},
        "planes": {k: v for k, v in planes.items()},
        "gates": gates,
        "roles": [
            {"role": "Navigator", "action": "construct dependency DAG"},
            {"role": "Builder", "action": "produce artifact"},
            {"role": "Referee", "action": "independent verification"},
            {"role": "Witness", "action": "pin hashes and receipt"},
        ],
        "replay_commands": [
            "git clone https://github.com/szl-holdings/szl-verified-frontier && cd szl-verified-frontier",
            "git checkout " + (source["commit"] or "<exact-commit>"),
            "python scripts/quartet_clean_replay.py run --repo . --out <new-dir> --label <environment-label>",
        ],
        "signature": None,
        "signature_status": "UNSIGNED_PRODUCTION_KEY_NOT_PROVISIONED",
        "limitations": [
            "The read model reports repository state; it is not a promotion decision.",
            "PASS is shown only when the underlying evidence is PASS.",
        ],
    }
    return model


def sign_read_model(model: dict, private_key, key_id: str) -> dict:
    out = dict(model)
    out["signature"] = {"algorithm": "Ed25519", "key_id": key_id}
    out["signature_status"] = "SIGNED"
    raw = private_key.sign(signed_message(out))
    out["signature"] = {"algorithm": "Ed25519", "key_id": key_id,
                       "value": base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")}
    return out


def verify_read_model(model: dict, registry: dict) -> tuple[bool, str | None]:
    """Verify a signed read model against a registry of public keys."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

    if model.get("schema") != SCHEMA:
        return False, "READ_MODEL_SCHEMA_MISMATCH"
    sig = model.get("signature")
    if not isinstance(sig, dict) or not sig.get("value"):
        return False, "READ_MODEL_UNSIGNED"
    if sig.get("algorithm") != "Ed25519":
        return False, "SIGNATURE_ALGORITHM_UNSUPPORTED"
    entry = next((k for k in registry.get("keys", []) if k.get("key_id") == sig.get("key_id")), None)
    if entry is None:
        return False, "KEY_NOT_IN_REGISTRY"
    if entry.get("revoked"):
        return False, "KEY_REVOKED"
    try:
        pub = serialization.load_pem_public_key(base64.b64decode(entry["public_key_pem_b64"]))
        if not isinstance(pub, Ed25519PublicKey):
            return False, "KEY_NOT_ED25519"
        der = pub.public_bytes(serialization.Encoding.DER,
                               serialization.PublicFormat.SubjectPublicKeyInfo)
        if hashlib.sha256(der).hexdigest() != sig.get("key_id"):
            return False, "KEY_ID_MISMATCH"
        value = sig["value"]
        pub.verify(base64.urlsafe_b64decode(value + "=" * (-len(value) % 4)), signed_message(model))
    except Exception:
        return False, "SIGNATURE_INVALID"
    return True, None
