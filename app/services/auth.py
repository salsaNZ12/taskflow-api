import re
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import (
    TokenError,
    burn_password_check,
    create_token,
    decode_token,
    hash_password,
    password_needs_rehash,
    verify_password,
)
from app.models import Organization, RefreshToken, Role, User
from app.schemas.auth import TokenPair


class RegistrationConflictError(Exception):
    """The email is already registered."""


class InvalidCredentialsError(Exception):
    """Wrong email/password or inactive account (deliberately indistinguishable)."""


class InvalidRefreshTokenError(Exception):
    """The refresh token is invalid, expired, revoked or was already used."""


def normalize_email(email: str) -> str:
    return email.strip().lower()


def slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:50]
    return slug or "org"


async def _unique_slug(session: AsyncSession, name: str) -> str:
    base = slugify(name)
    slug = base
    while await session.scalar(select(Organization.id).where(Organization.slug == slug)):
        slug = f"{base}-{secrets.token_hex(2)}"
    return slug


async def register(
    session: AsyncSession,
    *,
    organization_name: str,
    full_name: str,
    email: str,
    password: str,
) -> User:
    """Create a new organization together with its first user, who becomes admin."""
    email = normalize_email(email)
    if await session.scalar(select(User.id).where(User.email == email)):
        raise RegistrationConflictError

    org = Organization(
        name=organization_name.strip(), slug=await _unique_slug(session, organization_name)
    )
    session.add(org)
    await session.flush()
    user = User(
        organization_id=org.id,
        email=email,
        hashed_password=hash_password(password),
        full_name=full_name.strip(),
        role=Role.ADMIN,
    )
    session.add(user)
    try:
        await session.commit()
    except IntegrityError as exc:  # lost a race with a concurrent registration
        await session.rollback()
        raise RegistrationConflictError from exc
    return user


async def authenticate(session: AsyncSession, *, email: str, password: str) -> User:
    user = await session.scalar(select(User).where(User.email == normalize_email(email)))
    if user is None:
        burn_password_check(password)
        raise InvalidCredentialsError
    if not verify_password(password, user.hashed_password) or not user.is_active:
        raise InvalidCredentialsError
    if password_needs_rehash(user.hashed_password):
        user.hashed_password = hash_password(password)
        await session.commit()
    return user


async def issue_token_pair(session: AsyncSession, user: User) -> TokenPair:
    settings = get_settings()
    access_ttl = timedelta(minutes=settings.access_token_minutes)
    access, _, _ = create_token(
        subject=user.id,
        kind="access",
        expires_in=access_ttl,
        extra_claims={"org": str(user.organization_id), "role": user.role.value},
    )
    refresh, jti, expires_at = create_token(
        subject=user.id,
        kind="refresh",
        expires_in=timedelta(days=settings.refresh_token_days),
    )
    session.add(RefreshToken(id=jti, user_id=user.id, expires_at=expires_at))
    await session.commit()
    return TokenPair(
        access_token=access,
        refresh_token=refresh,
        expires_in=int(access_ttl.total_seconds()),
    )


async def _revoke_all_for_user(session: AsyncSession, user_id: uuid.UUID) -> None:
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )


async def rotate_refresh_token(session: AsyncSession, refresh_token: str) -> TokenPair:
    """Exchange a refresh token for a new pair; the old token can never be used again.

    Presenting a token that was already rotated means it leaked, so every session of that
    user is revoked and they must log in again.
    """
    try:
        claims = decode_token(refresh_token, "refresh")
    except TokenError as exc:
        raise InvalidRefreshTokenError from exc

    # Lock the user row until commit, so refreshes of one user run one at a time. Without it,
    # two simultaneous requests could both see the token as unused and both succeed.
    user = await session.get(User, claims.subject, with_for_update={"key_share": True})
    stored = await session.get(RefreshToken, claims.jti)  # read only after the lock
    if user is None or stored is None or stored.user_id != claims.subject:
        raise InvalidRefreshTokenError
    if stored.revoked_at is not None:
        await _revoke_all_for_user(session, stored.user_id)
        await session.commit()
        raise InvalidRefreshTokenError
    if stored.expires_at <= datetime.now(UTC):
        raise InvalidRefreshTokenError

    if not user.is_active:
        raise InvalidRefreshTokenError

    stored.revoked_at = datetime.now(UTC)
    return await issue_token_pair(session, user)


async def revoke_refresh_token(session: AsyncSession, refresh_token: str) -> None:
    """Log out: revoke the token. Silent for unknown or invalid tokens (idempotent)."""
    try:
        claims = decode_token(refresh_token, "refresh")
    except TokenError:
        return
    stored = await session.get(RefreshToken, claims.jti)
    if stored is not None and stored.revoked_at is None:
        stored.revoked_at = datetime.now(UTC)
        await session.commit()
