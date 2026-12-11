import logging
from typing import Any
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse
from starlette.datastructures import URL

from app.core import session
from app.core.authentication import get_current_user
from app.core.config import settings
from app.core.oauth import oauth
from app.core.translate import _
from app.exceptions import CredentialError
from app.models.user import AuthState, User

logger = logging.getLogger(__name__)


router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/login")
async def login(request: Request, redirect_to: str | None = None, silent: bool = False) -> RedirectResponse:
    """
    Initiate OAuth 2.0 Authorization Code Flow with PKCE.

    Authlib automatically handles:
    - CSRF protection via 'state' parameter (generated and validated)
    - PKCE code_verifier/code_challenge generation and storage

    Args:
        request: FastAPI request object
        redirect_to: Optional redirect URL after successful login
        silent: If True, uses prompt=none for silent SSO (fails if user not logged in to Keycloak)
    """
    if redirect_to:
        # Validate redirect_to to prevent open redirect vulnerability
        if not _is_safe_redirect(redirect_to):
            raise CredentialError(_("Invalid redirect URL"))
        request.session["redirect_to"] = redirect_to
    else:
        request.session["redirect_to"] = settings.OIDC_POST_LOGIN_REDIRECT_URI

    redirect_uri = request.url_for("callback")

    # Add prompt=none for silent authentication (Keycloak SSO check)
    extra_params = {"prompt": "none"} if silent else {}
    if silent:
        # Mark this attempt so a failed callback can be told apart from an
        # interactive login failure (a missing IdP session is expected).
        request.session["silent_auth"] = True
    else:
        request.session.pop("silent_auth", None)

    return await oauth.oidc.authorize_redirect(request, redirect_uri, **extra_params)  # type: ignore[reportUnknownMemberType, reportUnknownVariableType]


@router.get("/callback")
async def callback(request: Request) -> RedirectResponse:
    """Handle the OAuth 2.0 callback and complete the authorization code flow."""
    try:
        token: dict[str, Any] = await oauth.oidc.authorize_access_token(request)  # type: ignore[reportUnknownMemberType]
        auth = AuthState.from_token(token, name_claim=settings.OIDC_NAME_CLAIM, email_claim=settings.OIDC_EMAIL_CLAIM)  # type: ignore[reportUnknownArgumentType]
        await session.set_auth(request, auth)  # type: ignore[reportUnknownArgumentType]

        redirect_to = request.session.pop("redirect_to", "/")
        if not isinstance(redirect_to, str) or not _is_safe_redirect(redirect_to):
            redirect_to = "/"
        request.session.pop("silent_auth", None)
        logger.info(f"User {auth.sub} authenticated successfully")  # type: ignore[reportUnknownMemberType]
        return RedirectResponse(url=redirect_to, status_code=302)

    except Exception:
        logger.exception("OAuth callback failed")
        # Clear any partial session state
        was_silent = request.session.pop("silent_auth", False)
        redirect_to = request.session.pop("redirect_to", "/")
        if not isinstance(redirect_to, str) or not _is_safe_redirect(redirect_to):
            redirect_to = "/"
        if was_silent:
            # A silent SSO failure is expected when the user has no IdP
            # session; redirect without an error so the welcome page shows
            # normally and offers a manual login.
            return RedirectResponse(url=redirect_to, status_code=302)
        # Redirect to login with error parameter instead of raising exception
        error_message = "authentication_failed"
        return RedirectResponse(url=f"/?error={error_message}", status_code=302)


@router.get("/profile", dependencies=[Depends(get_current_user)])
async def profile(request: Request) -> User:
    """Get current user profile from session."""
    auth = await session.get_auth(request)
    if not auth:
        raise CredentialError(_("Not authenticated"))
    return auth.user


@router.get("/logout")
async def logout(request: Request) -> RedirectResponse:
    """Clear session and perform RP-initiated logout with token revocation."""
    auth = await session.get_auth(request)

    # Revoke refresh token before clearing session (best effort, RFC 7009)
    if auth and auth.refresh_token and settings.OIDC_REVOCATION_ENDPOINT:
        try:
            # Get OAuth2 client and call revoke_token
            # Note: revoke_token() is not declared async but returns a coroutine
            # because AsyncOAuth2Client._http_post() returns self.post() without await
            async with oauth.oidc._get_oauth_client() as client:  # type: ignore[reportUnknownMemberType, reportUnknownVariableType]
                await client.revoke_token(  # type: ignore[reportUnknownMemberType]
                    url=settings.OIDC_REVOCATION_ENDPOINT,
                    token=auth.refresh_token,
                    token_type_hint="refresh_token",  # noqa: S106
                )
            logger.info(f"Revoked refresh token for user {auth.sub}")  # type: ignore[reportUnknownMemberType]
        except Exception:
            logger.warning("Token revocation failed during logout", exc_info=True)

    await session.clear_auth(request)
    return RedirectResponse(_build_logout_url())


def _is_safe_redirect(url: str) -> bool:
    """Validate that redirect URL is a safe relative path or matches the configured portal origin."""
    if not url or "\\" in url or any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in url):
        return False

    parsed = urlsplit(url)
    if not parsed.scheme and not parsed.netloc:
        return parsed.path.startswith("/") and not parsed.path.startswith("//")

    configured = urlsplit(settings.OIDC_POST_LOGIN_REDIRECT_URI)
    return bool(
        configured.scheme == "https"
        and configured.netloc
        and parsed.scheme == "https"
        and parsed.netloc.lower() == configured.netloc.lower()
        and not parsed.username
        and not parsed.password
    )


def _build_logout_url() -> str:
    """Build OIDC logout URL with required parameters."""
    if not settings.OIDC_POST_LOGOUT_REDIRECT_URI:
        raise CredentialError(_("OIDC_POST_LOGOUT_REDIRECT_URI must be configured"))

    logout_url = URL(settings.OIDC_LOGOUT_ENDPOINT)
    return str(
        logout_url.include_query_params(
            post_logout_redirect_uri=settings.OIDC_POST_LOGOUT_REDIRECT_URI,
            client_id=settings.OIDC_CLIENT_ID,
        )
    )
