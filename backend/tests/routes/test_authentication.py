from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.responses import RedirectResponse
from fastapi.testclient import TestClient


class TestAuthLogin:
    """Tests for /auth/login endpoint."""

    @patch("app.routes.authentication.oauth.oidc.authorize_redirect")
    def test_login_redirect_without_redirect_to(self, mock_redirect: MagicMock, client: TestClient) -> None:
        """Test login endpoint returns OAuth redirect without redirect_to parameter."""
        mock_redirect.return_value = RedirectResponse(url="https://auth.example.com/authorize")

        response = client.get("/api/v1/auth/login", follow_redirects=False)

        assert response.status_code == 307  # Temporary redirect
        mock_redirect.assert_called_once()

    @patch("app.routes.authentication.oauth.oidc.authorize_redirect")
    def test_login_redirect_with_valid_redirect_to(self, mock_redirect: MagicMock, client: TestClient) -> None:
        """Test login endpoint with valid redirect_to parameter."""
        mock_redirect.return_value = RedirectResponse(url="https://auth.example.com/authorize")

        response = client.get("/api/v1/auth/login?redirect_to=/dashboard", follow_redirects=False)

        assert response.status_code == 307
        mock_redirect.assert_called_once()

    def test_login_redirect_with_invalid_redirect_to(self, client: TestClient) -> None:
        """Test login endpoint rejects invalid redirect_to parameter."""
        response = client.get("/api/v1/auth/login?redirect_to=javascript:alert(1)", follow_redirects=False)

        assert response.status_code == 401  # CredentialError returns 401


class TestAuthCallback:
    """Tests for /auth/callback endpoint."""

    @patch("app.routes.authentication.oauth.oidc.authorize_access_token")
    def test_callback_failure(self, mock_authorize_access_token: AsyncMock, client: TestClient) -> None:
        """Test OAuth callback failure handling."""
        mock_authorize_access_token.side_effect = Exception("OAuth error")

        response = client.get("/api/v1/auth/callback?code=invalid&state=test-state", follow_redirects=False)

        assert response.status_code == 302
        assert "/?error=authentication_failed" in response.headers["location"]

    @patch("app.routes.authentication.oauth.oidc.authorize_access_token")
    @patch("app.routes.authentication.oauth.oidc.authorize_redirect")
    def test_silent_callback_failure_redirects_without_error(
        self, mock_redirect: MagicMock, mock_authorize_access_token: AsyncMock, fresh_client: TestClient
    ) -> None:
        """Test that a failed silent SSO callback redirects without an error parameter."""
        # Start a silent login to store the silent_auth flag and redirect_to in the session
        mock_redirect.return_value = RedirectResponse(url="https://auth.example.com/authorize")
        fresh_client.get("/api/v1/auth/login?silent=true&redirect_to=/dashboard", follow_redirects=False)

        mock_authorize_access_token.side_effect = Exception("login_required")

        response = fresh_client.get("/api/v1/auth/callback?code=invalid&state=test-state", follow_redirects=False)

        assert response.status_code == 302
        assert response.headers["location"] == "/dashboard"

        # The silent_auth flag is consumed: a subsequent failure uses the interactive error path
        response = fresh_client.get("/api/v1/auth/callback?code=invalid&state=test-state", follow_redirects=False)
        assert "/?error=authentication_failed" in response.headers["location"]

    @patch("app.core.session.get_redis_client")
    @patch("app.routes.authentication.oauth.oidc.authorize_access_token")
    def test_callback_rotates_preexisting_session_id(
        self,
        mock_authorize_access_token: AsyncMock,
        mock_get_redis_client: MagicMock,
        fresh_client: TestClient,
    ) -> None:
        """Test that OIDC login rotates any pre-existing session_id and deletes the prior Redis key."""
        from app.core.config import settings

        redis_store: dict[str, str] = {}
        fake_redis = AsyncMock()
        fake_redis.get.side_effect = lambda key: redis_store.get(key)

        async def _set(key: str, value: str, ex: int | None = None) -> None:
            assert ex == settings.SESSION_MAX_AGE
            redis_store[key] = value

        async def _delete(key: str) -> None:
            redis_store.pop(key, None)

        fake_redis.set.side_effect = _set
        fake_redis.delete.side_effect = _delete
        mock_get_redis_client.return_value = fake_redis

        first_token = {
            "access_token": "first-access-token",
            "expires_at": 9999999999,
            "userinfo": {
                "sub": "user-one",
                "aud": settings.OIDC_AUDIENCE,
                "azp": settings.OIDC_AUDIENCE,
                "name": "User One",
                "email": "one@example.test",
            },
        }
        mock_authorize_access_token.return_value = first_token
        resp1 = fresh_client.get("/api/v1/auth/callback?code=c1&state=s1", follow_redirects=False)
        assert resp1.status_code == 302
        assert len(redis_store) == 1
        first_key = next(iter(redis_store))

        second_token = {
            "access_token": "second-access-token",
            "expires_at": 9999999999,
            "userinfo": {
                "sub": "user-two",
                "aud": settings.OIDC_AUDIENCE,
                "azp": settings.OIDC_AUDIENCE,
                "name": "User Two",
                "email": "two@example.test",
            },
        }
        mock_authorize_access_token.return_value = second_token
        resp2 = fresh_client.get("/api/v1/auth/callback?code=c2&state=s2", follow_redirects=False)
        assert resp2.status_code == 302
        assert first_key not in redis_store
        assert len(redis_store) == 1
        second_key = next(iter(redis_store))
        assert second_key != first_key


class TestAuthProfile:
    """Tests for /auth/profile endpoint."""

    def test_profile_unauthenticated(self, fresh_client: TestClient) -> None:
        """Test profile endpoint when not authenticated."""
        response = fresh_client.get("/api/v1/auth/profile")

        assert response.status_code == 401  # CredentialError returns 401

    def test_profile_authenticated(self, authenticated_client: TestClient) -> None:
        """Test profile endpoint when authenticated."""
        response = authenticated_client.get("/api/v1/auth/profile")

        assert response.status_code == 200

        data = response.json()
        assert data["name"] == "Test User"
        assert data["email"] == "test@example.com"


class TestAuthLogout:
    """Tests for /auth/logout endpoint."""

    @patch("app.routes.authentication._build_logout_url")
    def test_logout_without_session(self, mock_build_url: MagicMock, client: TestClient) -> None:
        """Test logout when no session exists."""
        mock_build_url.return_value = "https://auth.example.com/logout"

        response = client.get("/api/v1/auth/logout", follow_redirects=False)

        assert response.status_code == 307  # Temporary redirect
        assert response.headers["location"] == "https://auth.example.com/logout"

    @patch("app.routes.authentication.oauth.oidc._get_oauth_client")
    @patch("app.routes.authentication._build_logout_url")
    @patch("app.core.config.settings.OIDC_REVOCATION_ENDPOINT", "https://auth.example.com/revoke")
    def test_logout_with_session_and_token_revocation(
        self, mock_build_url: MagicMock, mock_get_client: MagicMock, authenticated_client: TestClient
    ) -> None:
        """Test logout with session and successful token revocation."""
        mock_oauth_client = AsyncMock()
        mock_get_client.return_value.__aenter__.return_value = mock_oauth_client
        mock_build_url.return_value = "https://auth.example.com/logout"

        response = authenticated_client.get("/api/v1/auth/logout", follow_redirects=False)

        assert response.status_code == 307
        assert response.headers["location"] == "https://auth.example.com/logout"


class TestSafeRedirectValidation:
    """Tests for redirect URL validation."""

    @patch("app.routes.authentication.oauth.oidc.authorize_redirect")
    def test_valid_redirect_urls_accepted(self, mock_redirect: MagicMock, client: TestClient) -> None:
        """Test that valid redirect URLs are accepted."""
        mock_redirect.return_value = RedirectResponse(url="https://auth.example.com/authorize")

        valid_urls = ["/dashboard", "/api/v1/config", "/dashboard?tab=1"]

        for url in valid_urls:
            response = client.get(f"/api/v1/auth/login?redirect_to={url}", follow_redirects=False)
            assert response.status_code == 307, f"Valid URL {url} was rejected"

    def test_invalid_redirect_urls_rejected(self, client: TestClient) -> None:
        """Test that invalid redirect URLs are rejected."""
        # Mock the OAuth client to prevent configuration errors
        with patch("app.routes.authentication.oauth.oidc.authorize_redirect") as mock_oauth:
            mock_oauth.return_value = RedirectResponse(url="http://mocked-oauth-url")

            invalid_urls = [
                "javascript:alert(1)",
                "//evil.com/redirect",
                "/\\evil.com/redirect",
                "http://insecure.com",  # HTTP not allowed
                "https://example.com/callback",  # Arbitrary external HTTPS origin not allowed
            ]

            for url in invalid_urls:
                response = client.get(f"/api/v1/auth/login?redirect_to={url}", follow_redirects=False)
                assert response.status_code == 401, f"Invalid URL {url} was not rejected"
                # OAuth should not be called for invalid URLs
                mock_oauth.assert_not_called()

            # Silent login must also reject arbitrary external HTTPS redirect targets
            silent_resp = client.get(
                "/api/v1/auth/login?silent=true&redirect_to=https://external.example/landing",
                follow_redirects=False,
            )
            assert silent_resp.status_code == 401
            mock_oauth.assert_not_called()

            # Test empty string separately - currently treated as no redirect_to parameter
            response = client.get("/api/v1/auth/login?redirect_to=", follow_redirects=False)
            # Empty string is treated as falsy, so it uses default redirect behavior
            assert response.status_code == 307, "Empty redirect_to is treated as no redirect_to parameter"
            mock_oauth.assert_called_once()  # OAuth should be called for this case
