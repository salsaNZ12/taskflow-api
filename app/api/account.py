from fastapi import APIRouter, HTTPException, Response, status

from app.api.deps import CurrentUser, DbSession
from app.schemas.member import PasswordChange
from app.services import members as service

router = APIRouter(prefix="/users/me", tags=["users"])


@router.post("/password", status_code=status.HTTP_204_NO_CONTENT)
async def change_password(
    payload: PasswordChange, user: CurrentUser, session: DbSession
) -> Response:
    """Change your password. Your refresh tokens are revoked: other sessions must log in again."""
    try:
        await service.change_password(
            session,
            user,
            current_password=payload.current_password,
            new_password=payload.new_password,
        )
    except service.WrongPasswordError as exc:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect"
        ) from exc
    return Response(status_code=status.HTTP_204_NO_CONTENT)
