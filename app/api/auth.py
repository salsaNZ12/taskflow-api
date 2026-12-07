from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.security import OAuth2PasswordRequestForm

from app.api.deps import DbSession
from app.schemas.auth import RefreshRequest, RegisterRequest, TokenPair, UserOut
from app.services import auth as auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", status_code=status.HTTP_201_CREATED, response_model=UserOut)
async def register(payload: RegisterRequest, session: DbSession) -> UserOut:
    """Create an organization and its first (admin) user."""
    try:
        user = await auth_service.register(
            session,
            organization_name=payload.organization_name,
            full_name=payload.full_name,
            email=payload.email,
            password=payload.password,
        )
    except auth_service.RegistrationConflictError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, detail="Email is already registered") from exc
    return UserOut.model_validate(user)


@router.post("/login", response_model=TokenPair)
async def login(
    form: Annotated[OAuth2PasswordRequestForm, Depends()], session: DbSession
) -> TokenPair:
    """OAuth2 password flow. Send the email in the ``username`` field."""
    try:
        user = await auth_service.authenticate(session, email=form.username, password=form.password)
    except auth_service.InvalidCredentialsError as exc:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc
    return await auth_service.issue_token_pair(session, user)


@router.post("/refresh", response_model=TokenPair)
async def refresh(payload: RefreshRequest, session: DbSession) -> TokenPair:
    """Rotate a refresh token. The previous refresh token stops working."""
    try:
        return await auth_service.rotate_refresh_token(session, payload.refresh_token)
    except auth_service.InvalidRefreshTokenError as exc:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            detail="Invalid refresh token",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(payload: RefreshRequest, session: DbSession) -> Response:
    await auth_service.revoke_refresh_token(session, payload.refresh_token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
