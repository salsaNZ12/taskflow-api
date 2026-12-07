import uuid
from datetime import timedelta

import jwt
import pytest
from pydantic import ValidationError

from app.core.config import INSECURE_DEFAULT_SECRET, Settings, get_settings
from app.core.security import (
    TokenError,
    create_token,
    decode_token,
    hash_password,
    password_needs_rehash,
    verify_password,
)


def test_password_hash_roundtrip() -> None:
    hashed = hash_password("a-long-enough-password")
    assert hashed != "a-long-enough-password"
    assert hashed.startswith("$argon2")
    assert verify_password("a-long-enough-password", hashed)


def test_wrong_password_is_rejected() -> None:
    hashed = hash_password("a-long-enough-password")
    assert not verify_password("another-password", hashed)


def test_garbage_hash_is_rejected_not_raised() -> None:
    assert not verify_password("whatever", "not-a-real-hash")


def test_fresh_hash_does_not_need_rehash() -> None:
    assert not password_needs_rehash(hash_password("a-long-enough-password"))


def test_access_token_roundtrip() -> None:
    user_id = uuid.uuid4()
    token, jti, _ = create_token(subject=user_id, kind="access", expires_in=timedelta(minutes=5))
    claims = decode_token(token, "access")
    assert claims.subject == user_id
    assert claims.jti == jti
    assert claims.token_type == "access"


def test_expired_token_is_rejected() -> None:
    token, _, _ = create_token(
        subject=uuid.uuid4(), kind="access", expires_in=timedelta(seconds=-5)
    )
    with pytest.raises(TokenError):
        decode_token(token, "access")


def test_token_of_wrong_type_is_rejected() -> None:
    token, _, _ = create_token(
        subject=uuid.uuid4(), kind="refresh", expires_in=timedelta(minutes=5)
    )
    with pytest.raises(TokenError):
        decode_token(token, "access")


def test_tampered_token_is_rejected() -> None:
    token, _, _ = create_token(subject=uuid.uuid4(), kind="access", expires_in=timedelta(minutes=5))
    with pytest.raises(TokenError):
        decode_token(token[:-3] + "abc", "access")


def test_token_signed_with_other_secret_is_rejected() -> None:
    forged = jwt.encode(
        {"sub": str(uuid.uuid4()), "jti": str(uuid.uuid4()), "type": "access"},
        "x" * 40,
        algorithm="HS256",
    )
    with pytest.raises(TokenError):
        decode_token(forged, "access")


def test_garbage_token_is_rejected() -> None:
    with pytest.raises(TokenError):
        decode_token("not.a.jwt", "access")


def test_weak_secret_is_refused_in_production() -> None:
    with pytest.raises(ValidationError):
        Settings(environment="production", jwt_secret=INSECURE_DEFAULT_SECRET)
    with pytest.raises(ValidationError):
        Settings(environment="production", jwt_secret="too-short")


def test_strong_secret_is_accepted_in_production() -> None:
    settings = Settings(environment="production", jwt_secret="s" * 40)
    assert settings.environment == "production"


def test_local_environment_allows_default_secret() -> None:
    assert get_settings().jwt_secret == INSECURE_DEFAULT_SECRET
