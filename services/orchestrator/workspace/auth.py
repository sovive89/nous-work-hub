"""Cognito access token verification; no trust in client-supplied identity."""
import os
from functools import lru_cache
from uuid import UUID
import jwt
from fastapi import HTTPException

@lru_cache(maxsize=4)
def jwks(issuer):
    return jwt.PyJWKClient(issuer + "/.well-known/jwks.json", timeout=5)

def verify(token: str) -> str:
    issuer = os.environ.get("COGNITO_ISSUER", "").rstrip("/")
    client = os.environ.get("COGNITO_CLIENT_ID", "")
    if not issuer.startswith("https://") or not client:
        raise HTTPException(503, "Authentication not configured")
    try:
        key = jwks(issuer).get_signing_key_from_jwt(token)
        claims = jwt.decode(token, key.key, algorithms=["RS256"], issuer=issuer,
                            options={"verify_aud": False, "require": ["exp", "iss", "sub", "client_id", "token_use"]})
        if claims["token_use"] != "access" or claims["client_id"] != client:
            raise ValueError("Wrong token")
        return str(UUID(claims["sub"]))
    except (jwt.PyJWTError, ValueError, TypeError, KeyError):
        raise HTTPException(401, "Invalid session") from None
