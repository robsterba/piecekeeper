from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.db import get_session
from app.modules.auth import service
from app.modules.auth.deps import get_jwt_strategy, get_user_manager
from app.modules.auth.manager import UserManager
from app.modules.auth.schemas import LoginRequest, RefreshRequest, TokenPair

router = APIRouter(tags=["auth"])


@router.post("/login", response_model=TokenPair, summary="Login with email and password")
async def login(
    body: LoginRequest,
    user_manager: UserManager = Depends(get_user_manager),
    session: AsyncSession = Depends(get_session),
) -> TokenPair:
    credentials = OAuth2PasswordRequestForm(username=body.email, password=body.password)
    user = await user_manager.authenticate(credentials)
    if user is None or not user.is_active:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    access_token = await get_jwt_strategy().write_token(user)
    refresh_token = await service.issue_refresh_token(session, user)
    return TokenPair(
        access_token=access_token,
        refresh_token=refresh_token,
        expires_in=get_settings().access_token_ttl_seconds,
    )


@router.post(
    "/refresh",
    response_model=TokenPair,
    summary="Rotate a refresh token and get a fresh access token",
)
async def refresh(
    body: RefreshRequest,
    session: AsyncSession = Depends(get_session),
) -> TokenPair:
    try:
        new_refresh, user = await service.rotate_refresh_token(session, body.refresh_token)
    except service.InvalidRefreshToken as exc:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc
    access_token = await get_jwt_strategy().write_token(user)
    return TokenPair(
        access_token=access_token,
        refresh_token=new_refresh,
        expires_in=get_settings().access_token_ttl_seconds,
    )


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Revoke a refresh token (access tokens expire on their own)",
)
async def logout(
    body: RefreshRequest,
    session: AsyncSession = Depends(get_session),
) -> None:
    await service.revoke_refresh_token(session, body.refresh_token)
    return None
