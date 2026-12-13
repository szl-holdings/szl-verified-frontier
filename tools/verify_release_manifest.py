#!/usr/bin/env python3
"""Validate release-manifest identity and optional byte digest.

This is a structural and identity check, NOT cryptographic signature
verification. Verify the published cosign signature and certificate separately.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from datetime import datetime
from pathlib import Path

MAX_BYTES = 65536
FIELDS = {"schema", "repo", "tag", "head_sha", "generated_at_utc"}
SCHEMA = "szl.release-manifest/v1"


def unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    obj: dict[str, object] = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("duplicate JSON key")
        obj[key] = value
    return obj


def verify_manifest(
    data: bytes, *, repo: str, tag: str, head_sha: str,
    sha256: str | None = None,
) -> dict[str, object]:
    if not data or len(data) > MAX_BYTES:
        raise ValueError("manifest size outside bounds")
    if not re.fullmatch(r"[0-9a-f]{40}", head_sha):
        raise ValueError("expected source SHA must be a full lowercase Git SHA-1")
    digest = hashlib.sha256(data).hexdigest()
    if sha256 is not None:
        if not re.fullmatch(r"[0-9a-f]{64}", sha256) or digest != sha256:
            raise ValueError("manifest SHA-256 mismatch")
    try:
        manifest = json.loads(data.decode("utf-8"), object_pairs_hook=unique_object)
    except (UnicodeError, ValueError, RecursionError) as exc:
        raise ValueError("invalid manifest JSON") from exc
    if not isinstance(manifest, dict) or set(manifest) != FIELDS:
        raise ValueError("unexpected manifest fields")
    if any(not isinstance(value, str) for value in manifest.values()):
        raise ValueError("all manifest fields must be strings")
    if manifest["schema"] != SCHEMA:
        raise ValueError("unsupported manifest schema")
    if (manifest["repo"], manifest["tag"], manifest["head_sha"]) != (repo, tag, head_sha):
        raise ValueError("manifest release identity mismatch")
    stamp = manifest["generated_at_utc"]
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", stamp):
        raise ValueError("expected UTC timestamp")
    try:
        datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError as exc:
        raise ValueError("invalid UTC timestamp") from exc
    return {
        "schema": "szl.release-manifest-observation/v1",
        "status": "IDENTITY_VERIFIED",
        "repo": repo,
        "tag": tag,
        "head_sha": head_sha,
        "sha256": digest,
        "expected_digest_checked": sha256 is not None,
        "signature_verified": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--head-sha", required=True)
    parser.add_argument("--sha256")
    args = parser.parse_args()
    try:
        with args.manifest.open("rb") as handle:
            data = handle.read(MAX_BYTES + 1)
        result = verify_manifest(
            data, repo=args.repo, tag=args.tag, head_sha=args.head_sha,
            sha256=args.sha256,
        )
    except (OSError, ValueError) as exc:
        parser.exit(1, f"DENY: {exc}\n")
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
