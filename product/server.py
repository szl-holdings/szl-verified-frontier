#!/usr/bin/env python3
"""Read-only typed API and thin UI for the quartet product plane (issue #69).

Endpoints (GET only; every other method is 405):
  /healthz          liveness, no evidence claim
  /readyz           200 only when the read model overall status is PASS, else 503
  /v1/read-model    the versioned read model (signed only with a registered production key)
  /v1/events        bounded event history (trace ids, route, status)
  /                 thin UI that renders only /v1/read-model

Controls: optional bearer auth (QUARTET_API_TOKEN), per-client rate limit,
bounded concurrency, trace id on every response, security headers.
"""
from __future__ import annotations

import argparse
import hmac
import json
import os
import sys
import threading
import time
import uuid
from collections import OrderedDict, deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from product.read_model import build_read_model, sign_read_model, source_identity  # noqa: E402
from product.evidence import load_deployment_record, load_product_evidence  # noqa: E402

UI_PATH = Path(__file__).resolve().parent / "static" / "index.html"
MAX_EVENTS = 500


class RateLimiter:
    def __init__(self, limit: int, window: float):
        self.limit = limit
        self.window = window
        self.hits: OrderedDict[str, deque] = OrderedDict()
        self.lock = threading.Lock()

    def allow(self, client: str, now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        with self.lock:
            q = self.hits.get(client)
            if q is None:
                q = deque()
                self.hits[client] = q
            while q and now - q[0] > self.window:
                q.popleft()
            self.hits.move_to_end(client)
            while len(self.hits) > 4096:
                self.hits.popitem(last=False)
            if len(q) >= self.limit:
                return False
            q.append(now)
            return True


class ProductState:
    def __init__(self, repo: Path, *, token: str | None = None, rate_limit: int = 120,
                 window: float = 60.0, max_inflight: int = 16,
                 signer=None, replay_observation: dict | None = None,
                 key_registry_status: dict | None = None,
                 deployment: dict | None = None,
                 load_committed_evidence: bool = True):
        self.repo = Path(repo)
        self.token = token
        self.limiter = RateLimiter(rate_limit, window)
        self.slots = threading.BoundedSemaphore(max_inflight)
        self.signer = signer  # (private_key, key_id) or None
        self.load_committed_evidence = load_committed_evidence
        self.replay_observation = replay_observation
        self.key_registry_status = key_registry_status
        self.deployment = deployment
        self.events: deque = deque(maxlen=MAX_EVENTS)
        self.events_lock = threading.Lock()

    def read_model(self) -> dict:
        replay_observation = self.replay_observation
        key_registry_status = self.key_registry_status
        deployment = self.deployment
        if self.load_committed_evidence and (replay_observation is None or key_registry_status is None
                                             or deployment is None):
            served = source_identity(self.repo)["commit"]
            loaded_obs, loaded_registry = load_product_evidence(self.repo, served)
            if replay_observation is None:
                replay_observation = loaded_obs
            if key_registry_status is None:
                key_registry_status = loaded_registry
            if deployment is None:
                deployment = load_deployment_record(self.repo, served)
        model = build_read_model(self.repo, replay_observation=replay_observation,
                                 key_registry_status=key_registry_status,
                                 deployment=deployment)
        if isinstance(replay_observation, dict):
            gate = next((g for g in model["gates"] if g["id"] == "clean_machine_replay"), None)
            if gate is not None:
                evidence = dict(gate.get("evidence") or {})
                evidence["detached_signature_verified"] = replay_observation.get("detached_signature_verified")
                evidence["detached_signature_reason"] = replay_observation.get("detached_signature_reason")
                evidence["commit_binding"] = replay_observation.get("commit_binding")
                evidence["observation_source_commit"] = replay_observation.get(
                    "observation_source_commit", replay_observation.get("source_commit"))
                evidence["second_environment_recorded"] = replay_observation.get("second_environment_recorded")
                evidence["second_environment"] = replay_observation.get("second_environment")
                gate["evidence"] = evidence
        if self.signer is not None:
            model = sign_read_model(model, *self.signer)
        return model

    def record(self, event: dict) -> None:
        with self.events_lock:
            self.events.append(event)


def make_handler(state: ProductState):
    class Handler(BaseHTTPRequestHandler):
        server_version = "szl-quartet-product/1"
        sys_version = ""

        def log_message(self, fmt, *args):
            pass

        def _send(self, code: int, body: bytes, ctype: str, trace: str, extra=None):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Trace-Id", trace)
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy",
                             "default-src 'none'; script-src 'self' 'unsafe-inline'; "
                             "style-src 'unsafe-inline'; connect-src 'self'; img-src 'self' data:")
            self.send_header("Referrer-Policy", "no-referrer")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def _json(self, code, obj, trace, extra=None):
            self._send(code, (json.dumps(obj, indent=2, sort_keys=True) + "\n").encode(),
                       "application/json; charset=utf-8", trace, extra)

        def _reject_method(self):
            trace = str(uuid.uuid4())
            self._json(405, {"error": "METHOD_NOT_ALLOWED", "trace_id": trace}, trace,
                       {"Allow": "GET, HEAD"})

        do_POST = do_PUT = do_DELETE = do_PATCH = _reject_method

        def do_HEAD(self):
            self.do_GET()

        def _authorized(self) -> bool:
            if not state.token:
                return True
            header = self.headers.get("Authorization", "")
            if not header.startswith("Bearer "):
                return False
            return hmac.compare_digest(header[7:].encode(), state.token.encode())

        def do_GET(self):
            trace = self.headers.get("X-Trace-Id") or str(uuid.uuid4())
            if len(trace) > 128 or not all(c.isalnum() or c in "-_." for c in trace):
                trace = str(uuid.uuid4())
            path = self.path.split("?", 1)[0]
            client = self.client_address[0]
            if not state.limiter.allow(client):
                self._json(429, {"error": "RATE_LIMITED", "trace_id": trace}, trace,
                           {"Retry-After": str(int(state.limiter.window))})
                return
            if not state.slots.acquire(blocking=False):
                self._json(503, {"error": "SERVER_BUSY", "trace_id": trace}, trace,
                           {"Retry-After": "1"})
                return
            code = 500
            try:
                code = self._route(path, trace)
            finally:
                state.slots.release()
                state.record({"trace_id": trace, "method": self.command, "path": path,
                              "status": code, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())})

        def _route(self, path, trace) -> int:
            if path == "/healthz":
                self._json(200, {"status": "ALIVE", "trace_id": trace,
                                 "note": "liveness only; readiness is /readyz"}, trace)
                return 200
            if path in ("/readyz", "/v1/read-model", "/v1/events") and not self._authorized():
                self._json(401, {"error": "UNAUTHORIZED", "trace_id": trace}, trace,
                           {"WWW-Authenticate": "Bearer"})
                return 401
            if path == "/readyz":
                model = state.read_model()
                ok = model["overall"]["status"] == "PASS"
                self._json(200 if ok else 503, {"ready": ok, "overall": model["overall"],
                                                "trace_id": trace}, trace)
                return 200 if ok else 503
            if path == "/v1/read-model":
                model = state.read_model()
                model["trace_id"] = trace
                self._json(200, model, trace)
                return 200
            if path == "/v1/events":
                with state.events_lock:
                    events = list(state.events)
                self._json(200, {"schema": "szl.quartet.product-events.v1",
                                 "bounded_to": MAX_EVENTS, "events": events,
                                 "trace_id": trace}, trace)
                return 200
            if path == "/favicon.ico":
                # No icon asset; answer explicitly so browsers do not log a 404.
                self._send(204, b"", "image/x-icon", trace)
                return 204
            if path in ("/", "/index.html"):
                try:
                    body = UI_PATH.read_bytes()
                except OSError:
                    self._json(500, {"error": "UI_MISSING", "trace_id": trace}, trace)
                    return 500
                self._send(200, body, "text/html; charset=utf-8", trace)
                return 200
            self._json(404, {"error": "NOT_FOUND", "trace_id": trace}, trace)
            return 404

    return Handler


def serve(repo: Path, host: str, port: int, token: str | None) -> ThreadingHTTPServer:
    state = ProductState(repo, token=token)
    httpd = ThreadingHTTPServer((host, port), make_handler(state))
    httpd.daemon_threads = True
    return httpd


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repo", default=str(ROOT))
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8769)
    args = ap.parse_args(argv)
    token = os.environ.get("QUARTET_API_TOKEN") or None
    httpd = serve(Path(args.repo), args.host, args.port, token)
    print(f"quartet product plane on http://{args.host}:{httpd.server_address[1]} "
          f"(auth {'on' if token else 'off: loopback development only'})", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
