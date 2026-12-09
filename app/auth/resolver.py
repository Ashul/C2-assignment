"""The one function that turns an API key into a team. Used by /ask and every MCP tool."""
import hmac
from dataclasses import dataclass

from app.auth.keystore import hash_key, load_keystore


class AuthError(Exception):
    """Missing, invalid or revoked API key."""


@dataclass(frozen=True)
class Principal:
    key_id: str
    team: str


def resolve_team(api_key: str | None) -> Principal:
    if not api_key or len(api_key) > 256:
        raise AuthError("unauthorized")
    digest = hash_key(api_key)
    match = None
    for rec in load_keystore():  # no early exit: constant work per call
        if hmac.compare_digest(rec["hash"], digest):
            match = rec
    if match is None or match["revoked"]:
        raise AuthError("unauthorized")
    return Principal(key_id=match["key_id"], team=match["team"])
