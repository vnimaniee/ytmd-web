import logging

from fastapi import APIRouter, Request, Response, HTTPException, status

from ..config import settings
from ..schemas import LoginRequest
from ..auth import (
    verify_credentials,
    create_token,
    set_auth_cookie,
    clear_auth_cookie,
    is_authenticated,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login")
def login(body: LoginRequest, response: Response):
    if not verify_credentials(body.username, body.password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    set_auth_cookie(response, create_token())
    logger.info(f"User '{body.username}' logged in")
    return {"username": body.username}


@router.post("/logout")
def logout(response: Response):
    clear_auth_cookie(response)
    return {"ok": True}


@router.get("/me")
def me(request: Request):
    if is_authenticated(request):
        return {"authenticated": True, "username": settings.app_username}
    return {"authenticated": False}
