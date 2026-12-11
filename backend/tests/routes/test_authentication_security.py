"""Security regression tests for the OIDC authentication routes.

Covers the open redirect fix in ``app.routes.authentication`` (only relative
paths or the configured portal origin may be redirected to) and the session
fixation fix at the HTTP level (a planted session id must not become the
victim's authenticated session).
"""

import json
from base64 import b64decode, b64encode
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from app.core.config import settings
from app.main import app
from app.models.user import AuthState, User
from app.routes.authentication import _is_safe_redirect
from fastapi.testclient import TestClient
from httpx import Response
from itsdangerous import TimestampSigner

SESSION_COOKIE = "bureaublad_session"


def _sign_session(data: dict[str, Any]) -> str:
    payload = b64encode(json.dumps(data).encode("utf-8"))
    return TimestampSigner(str(settings.SECRET_KEY)).sign(payload).decode("utf-8")


def _read_session(client: TestClient) -> dict[str, Any]:
    raw = client.cookies.get(SESSION_COOKIE)
    assert raw is not None, "expected a signed session cookie"
    payload = TimestampSigner(str(settings.SECRET_KEY)).unsign(raw.encode("utf-8"), max_age=settings.SESSION_MAX_AGE)
    return json.loads(b64decode(payload))


def _call_with_session(client: TestClient, url: str, data: dict[str, Any]) -> Response:
    """Send a request carrying a forged signed session cookie.

    The cookie is supplied as an explicit header instead of through the cookie
    jar so a planted value cannot leak into subsequent requests.
    """
    headers = {"Cookie": f"{SESSION_COOKIE}={_sign_session(data)}"}
    return client.get(url, headers=headers, follow_redirects=False)


def _token_response(sub: str, email: str) -> dict[str, Any]:
    return {
        "access_token": f"{sub}-access-token",
        "expires_at": 9999999999,
        "userinfo": {
            "sub": sub,
            "aud": settings.OIDC_AUDIENCE,
            "azp": settings.OIDC_AUDIENCE,
            "name": sub.title(),
            "email": email,
        },
    }


class TestIsSafeRedirect:
    """Unit tests for ``_is_safe_redirect``."""

    @pytest.mark.parametrize("url", ["/", "/dashboard", "/dashboard?tab=1", "/api/v1/config#section"])
    def test_allows_relative_paths(self, url: str) -> None:
        assert _is_safe_redirect(url) is True

    @pytest.mark.parametrize(
        "url",
        [
            "",
            "dashboard",
            "//evil.example/landing",
            "/\\evil.example/landing",
            "/\t/evil.example",
            "/\r\nSet-Cookie: pwned=1",
            "http://evil.example/landing",
            "https://evil.example/landing",
            "javascript:alert(1)",
            "data:text/html,<script>alert(1)</script>",
        ],
    )
    def test_rejects_external_and_malformed_targets(self, url: str) -> None:
        assert _is_safe_redirect(url) is False

    @pytest.mark.parametrize(
        ("url", "expected"),
        [
            ("https://portal.example.com/dashboard", True),
            ("https://PORTAL.example.com/dashboard", True),
            ("https://portal.example.com:8443/dashboard", False),
            ("https://portal.example.com.evil.example/dashboard", False),
            ("https://evil.example/portal.example.com/dashboard", False),
            ("https://portal.example.com@evil.example/dashboard", False),
            ("http://portal.example.com/dashboard", False),
        ],
    )
    def test_absolute_targets_must_match_configured_origin(self, url: str, expected: bool) -> None:
        with patch.object(settings, "OIDC_POST_LOGIN_REDIRECT_URI", "https://portal.example.com/callback"):
            assert _is_safe_redirect(url) is expected


class TestCallbackRedirectHardening:
    """The callback must re-validate any stored ``redirect_to`` before redirecting."""

    @pytest.mark.parametrize(
        "tampered_target",
        ["https://evil.example/landing", "//evil.example/landing", "/\\evil.example/landing", "javascript:alert(1)"],
    )
    @patch("app.core.session.get_redis_client")
    @patch("app.routes.authentication.oauth.oidc.authorize_access_token")
    def test_success_callback_ignores_tampered_redirect(
        self,
        mock_authorize_access_token: AsyncMock,
        mock_get_redis_client: MagicMock,
        fake_redis: AsyncMock,
        fresh_client: TestClient,
        tampered_target: str,
    ) -> None:
        mock_get_redis_client.return_value = fake_redis
        mock_authorize_access_token.return_value = _token_response("victim", "victim@example.test")
        response = _call_with_session(
            fresh_client, "/api/v1/auth/callback?code=c&state=s", {"redirect_to": tampered_target}
        )

        assert response.status_code == 302
        assert response.headers["location"] == "/"

    @patch("app.core.session.get_redis_client")
    @patch("app.routes.authentication.oauth.oidc.authorize_access_token")
    def test_silent_failure_ignores_tampered_redirect(
        self,
        mock_authorize_access_token: AsyncMock,
        mock_get_redis_client: MagicMock,
        fake_redis: AsyncMock,
        fresh_client: TestClient,
    ) -> None:
        mock_get_redis_client.return_value = fake_redis
        mock_authorize_access_token.side_effect = Exception("login_required")
        response = _call_with_session(
            fresh_client,
            "/api/v1/auth/callback?code=c&state=s",
            {"silent_auth": True, "redirect_to": "https://evil.example/landing"},
        )

        assert response.status_code == 302
        assert response.headers["location"] == "/"

    @patch("app.core.session.get_redis_client")
    @patch("app.routes.authentication.oauth.oidc.authorize_access_token")
    def test_interactive_failure_never_reflects_tampered_redirect(
        self,
        mock_authorize_access_token: AsyncMock,
        mock_get_redis_client: MagicMock,
        fake_redis: AsyncMock,
        fresh_client: TestClient,
    ) -> None:
        mock_get_redis_client.return_value = fake_redis
        mock_authorize_access_token.side_effect = Exception("invalid_grant")
        response = _call_with_session(
            fresh_client, "/api/v1/auth/callback?code=c&state=s", {"redirect_to": "https://evil.example/landing"}
        )

        assert response.status_code == 302
        assert "evil.example" not in response.headers["location"]

    @patch("app.core.session.get_redis_client")
    @patch("app.routes.authentication.oauth.oidc.authorize_access_token")
    def test_success_callback_keeps_safe_relative_redirect(
        self,
        mock_authorize_access_token: AsyncMock,
        mock_get_redis_client: MagicMock,
        fake_redis: AsyncMock,
        fresh_client: TestClient,
    ) -> None:
        mock_get_redis_client.return_value = fake_redis
        mock_authorize_access_token.return_value = _token_response("victim", "victim@example.test")
        response = _call_with_session(
            fresh_client, "/api/v1/auth/callback?code=c&state=s", {"redirect_to": "/dashboard?tab=1"}
        )

        assert response.status_code == 302
        assert response.headers["location"] == "/dashboard?tab=1"


class TestSessionFixation:
    """End-to-end tests that a planted session id cannot hijack the login."""

    @patch("app.core.session.get_redis_client")
    @patch("app.routes.authentication.oauth.oidc.authorize_access_token")
    def test_login_rotates_planted_session_id(
        self,
        mock_authorize_access_token: AsyncMock,
        mock_get_redis_client: MagicMock,
        fake_redis: AsyncMock,
        fresh_client: TestClient,
    ) -> None:
        # Attacker knows a pre-login session id and pre-seeds it with their own auth state.
        fake_redis.store["auth:planted-session-id"] = json.dumps(
            AuthState(
                sub="attacker",
                user=User(name="Attacker", email="attacker@evil.test"),
                access_token="attacker-access-token",
            ).model_dump()
        )
        mock_get_redis_client.return_value = fake_redis
        mock_authorize_access_token.return_value = _token_response("victim", "victim@example.test")
        response = _call_with_session(
            fresh_client, "/api/v1/auth/callback?code=c&state=s", {"session_id": "planted-session-id"}
        )

        assert response.status_code == 302
        assert "auth:planted-session-id" not in fake_redis.store
        assert len(fake_redis.store) == 1
        rotated_key = next(iter(fake_redis.store)).removeprefix("auth:")
        assert rotated_key != "planted-session-id"
        assert json.loads(fake_redis.store[f"auth:{rotated_key}"])["sub"] == "victim"
        assert fake_redis.ttls[f"auth:{rotated_key}"] == settings.SESSION_MAX_AGE

        # The victim's browser session now references the rotated id.
        assert _read_session(fresh_client)["session_id"] == rotated_key

        # The victim is authenticated as themselves, not as the planted user.
        profile = fresh_client.get("/api/v1/auth/profile")
        assert profile.status_code == 200
        assert profile.json()["email"] == "victim@example.test"

        # Anyone still holding the planted id cannot ride the victim's session.
        with TestClient(app) as attacker_client:
            hijack = _call_with_session(attacker_client, "/api/v1/auth/profile", {"session_id": "planted-session-id"})
        assert hijack.status_code == 401

    @patch("app.core.session.get_redis_client")
    @patch("app.routes.authentication.oauth.oidc.authorize_access_token")
    def test_planted_id_does_not_grant_attacker_identity_to_victim(
        self,
        mock_authorize_access_token: AsyncMock,
        mock_get_redis_client: MagicMock,
        fake_redis: AsyncMock,
        fresh_client: TestClient,
    ) -> None:
        """The victim must not inherit auth state that already existed under the planted id."""
        fake_redis.store["auth:planted-session-id"] = json.dumps(
            AuthState(
                sub="attacker",
                user=User(name="Attacker", email="attacker@evil.test"),
                access_token="attacker-access-token",
            ).model_dump()
        )
        mock_get_redis_client.return_value = fake_redis
        mock_authorize_access_token.return_value = _token_response("victim", "victim@example.test")
        _call_with_session(fresh_client, "/api/v1/auth/callback?code=c&state=s", {"session_id": "planted-session-id"})
        profile = fresh_client.get("/api/v1/auth/profile")

        assert profile.status_code == 200
        assert profile.json()["email"] == "victim@example.test"
        assert profile.json()["name"] == "Victim"

    def test_dangling_session_id_is_discarded(self, fresh_client: TestClient) -> None:
        """A session id with no stored auth must not authenticate and must be dropped."""
        with patch("app.core.session.get_redis_client") as mock_get_redis_client:
            fake = AsyncMock()
            fake.store = {}
            fake.get.side_effect = lambda key: fake.store.get(key)
            mock_get_redis_client.return_value = fake

            response = _call_with_session(fresh_client, "/api/v1/auth/profile", {"session_id": "no-such-session"})

        assert response.status_code == 401
        assert f"{SESSION_COOKIE}=null" in response.headers["set-cookie"]
