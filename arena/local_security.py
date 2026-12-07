"""Keep a desktop-only HTTP service isolated from unrelated web origins."""

import json
import math
import os


class LocalOnlyMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = {k.decode("latin1").lower(): v.decode("latin1") for k, v in scope["headers"]}
        host = headers.get("host", "").lower()
        name = host.split(":", 1)[0]
        async def reject(status, detail):
            body = json.dumps({"detail": detail}).encode()
            await send({"type": "http.response.start", "status": status,
                        "headers": [(b"content-type", b"application/json"),
                                    (b"content-length", str(len(body)).encode())]})
            await send({"type": "http.response.body", "body": body})
        if os.environ.get("ARENA_MODE", "local") != "public" and name not in ("127.0.0.1", "localhost", "testserver"):
            return await reject(403, "This workstation accepts localhost requests only.")
        unsafe = scope["method"] in ("POST", "PUT", "PATCH", "DELETE")
        if unsafe:
            origin = headers.get("origin")
            if origin and origin not in (f"http://{host}", f"https://{host}"):
                return await reject(403, "Cross-origin changes to this local workstation are blocked.")
            if scope["method"] != "DELETE" and headers.get("content-type", "").split(";")[0] != "application/json":
                return await reject(415, "Send an application/json request.")
            chunks, size = [], 0
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    return
                size += len(message.get("body", b""))
                if size > 2_200_000:
                    return await reject(413, "Request exceeds the local 2.2 MB limit.")
                chunks.append(message.get("body", b""))
                if not message.get("more_body", False):
                    break
            def reject_constant(value):
                raise ValueError("Non-finite JSON number")
            def finite_float(value):
                parsed = float(value)
                if not math.isfinite(parsed):
                    raise ValueError("Non-finite JSON number")
                return parsed
            try:
                if size or scope["method"] != "DELETE":
                    json.loads(b"".join(chunks), parse_constant=reject_constant, parse_float=finite_float)
            except (ValueError, UnicodeError, RecursionError):
                return await reject(422, "Request must be valid JSON containing finite numbers.")
            sent = False
            async def replay():
                nonlocal sent
                if not sent:
                    sent = True
                    return {"type": "http.request", "body": b"".join(chunks), "more_body": False}
                return await receive()
            effective_receive = replay
        else:
            effective_receive = receive
        async def secure_send(message):
            if message["type"] == "http.response.start":
                response_headers = list(message.get("headers", []))
                response_headers.extend([
                    (b"x-content-type-options", b"nosniff"),
                    (b"x-frame-options", b"DENY"),
                    (b"referrer-policy", b"no-referrer"),
                    (b"cache-control", b"no-store"),
                    (b"content-security-policy", b"default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"),
                ])
                message = {**message, "headers": response_headers}
            await send(message)
        await self.app(scope, effective_receive, secure_send)
