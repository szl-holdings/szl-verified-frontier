# Quartet product plane (issue #69)

The product plane is a read-only Python backend plus a thin UI.

    python product/server.py --host 127.0.0.1 --port 8769

- `GET /healthz` is liveness only.
- `GET /readyz` returns 200 only when the read model overall status is PASS. While any gate is HOLD, UNKNOWN, or NOT_READY it returns 503.
- `GET /v1/read-model` returns `szl.quartet.read-model.v1`.
- `GET /v1/events` returns a bounded event history with trace ids.
- `GET /` serves the thin UI, which renders only `/v1/read-model` and shows PASS, HOLD, UNKNOWN, and NOT_READY as distinct labels.

If `QUARTET_API_TOKEN` is set, the read-model, readiness, and event endpoints require `Authorization: Bearer`.

The read model is unsigned until an owner-provisioned production key exists (issue #70). Tests sign with ephemeral keys only. An unsigned model is never presented as signed. Deployment is not performed by this change.
