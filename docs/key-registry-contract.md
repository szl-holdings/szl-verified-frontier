# Production key registry contract (issue #70)

`quartet_receipts/key_registry.py` validates a public-key registry (`szl.quartet.key-registry.v1`) and optional private-key custody. It does not generate a production key.

    python -m quartet_receipts.key_registry REGISTRY.json [--private-key PATH]

Rules:

- The private key stays outside the repository, is a regular file, is not a symlink, and has no group or other permission bits (mode 0600).
- `key_id` is SHA-256 of the SPKI DER public key.
- Each entry declares `purpose` of `production` or `test-ephemeral`, a validity window, and a boolean `revoked` flag.
- Private key material inside the registry is rejected.
- Duplicate key ids, key-id mismatches, and empty validity windows are rejected.
- A registry with only ephemeral test keys is `NO_PRODUCTION_KEY`, not production.

## Owner action still required

No estate production Ed25519 key is provisioned by this repository change. The owner provisions it on an owner-controlled machine:

1. Generate the Ed25519 private key outside the repository and outside chat or agent transcripts.
2. Store it with mode 0600, not as a symlink, under owner control.
3. Publish only the public key into the registry, with `purpose: production`, owner, validity window, and `revoked: false`.
4. Sign one sample receipt with that key and verify it with `verifier/verify.py`.

Until that happens, issue #70 remains an owner action. Test receipts continue to use ephemeral keys.
