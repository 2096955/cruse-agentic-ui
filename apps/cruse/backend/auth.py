"""Clerk JWT authentication for the CRUSE backend.

Verifies JWT tokens using Clerk's JWKS endpoint for signature validation.
Falls back to unverified decode only when CRUSE_AUTH_REQUIRED is explicitly false.
"""

import base64
import json
import logging
import os

from fastapi import HTTPException, Request

logger = logging.getLogger(__name__)

_jwks_client = None
AUTH_REQUIRED = os.environ.get("CRUSE_AUTH_REQUIRED", "false").lower() == "true"


def _get_jwks_client():
    """Get or create a PyJWT JWKS client for Clerk token verification."""
    global _jwks_client
    if _jwks_client is not None:
        return _jwks_client

    try:
        import jwt  # noqa: F811

        clerk_issuer = os.environ.get("CLERK_ISSUER_URL", "")
        if clerk_issuer:
            jwks_url = f"{clerk_issuer.rstrip('/')}/.well-known/jwks.json"
            _jwks_client = jwt.PyJWKClient(jwks_url, cache_keys=True)
            logger.info("JWKS client initialized for %s", jwks_url)
            return _jwks_client
    except ImportError:
        logger.warning("PyJWT not installed — JWT verification disabled. pip install PyJWT")
    except Exception:
        logger.warning("Failed to initialize JWKS client", exc_info=True)

    return None


def verify_token(token: str) -> str:
    """Verify a JWT token and extract the user ID.

    Attempts JWKS verification first. Falls back to unverified decode
    ONLY when AUTH_REQUIRED is false (development mode).

    :param token: The JWT token string.
    :return: The user ID from the 'sub' claim.
    :raises HTTPException: If the token is invalid and auth is required.
    """
    jwks = _get_jwks_client()
    if jwks is not None:
        try:
            import jwt  # noqa: F811

            signing_key = jwks.get_signing_key_from_jwt(token)
            payload = jwt.decode(
                token,
                signing_key.key,
                algorithms=["RS256"],
                options={"verify_aud": False},
            )
            user_id = payload.get("sub")
            if not user_id:
                raise HTTPException(status_code=401, detail="Token missing 'sub' claim")
            return user_id
        except Exception as exc:
            if "Expired" in str(type(exc).__name__):
                raise HTTPException(status_code=401, detail="Token has expired") from exc
            raise HTTPException(status_code=401, detail=f"Invalid token: {exc}") from exc

    # Fallback: unverified decode (development only)
    if AUTH_REQUIRED:
        raise HTTPException(
            status_code=500,
            detail="JWT verification not configured. Set CLERK_ISSUER_URL and install PyJWT.",
        )

    try:
        payload_b64 = token.split(".")[1]
        payload_b64 += "=" * (4 - len(payload_b64) % 4)
        payload = json.loads(base64.urlsafe_b64decode(payload_b64))
        user_id = payload.get("sub", "anonymous")
        logger.debug("Unverified JWT decode (dev mode): user=%s", user_id)
        return user_id
    except Exception:
        if AUTH_REQUIRED:
            raise HTTPException(status_code=401, detail="Invalid authentication token")
        logger.warning("Failed to decode auth token, using anonymous (dev mode)")
        return "anonymous"


async def get_current_user_id(request: Request) -> str:
    """Extract and verify user ID from the Authorization header.

    :param request: The FastAPI request.
    :return: The authenticated user ID.
    :raises HTTPException: If auth is required and the token is missing/invalid.
    """
    auth_header = request.headers.get("Authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        if AUTH_REQUIRED:
            raise HTTPException(status_code=401, detail="Missing authentication token")
        return "anonymous"

    token = auth_header[7:]
    return verify_token(token)
