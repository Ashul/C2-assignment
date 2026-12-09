"""Auth glue: FastAPI dependency and an ASGI middleware that guards the MCP HTTP app."""
import json

from fastapi import Header, HTTPException

from app import audit
from app.auth.resolver import AuthError, Principal, resolve_team

HEADER = "x-api-key"


def require_principal(x_api_key: str | None = Header(default=None)) -> Principal:
    try:
        return resolve_team(x_api_key)
    except AuthError:
        audit.log_event("none", "none", "ask", "", "unauthorized")
        raise HTTPException(status_code=401, detail="Unauthorized")


class ApiKeyMiddleware:
    """Returns HTTP 401 before MCP handling when the key is missing, invalid or revoked."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and scope["path"] != "/healthz":
            headers = {k.decode().lower(): v.decode() for k, v in scope["headers"]}
            try:
                resolve_team(headers.get(HEADER))
            except AuthError:
                audit.log_event("none", "none", "mcp_http", "", "unauthorized")
                body = json.dumps({"detail": "Unauthorized"}).encode()
                await send({"type": "http.response.start", "status": 401,
                            "headers": [(b"content-type", b"application/json"),
                                        (b"content-length", str(len(body)).encode())]})
                await send({"type": "http.response.body", "body": body})
                return
        await self.app(scope, receive, send)
