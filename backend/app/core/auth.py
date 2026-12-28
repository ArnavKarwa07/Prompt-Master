"""
Clerk Authentication Module
JWT validation and user extraction for Clerk auth.
"""
import asyncio
import base64
from functools import lru_cache
import json
import logging
import threading
import time
from typing import Optional
import uuid

from fastapi import HTTPException, Request, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from jwt import PyJWKClient
from jwt.exceptions import PyJWKClientConnectionError, PyJWKClientError
from pydantic import BaseModel

from app.core.config import get_settings

logger = logging.getLogger(__name__)

security = HTTPBearer(auto_error=False)
_JWKS_REFRESH_COOLDOWN_SECONDS = 30.0


class ClerkUser(BaseModel):
    """Represents an authenticated Clerk user."""

    id: str
    email: Optional[str] = None
    first_name: Optional[str] = None
    last_name: Optional[str] = None


def clerk_user_id_to_uuid(clerk_user_id: str) -> str:
    """Deterministically map a Clerk user ID string to a UUIDv5 for database keys."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"clerk:{clerk_user_id}"))


def _extract_jwt_kid(token: str) -> str:
    """Validate basic JWT structure (3 base64url segments + JSON header with kid)."""
    parts = token.split(".")
    if len(parts) != 3 or not all(parts):
        raise PyJWKClientError("Malformed JWT structure")

    header_b64 = parts[0]
    padding = "=" * (-len(header_b64) % 4)
    try:
        raw_header = base64.urlsafe_b64decode((header_b64 + padding).encode("ascii"))
        header = json.loads(raw_header.decode("utf-8"))
    except Exception as exc:
        raise PyJWKClientError("Malformed JWT header") from exc

    if not isinstance(header, dict):
        raise PyJWKClientError("JWT header must be a JSON object")

    kid = header.get("kid")
    if not isinstance(kid, str) or not kid.strip():
        raise PyJWKClientError("JWT header missing valid kid")
    return kid.strip()


class _CooldownJWKClient:
    """Wraps PyJWKClient with header pre-validation and JWKS refresh cooldown."""

    def __init__(
        self,
        jwks_url: str,
        timeout: int = 10,
        refresh_cooldown_seconds: float = _JWKS_REFRESH_COOLDOWN_SECONDS,
    ):
        self._client = PyJWKClient(jwks_url, timeout=timeout)
        self._refresh_cooldown_seconds = refresh_cooldown_seconds
        self._lock = threading.Lock()
        self._known_kids: set[str] = set()
        self._last_refresh_at: float = 0.0

    def get_signing_key_from_jwt(self, token: str):
        kid = _extract_jwt_kid(token)
        with self._lock:
            now = time.monotonic()
            if (
                kid not in self._known_kids
                and self._last_refresh_at > 0.0
                and (now - self._last_refresh_at) < self._refresh_cooldown_seconds
            ):
                raise PyJWKClientError(
                    "Signing key not found (JWKS refresh cooldown active)"
                )

            if kid not in self._known_kids:
                self._last_refresh_at = now

        signing_key = self._client.get_signing_key_from_jwt(token)
        with self._lock:
            self._known_kids.add(kid)
        return signing_key


@lru_cache()
def _get_jwk_client(jwks_url: str) -> _CooldownJWKClient:
    """Get cached JWK client for a specific Clerk JWKS URL."""
    return _CooldownJWKClient(jwks_url, timeout=10)


def get_jwk_client() -> _CooldownJWKClient:
    """Get cached JWK client for Clerk, validating configuration first."""
    settings = get_settings()
    if not settings.is_clerk_configured:
        raise HTTPException(
            status_code=503,
            detail="Sign-in is currently unavailable on this server.",
        )
    return _get_jwk_client(settings.clerk_jwks_url)  # type: ignore[arg-type]


async def verify_clerk_token(token: str) -> dict:
    """Verify a Clerk JWT token and return validated claims."""
    settings = get_settings()
    try:
        jwk_client = get_jwk_client()
        signing_key = await asyncio.to_thread(jwk_client.get_signing_key_from_jwt, token)

        decode_options = {"verify_aud": False}
        decode_kwargs: dict = {
            "algorithms": ["RS256"],
            "options": decode_options,
        }
        if settings.clerk_issuer:
            decode_kwargs["issuer"] = settings.clerk_issuer

        claims = jwt.decode(token, signing_key.key, **decode_kwargs)
        sub = claims.get("sub")
        if not sub or not isinstance(sub, str):
            raise HTTPException(status_code=401, detail="Invalid authentication token")
        authorized_parties = settings.clerk_authorized_parties_list
        if authorized_parties:
            azp = claims.get("azp")
            if not isinstance(azp, str) or azp not in authorized_parties:
                logger.debug("Clerk token azp rejected")
                raise HTTPException(status_code=401, detail="Invalid authentication token")
        return claims
    except HTTPException:
        raise
    except jwt.ExpiredSignatureError:
        logger.debug("Clerk token expired")
        raise HTTPException(status_code=401, detail="Token has expired")
    except PyJWKClientConnectionError as e:
        logger.error("Failed to reach Clerk JWKS endpoint: %s", type(e).__name__)
        raise HTTPException(
            status_code=503,
            detail="Authentication verification service is temporarily unavailable",
        )
    except (PyJWKClientError, jwt.InvalidTokenError) as e:
        logger.debug("Invalid Clerk token: %s", type(e).__name__)
        raise HTTPException(status_code=401, detail="Invalid authentication token")


async def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Security(security),
) -> ClerkUser:
    """FastAPI dependency requiring an authenticated Clerk user (raises 401 otherwise)."""
    if not credentials or not credentials.credentials:
        raise HTTPException(status_code=401, detail="Authentication required")

    claims = await verify_clerk_token(credentials.credentials)

    return ClerkUser(
        id=claims["sub"],
        email=claims.get("email"),
        first_name=claims.get("first_name"),
        last_name=claims.get("last_name"),
    )


async def get_optional_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Security(security),
) -> Optional[ClerkUser]:
    """Return the authenticated user, None in guest mode (no header), or raise on bad auth."""
    auth_header = request.headers.get("authorization")
    if auth_header is None or not auth_header.strip():
        return None

    if not credentials or not credentials.credentials:
        raise HTTPException(status_code=401, detail="Invalid authentication header")

    claims = await verify_clerk_token(credentials.credentials)
    return ClerkUser(
        id=claims["sub"],
        email=claims.get("email"),
        first_name=claims.get("first_name"),
        last_name=claims.get("last_name"),
    )
