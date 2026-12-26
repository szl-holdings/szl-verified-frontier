---
title: SZL Quartet Product Plane
emoji: 🧾
colorFrom: gray
colorTo: blue
sdk: docker
app_port: 7860
pinned: false
license: apache-2.0
short_description: Read-only quartet read model (PASS/HOLD/UNKNOWN/NOT_READY)
---

# SZL Quartet product plane

Read-only deployment of `product/server.py` from
[szl-holdings/szl-verified-frontier](https://github.com/szl-holdings/szl-verified-frontier)
at the exact commit pinned in the Dockerfile (`SVF_REF`).

- `/` thin UI that renders only `/v1/read-model`
- `/healthz` liveness only
- `/readyz` 200 only when the read model overall status is PASS, else 503
- `/v1/read-model` versioned read model built from committed, signature-verified evidence
- `/v1/events` bounded event history

GET/HEAD only. No private key is present in this deployment, so the live read
model is unsigned (`signature: null`); gate statuses come from detached
Ed25519 signatures over committed evidence, verified against
`registry/quartet-key-registry.json`. The page never shows readiness beyond the
backend state.
