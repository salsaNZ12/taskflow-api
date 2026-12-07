import uuid

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.pagination import fetch_page
from app.core.security import hash_password, verify_password
from app.models import RefreshToken, User
from app.schemas.member import MemberCreate, MemberUpdate
from app.services import audit
from app.services.auth import normalize_email


class MemberNotFoundError(Exception):
    """No such user in the caller's organization."""


class EmailTakenError(Exception):
    """The email is already registered (emails are unique across the whole system)."""


class SelfChangeError(Exception):
    """Admins cannot change their own role or active status (avoids locking out the org)."""


class WrongPasswordError(Exception):
    """The current password is incorrect."""


async def _revoke_refresh_tokens(session: AsyncSession, user_id: uuid.UUID) -> None:
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=func.now())
    )


async def list_members(
    session: AsyncSession, organization_id: uuid.UUID, *, limit: int, cursor: str | None
) -> tuple[list[User], str | None]:
    stmt = select(User).where(User.organization_id == organization_id)
    return await fetch_page(
        session, stmt, User, User.created_at, User.id, limit=limit, cursor=cursor
    )


async def create_member(session: AsyncSession, actor: User, payload: MemberCreate) -> User:
    email = normalize_email(payload.email)
    if await session.scalar(select(User.id).where(User.email == email)):
        raise EmailTakenError
    user = User(
        organization_id=actor.organization_id,
        email=email,
        hashed_password=hash_password(payload.password),
        full_name=payload.full_name.strip(),
        role=payload.role,
    )
    session.add(user)
    try:
        await session.flush()
    except IntegrityError as exc:  # lost a race with a concurrent registration
        await session.rollback()
        raise EmailTakenError from exc
    audit.record(
        session,
        actor=actor,
        action="member.create",
        entity_type="user",
        entity_id=user.id,
        changes={"email": email, "role": user.role.value},
    )
    await session.commit()
    await session.refresh(user)
    return user


async def update_member(
    session: AsyncSession, actor: User, member_id: uuid.UUID, payload: MemberUpdate
) -> User:
    if member_id == actor.id:
        raise SelfChangeError
    user = await session.scalar(
        select(User).where(User.id == member_id, User.organization_id == actor.organization_id)
    )
    if user is None:
        raise MemberNotFoundError
    diff = audit.apply_changes(user, payload.model_dump(exclude_unset=True))
    if not diff:
        return user  # nothing changed: no write, no audit entry
    if "is_active" in diff and not user.is_active:
        await _revoke_refresh_tokens(session, user.id)  # a deactivated user cannot refresh
    audit.record(
        session,
        actor=actor,
        action="member.update",
        entity_type="user",
        entity_id=user.id,
        changes=diff,
    )
    await session.commit()
    await session.refresh(user)
    return user


async def change_password(
    session: AsyncSession, user: User, *, current_password: str, new_password: str
) -> None:
    if not verify_password(current_password, user.hashed_password):
        raise WrongPasswordError
    user.hashed_password = hash_password(new_password)
    await _revoke_refresh_tokens(session, user.id)  # other sessions must log in again
    audit.record(
        session,
        actor=user,
        action="user.password_change",
        entity_type="user",
        entity_id=user.id,
    )
    await session.commit()
