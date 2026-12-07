from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import TokenError, decode_token
from app.db.session import get_session
from app.models import Role, User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")

DbSession = Annotated[AsyncSession, Depends(get_session)]


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )


async def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)], session: DbSession
) -> User:
    try:
        claims = decode_token(token, "access")
    except TokenError as exc:
        raise _unauthorized() from exc
    user = await session.get(User, claims.subject)
    if user is None or not user.is_active:
        raise _unauthorized()
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require_roles(*allowed: Role) -> Callable[[User], Awaitable[User]]:
    """Dependency factory: only users whose role is in ``allowed`` get through (else 403).

    The role is read from the database on every request, so a demotion takes effect
    immediately instead of when the access token expires.
    """

    async def checker(user: CurrentUser) -> User:
        if user.role not in allowed:
            raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Insufficient permissions")
        return user

    return checker


# RBAC matrix (see ADR-0005): viewer reads, member also edits tasks, admin manages everything.
AnyRoleUser = CurrentUser
TaskWriter = Annotated[User, Depends(require_roles(Role.ADMIN, Role.MEMBER))]
AdminUser = Annotated[User, Depends(require_roles(Role.ADMIN))]
