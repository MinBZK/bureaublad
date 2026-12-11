"""Security regression tests for auth session storage.

These exercise the session fixation fix in ``app.core.session``: the auth
session identifier must be rotated on login, the pre-login Redis entry must be
removed, and entries must expire.
"""

import json
from typing import Any
from unittest.mock import AsyncMock, patch

from app.core import session
from app.core.config import settings
from app.models.user import AuthState, User
from starlette.requests import Request


def _request(session_data: dict[str, Any]) -> Request:
    return Request({"type": "http", "session": session_data})


def _auth_state(sub: str) -> AuthState:
    return AuthState(
        sub=sub,
        user=User(name=sub.title(), email=f"{sub}@example.test"),
        access_token=f"{sub}-access-token",
        refresh_token=f"{sub}-refresh-token",
        expires_at=9999999999,
    )


class TestSetAuthSessionRotation:
    """Tests for session id rotation in ``set_auth``."""

    async def test_rotates_planted_session_id_and_deletes_old_key(self, fake_redis: AsyncMock) -> None:
        """A pre-existing session_id must never be reused for the authenticated session."""
        request = _request({"session_id": "planted-session-id"})
        fake_redis.store["auth:planted-session-id"] = json.dumps(_auth_state("attacker").model_dump())

        with patch("app.core.session.get_redis_client", return_value=fake_redis):
            new_key = await session.set_auth(request, _auth_state("victim"))

        assert new_key != "planted-session-id"
        assert request.session["session_id"] == new_key
        assert "auth:planted-session-id" not in fake_redis.store
        assert set(fake_redis.store) == {f"auth:{new_key}"}
        assert json.loads(fake_redis.store[f"auth:{new_key}"])["sub"] == "victim"

    async def test_uses_fresh_id_on_every_login(self, fake_redis: AsyncMock) -> None:
        """Consecutive logins must not reuse the same session identifier."""
        with patch("app.core.session.get_redis_client", return_value=fake_redis):
            first_key = await session.set_auth(_request({}), _auth_state("first"))
            second_key = await session.set_auth(_request({}), _auth_state("second"))

        assert first_key != second_key

    async def test_sets_session_ttl(self, fake_redis: AsyncMock) -> None:
        """Persisted auth state must expire so stale sessions do not live forever."""
        with patch("app.core.session.get_redis_client", return_value=fake_redis):
            key = await session.set_auth(_request({}), _auth_state("victim"))

        assert fake_redis.ttls[f"auth:{key}"] == settings.SESSION_MAX_AGE

    async def test_keeps_session_id_when_rotation_disabled(self, fake_redis: AsyncMock) -> None:
        """Token refresh must update the existing session without rotating it."""
        request = _request({"session_id": "existing-session-id"})

        with patch("app.core.session.get_redis_client", return_value=fake_redis):
            key = await session.set_auth(request, _auth_state("victim"), rotate=False)

        assert key == "existing-session-id"
        assert request.session["session_id"] == "existing-session-id"
        assert f"auth:{key}" in fake_redis.store
        fake_redis.delete.assert_not_called()

    async def test_creates_session_id_when_rotation_disabled_and_missing(self, fake_redis: AsyncMock) -> None:
        """Disabled rotation must still create a session when none exists."""
        with patch("app.core.session.get_redis_client", return_value=fake_redis):
            key = await session.set_auth(_request({}), _auth_state("victim"), rotate=False)

        assert key
        assert set(fake_redis.store) == {f"auth:{key}"}


class TestGetAuthSessionCleanup:
    """Tests for stale session identifier cleanup in ``get_auth``."""

    async def test_discards_session_id_without_stored_auth(self, fake_redis: AsyncMock) -> None:
        """A session_id pointing at no Redis entry must be dropped from the session."""
        request = _request({"session_id": "no-such-session"})

        with patch("app.core.session.get_redis_client", return_value=fake_redis):
            auth = await session.get_auth(request)

        assert auth is None
        assert "session_id" not in request.session

    async def test_returns_stored_auth(self, fake_redis: AsyncMock) -> None:
        """A session_id backed by stored auth must still authenticate."""
        request = _request({"session_id": "known-session"})
        fake_redis.store["auth:known-session"] = json.dumps(_auth_state("victim").model_dump())

        with patch("app.core.session.get_redis_client", return_value=fake_redis):
            auth = await session.get_auth(request)

        assert auth is not None
        assert auth.sub == "victim"
        assert request.session["session_id"] == "known-session"
