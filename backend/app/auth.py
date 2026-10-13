"""Lightweight single-user auth: id/pw -> signed JWT in an httpOnly cookie.

Credentials come from env (APP_USERNAME / APP_PASSWORD_HASH, with APP_PASSWORD
as a legacy fallback when no hash is configured). This is deliberately minimal
— suitable for a home server behind HTTPS, not for public multi-user use.
"""
import hmac
import time
import logging

import jwt
from fastapi import HTTPException, Request, Response, status

from .config import settings
from .passwords import verify_password

logger = logging.getLogger(__name__)

COOKIE_NAME = "access_token"
ALGORITHM = "HS256"


def verify_credentials(username: str, password: str) -> bool:
    try:
        user_ok = hmac.compare_digest((username or "").encode("utf-8"), settings.app_username.encode("utf-8"))
        if settings.app_password_hash is not None:
            pass_ok = verify_password(password or "", settings.app_password_hash.get_secret_value())
        else:
            pass_ok = hmac.compare_digest((password or "").encode("utf-8"), settings.app_password.encode("utf-8"))
    except UnicodeError:
        return False
    return user_ok and pass_ok


def create_token() -> str:
    now = int(time.time())
    payload = {
        "sub": settings.app_username,
        "iat": now,
        "exp": now + settings.token_ttl_hours * 3600,
    }
    return jwt.encode(payload, settings.secret_key, algorithm=ALGORITHM)


def set_auth_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        max_age=settings.token_ttl_hours * 3600,
        path="/",
    )


def clear_auth_cookie(response: Response) -> None:
    response.delete_cookie(COOKIE_NAME, path="/")


def _decode(token: str) -> dict | None:
    try:
        return jwt.decode(token, settings.secret_key, algorithms=[ALGORITHM])
    except jwt.PyJWTError as e:
        logger.debug(f"JWT decode failed: {e}")
        return None


def is_authenticated(request: Request) -> bool:
    token = request.cookies.get(COOKIE_NAME)
    return bool(token and _decode(token))


def require_auth(request: Request) -> bool:
    """FastAPI dependency: 401 unless a valid auth cookie is present."""
    if not is_authenticated(request):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    return True
