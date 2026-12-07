import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.config import get_settings

TokenType = Literal["access", "refresh"]
ISSUER = "taskflow-api"

_hasher = PasswordHasher()
# Verified against when an email is unknown, so login takes the same time either way
# and cannot be used to discover which emails are registered.
_DUMMY_HASH = _hasher.hash("timing-attack-mitigation")


class TokenError(Exception):
    """The token is malformed, expired, tampered with or of the wrong type."""


@dataclass(frozen=True)
class TokenClaims:
    subject: uuid.UUID
    token_type: TokenType
    jti: uuid.UUID
    expires_at: datetime


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    try:
        return _hasher.verify(hashed, password)
    except (VerificationError, InvalidHashError):
        return False


def password_needs_rehash(hashed: str) -> bool:
    return _hasher.check_needs_rehash(hashed)


def burn_password_check(password: str) -> None:
    """Spend the same effort as a real password check (used for unknown users)."""
    verify_password(password, _DUMMY_HASH)


def create_token(
    *,
    subject: uuid.UUID,
    kind: TokenType,
    expires_in: timedelta,
    jti: uuid.UUID | None = None,
    extra_claims: dict[str, str] | None = None,
) -> tuple[str, uuid.UUID, datetime]:
    """Return ``(encoded_token, jti, expires_at)``."""
    settings = get_settings()
    now = datetime.now(UTC)
    expires_at = now + expires_in
    token_id = jti or uuid.uuid4()
    payload: dict[str, object] = {
        "iss": ISSUER,
        "sub": str(subject),
        "jti": str(token_id),
        "type": kind,
        "iat": now,
        "exp": expires_at,
        **(extra_claims or {}),
    }
    encoded = jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)
    return encoded, token_id, expires_at


def decode_token(token: str, expected_type: TokenType) -> TokenClaims:
    settings = get_settings()
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
            issuer=ISSUER,
            options={"require": ["exp", "iat", "sub", "jti", "type"]},
        )
        if payload["type"] != expected_type:
            msg = "wrong token type"
            raise TokenError(msg)
        return TokenClaims(
            subject=uuid.UUID(payload["sub"]),
            token_type=expected_type,
            jti=uuid.UUID(payload["jti"]),
            expires_at=datetime.fromtimestamp(payload["exp"], tz=UTC),
        )
    except (jwt.PyJWTError, ValueError, KeyError) as exc:
        raise TokenError(str(exc)) from exc
