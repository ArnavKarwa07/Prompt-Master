"""
Clerk Authentication Module
JWT validation and user extraction for Clerk auth.
"""
import asyncio
from functools import lru_cache
import logging
from typing import Optional
import uuid

from fastapi import HTTPException, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from jwt import PyJWKClient
from jwt.exceptions import PyJWKClientConnectionError, PyJWKClientError
from pydantic import BaseModel

from app.core.config import get_settings

logger = logging.getLogger(__name__)

security = HTTPBearer(auto_error=False)


class ClerkUser(BaseModel):
    """Represents an authenticated Clerk user."""

    id: str
    email: Optional[str] = None
    first_name: Optional[str] = None
    last_name: Optional[str] = None


def clerk_user_id_to_uuid(clerk_user_id: str) -> str:
    """Deterministically map a Clerk user ID string to a UUIDv5 for database keys."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"clerk:{clerk_user_id}"))


@lru_cache()
def _get_jwk_client(jwks_url: str) -> PyJWKClient:
    """Get cached JWK client for a specific Clerk JWKS URL."""
    return PyJWKClient(jwks_url, timeout=10)


def get_jwk_client() -> PyJWKClient:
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
    credentials: Optional[HTTPAuthorizationCredentials] = Security(security),
) -> Optional[ClerkUser]:
    """FastAPI dependency returning the authenticated user, or None in guest mode."""
    if not credentials or not credentials.credentials:
        return None

    try:
        claims = await verify_clerk_token(credentials.credentials)
        return ClerkUser(
            id=claims["sub"],
            email=claims.get("email"),
            first_name=claims.get("first_name"),
            last_name=claims.get("last_name"),
        )
    except HTTPException:
        return None
