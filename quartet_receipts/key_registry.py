"""Production key registry contract for quartet receipts (issue #70).

This module validates custody and registry shape. It never generates, stores,
or transmits a production private key. A registry is PRODUCTION only when an
owner-provisioned public key is registered with a validity window and the
matching private key, if checked, lives outside the repository with mode 0600
and is not a symlink.

Registry schema: szl.quartet.key-registry.v1
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import stat
from datetime import datetime
from pathlib import Path

SCHEMA = "szl.quartet.key-registry.v1"
HEX64 = re.compile(r"^[0-9a-f]{64}$")
TIME = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$")
PURPOSES = ("production", "test-ephemeral")


def _time_ok(value) -> bool:
    if not isinstance(value, str) or not TIME.match(value):
        return False
    try:
        datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
        return True
    except ValueError:
        return False


def public_key_id(pem_b64: str) -> str:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    pub = serialization.load_pem_public_key(base64.b64decode(pem_b64, validate=True))
    if not isinstance(pub, Ed25519PublicKey):
        raise ValueError("KEY_NOT_ED25519")
    der = pub.public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    return hashlib.sha256(der).hexdigest()


def check_private_key_custody(path, repo_root) -> list[str]:
    """Return named custody failures for a private key file. Empty means custody OK."""
    reasons = []
    path = Path(path)
    repo_root = Path(repo_root).resolve()
    if path.is_symlink():
        return ["PRIVATE_KEY_IS_SYMLINK"]
    if not path.exists():
        return ["PRIVATE_KEY_ABSENT"]
    resolved = path.resolve()
    try:
        resolved.relative_to(repo_root)
        reasons.append("PRIVATE_KEY_INSIDE_REPOSITORY")
    except ValueError:
        pass
    st = os.stat(resolved)
    if not stat.S_ISREG(st.st_mode):
        reasons.append("PRIVATE_KEY_NOT_REGULAR_FILE")
    if stat.S_IMODE(st.st_mode) & 0o077:
        reasons.append("PRIVATE_KEY_PERMISSIONS_TOO_OPEN")
    if hasattr(os, "getuid") and st.st_uid != os.getuid():
        reasons.append("PRIVATE_KEY_NOT_OWNED_BY_CALLER")
    return reasons


def validate_registry(registry) -> dict:
    """Validate a registry document. Returns a machine-readable verdict."""
    reasons = []
    if not isinstance(registry, dict):
        return {"status": "INVALID", "reasons": ["REGISTRY_NOT_OBJECT"], "production_keys": 0}
    if registry.get("schema") != SCHEMA:
        reasons.append("REGISTRY_SCHEMA_MISMATCH")
    keys = registry.get("keys")
    if not isinstance(keys, list):
        return {"status": "INVALID", "reasons": sorted(set(reasons + ["REGISTRY_KEYS_NOT_LIST"])),
                "production_keys": 0}
    seen = set()
    production = 0
    for i, entry in enumerate(keys):
        tag = f"keys[{i}]"
        if not isinstance(entry, dict):
            reasons.append(f"{tag}:ENTRY_NOT_OBJECT")
            continue
        for forbidden in ("private_key", "private_key_pem", "secret"):
            if forbidden in entry:
                reasons.append(f"{tag}:PRIVATE_MATERIAL_IN_REGISTRY")
        kid = entry.get("key_id")
        if not isinstance(kid, str) or not HEX64.match(kid):
            reasons.append(f"{tag}:KEY_ID_MALFORMED")
        elif kid in seen:
            reasons.append(f"{tag}:DUPLICATE_KEY_ID")
        else:
            seen.add(kid)
        purpose = entry.get("purpose")
        if purpose not in PURPOSES:
            reasons.append(f"{tag}:PURPOSE_MISSING_OR_UNKNOWN")
        if not isinstance(entry.get("revoked"), bool):
            reasons.append(f"{tag}:REVOKED_NOT_BOOLEAN")
        vf, vt = entry.get("valid_from"), entry.get("valid_to")
        if not _time_ok(vf) or not _time_ok(vt):
            reasons.append(f"{tag}:VALIDITY_WINDOW_MALFORMED")
        elif vt <= vf:
            reasons.append(f"{tag}:VALIDITY_WINDOW_EMPTY")
        try:
            derived = public_key_id(entry.get("public_key_pem_b64", ""))
            if derived != kid:
                reasons.append(f"{tag}:KEY_ID_MISMATCH")
        except Exception:
            reasons.append(f"{tag}:PUBLIC_KEY_UNREADABLE")
        if purpose == "production" and entry.get("revoked") is False and not entry.get("owner"):
            reasons.append(f"{tag}:PRODUCTION_KEY_OWNER_ABSENT")
        if purpose == "production" and entry.get("revoked") is False:
            production += 1
    reasons = sorted(set(reasons))
    if reasons:
        status = "INVALID"
    elif production == 0:
        status = "NO_PRODUCTION_KEY"
    else:
        status = "PRODUCTION_KEY_REGISTERED"
    return {"schema": "szl.quartet.key-registry-verdict.v1", "status": status,
            "reasons": reasons if reasons else (["PRODUCTION_KEY_NOT_PROVISIONED"] if production == 0 else []),
            "production_keys": production, "entries": len(keys)}


def load_and_validate(path) -> dict:
    p = Path(path)
    if p.is_symlink():
        return {"status": "INVALID", "reasons": ["REGISTRY_IS_SYMLINK"], "production_keys": 0}
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"status": "NO_PRODUCTION_KEY", "reasons": ["REGISTRY_ABSENT"], "production_keys": 0}
    except (OSError, ValueError):
        return {"status": "INVALID", "reasons": ["REGISTRY_UNREADABLE"], "production_keys": 0}
    return validate_registry(doc)


def main(argv=None) -> int:
    import argparse
    ap = argparse.ArgumentParser(description="Validate a quartet public-key registry (issue #70).")
    ap.add_argument("registry")
    ap.add_argument("--private-key", default=None, help="optional custody check; key bytes are never printed")
    ap.add_argument("--repo", default=str(Path(__file__).resolve().parents[1]))
    args = ap.parse_args(argv)
    verdict = load_and_validate(args.registry)
    if args.private_key:
        custody = check_private_key_custody(args.private_key, args.repo)
        verdict["custody"] = custody or ["CUSTODY_OK"]
        if custody:
            verdict["status"] = "INVALID"
    print(json.dumps(verdict, indent=2, sort_keys=True))
    return 0 if verdict["status"] == "PRODUCTION_KEY_REGISTERED" else 2


if __name__ == "__main__":
    import sys
    sys.exit(main())
