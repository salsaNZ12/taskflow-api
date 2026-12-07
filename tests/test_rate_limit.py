"""Rate limiting on the authentication endpoints."""

from types import SimpleNamespace

import pytest
from httpx import AsyncClient

from app.core import rate_limit
from app.core.rate_limit import RateLimitSettings
from tests.conftest import requires_db


@pytest.fixture(autouse=True)
def clean_counters() -> None:
    rate_limit.reset()


def use_settings(monkeypatch: pytest.MonkeyPatch, **overrides: object) -> None:
    settings = RateLimitSettings(**overrides)  # type: ignore[arg-type]
    monkeypatch.setattr(rate_limit, "get_rate_limit_settings", lambda: settings)


async def bad_login(client: AsyncClient, headers: dict[str, str] | None = None) -> int:
    response = await client.post(
        "/auth/login", data={"username": "nobody@example.com", "password": "x"}, headers=headers
    )
    return response.status_code


# --- settings ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("environment", "enabled", "expected"),
    [
        ("local", None, False),
        ("test", None, False),
        ("staging", None, True),
        ("production", None, True),
        ("production", False, False),
        ("local", True, True),
    ],
)
def test_enabled_by_default_outside_local_environments(
    monkeypatch: pytest.MonkeyPatch, environment: str, enabled: bool | None, expected: bool
) -> None:
    monkeypatch.setenv("ENVIRONMENT", environment)
    monkeypatch.delenv("RATE_LIMIT_ENABLED", raising=False)
    if enabled is not None:
        monkeypatch.setenv("RATE_LIMIT_ENABLED", str(enabled).lower())
    assert RateLimitSettings().is_enabled is expected


def test_get_rate_limit_settings_is_cached() -> None:
    rate_limit.get_rate_limit_settings.cache_clear()
    assert rate_limit.get_rate_limit_settings() is rate_limit.get_rate_limit_settings()
    rate_limit.get_rate_limit_settings.cache_clear()


# --- behaviour --------------------------------------------------------------------------


@requires_db
async def test_disabled_locally_by_default(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_settings(monkeypatch, environment="local", auth_requests=2)
    assert [await bad_login(client) for _ in range(6)] == [401] * 6


@requires_db
async def test_blocks_after_the_limit_with_retry_after(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_settings(monkeypatch, enabled=True, auth_requests=3, window_seconds=60)

    assert [await bad_login(client) for _ in range(3)] == [401, 401, 401]
    blocked = await client.post(
        "/auth/login", data={"username": "nobody@example.com", "password": "x"}
    )

    assert blocked.status_code == 429
    assert 1 <= int(blocked.headers["retry-after"]) <= 60


@requires_db
async def test_limit_is_per_path(client: AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    use_settings(monkeypatch, enabled=True, auth_requests=2)
    assert [await bad_login(client) for _ in range(3)] == [401, 401, 429]

    other_path = await client.post("/auth/refresh", json={"refresh_token": "nope"})
    assert other_path.status_code == 401  # a different endpoint has its own counter


@requires_db
async def test_window_expires(client: AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    use_settings(monkeypatch, enabled=True, auth_requests=2, window_seconds=60)
    clock = {"now": 1000.0}
    monkeypatch.setattr(rate_limit, "time", SimpleNamespace(monotonic=lambda: clock["now"]))

    assert [await bad_login(client) for _ in range(3)] == [401, 401, 429]
    clock["now"] += 61
    assert await bad_login(client) == 401  # the old hits fell out of the window


@requires_db
async def test_trusted_proxy_uses_the_last_forwarded_address(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_settings(monkeypatch, enabled=True, auth_requests=2, trust_proxy=True)
    # The proxy appends the real client address last; anything before it is client-supplied.
    attacker = {"X-Forwarded-For": "6.6.6.6, 9.9.9.9"}
    assert [await bad_login(client, attacker) for _ in range(3)] == [401, 401, 429]

    # Faking a different leading address does not help...
    assert await bad_login(client, {"X-Forwarded-For": "1.2.3.4, 9.9.9.9"}) == 429
    # ...and a genuinely different client is unaffected.
    assert await bad_login(client, {"X-Forwarded-For": "1.2.3.4, 8.8.8.8"}) == 401


@requires_db
async def test_forwarded_header_is_ignored_without_trusted_proxy(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_settings(monkeypatch, enabled=True, auth_requests=2, trust_proxy=False)
    statuses = [await bad_login(client, {"X-Forwarded-For": f"10.0.0.{i}"}) for i in range(3)]
    assert statuses == [401, 401, 429]  # rotating the header does not evade the limit


@requires_db
async def test_password_change_endpoint_is_limited_too(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_settings(monkeypatch, enabled=True, auth_requests=2)
    body = {"current_password": "x", "new_password": "a-long-new-password"}
    statuses = [(await client.post("/users/me/password", json=body)).status_code for _ in range(3)]
    assert statuses == [401, 401, 429]


@requires_db
async def test_stale_counters_are_swept(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    use_settings(monkeypatch, enabled=True, auth_requests=5, window_seconds=60)
    clock = {"now": 1000.0}
    monkeypatch.setattr(rate_limit, "time", SimpleNamespace(monotonic=lambda: clock["now"]))
    monkeypatch.setattr(rate_limit, "_SWEEP_THRESHOLD", 1)

    await bad_login(client)
    await client.post("/auth/refresh", json={"refresh_token": "nope"})
    assert len(rate_limit._hits) == 2  # noqa: SLF001
    clock["now"] += 120
    await bad_login(client)  # triggers the sweep; the stale refresh counter disappears
    assert len(rate_limit._hits) == 1  # noqa: SLF001


async def test_unknown_client_address_falls_back_to_unknown() -> None:
    request = SimpleNamespace(client=None, headers={})
    assert rate_limit.client_ip(request, trust_proxy=False) == "unknown"  # type: ignore[arg-type]
    assert rate_limit.client_ip(request, trust_proxy=True) == "unknown"  # type: ignore[arg-type]
