from unittest.mock import patch

from fastapi.testclient import TestClient


def test_config_get_unauthenticated(client: TestClient) -> None:
    """Test that config endpoint returns 401 when not authenticated."""
    response = client.get("/api/v1/config")
    assert response.status_code == 401


def test_config_get_authenticated(authenticated_client: TestClient) -> None:
    """Test config endpoint with authenticated session."""
    response = authenticated_client.get("/api/v1/config")

    assert response.status_code == 200

    # Verify response structure
    data = response.json()
    assert "applications" in data
    assert "theme_css" in data
    assert "silent_login" in data
    assert data["silent_login"] is True

    # Verify applications is a list
    assert isinstance(data["applications"], list)

    # Verify each application has the correct structure
    for app in data["applications"]:
        assert "id" in app
        assert "icon" in app
        assert "url" in app
        assert "title" in app
        assert "beta" in app
        assert isinstance(app["id"], str)
        assert app["icon"] is None or isinstance(app["icon"], str)
        assert app["url"] is None or isinstance(app["url"], str)
        assert app["title"] is None or isinstance(app["title"], str)
        assert isinstance(app["beta"], bool)

    # Verify theme_css is a string
    assert isinstance(data["theme_css"], str)


@patch("app.routes.config.settings.DICTAPHONE_URL", "https://dictaphone.example.com")
@patch("app.routes.config.settings.DICTAPHONE_TITLE", "Dicaphone")
def test_config_includes_dictaphone_when_configured(authenticated_client: TestClient) -> None:
    """Test dictaphone app is returned when configured."""
    response = authenticated_client.get("/api/v1/config")
    assert response.status_code == 200

    data = response.json()
    dictaphone = next((app for app in data["applications"] if app["id"] == "dictaphone"), None)

    assert dictaphone is not None
    assert dictaphone["url"] == "https://dictaphone.example.com"
    assert dictaphone["title"] == "Dicaphone"


@patch("app.routes.config.settings.EMAIL_URL", "https://email.example.com")
@patch("app.routes.config.settings.EMAIL_TITLE", "Email")
def test_config_includes_email_when_configured(authenticated_client: TestClient) -> None:
    """Test email app is returned when configured."""
    response = authenticated_client.get("/api/v1/config")
    assert response.status_code == 200

    data = response.json()
    email = next((app for app in data["applications"] if app["id"] == "email"), None)

    assert email is not None
    assert email["url"] == "https://email.example.com"
    assert email["title"] == "Email"


@patch("app.routes.config.settings.CONTACTS_URL", "https://contacts.example.com")
@patch("app.routes.config.settings.CONTACTS_TITLE", "Contacten")
def test_config_includes_contacts_when_configured(authenticated_client: TestClient) -> None:
    """Test contacts app is returned when configured."""
    response = authenticated_client.get("/api/v1/config")
    assert response.status_code == 200

    data = response.json()
    contacts = next((app for app in data["applications"] if app["id"] == "contacts"), None)

    assert contacts is not None
    assert contacts["url"] == "https://contacts.example.com"
    assert contacts["title"] == "Contacten"


@patch("app.routes.config.settings.DOCS_URL", "https://docs.example.com")
@patch("app.routes.config.settings.DOCS_BETA", True)
def test_config_marks_beta_applications(authenticated_client: TestClient) -> None:
    """Test configured beta applications are marked as beta."""
    response = authenticated_client.get("/api/v1/config")
    assert response.status_code == 200

    data = response.json()
    docs = next((app for app in data["applications"] if app["id"] == "docs"), None)

    assert docs is not None
    assert docs["beta"] is True


@patch("app.routes.config.settings.WIKI_URL", "https://wiki.example.com")
@patch("app.routes.config.settings.WIKI_TITLE", "Wiki")
def test_config_includes_wiki_when_configured(authenticated_client: TestClient) -> None:
    """Test wiki app is returned when configured."""
    response = authenticated_client.get("/api/v1/config")
    assert response.status_code == 200

    data = response.json()
    wiki = next((app for app in data["applications"] if app["id"] == "wiki"), None)

    assert wiki is not None
    assert wiki["url"] == "https://wiki.example.com"
    assert wiki["title"] == "Wiki"


def test_config_returns_default_branding(authenticated_client: TestClient) -> None:
    """Test branding defaults to Mijn Bureau with the monogram logo."""
    response = authenticated_client.get("/api/v1/config")
    assert response.status_code == 200

    data = response.json()
    assert data["app_title"] == "Mijn Bureau"
    assert data["app_logo"] == ""


@patch("app.routes.config.settings.APP_TITLE", "Acme Werkplek")
@patch("app.routes.config.settings.APP_LOGO_URL", "https://example.com/logo.svg")
def test_config_returns_custom_branding(authenticated_client: TestClient) -> None:
    """Test custom branding is returned when configured."""
    response = authenticated_client.get("/api/v1/config")
    assert response.status_code == 200

    data = response.json()
    assert data["app_title"] == "Acme Werkplek"
    assert data["app_logo"] == "https://example.com/logo.svg"


@patch("app.routes.config.settings.REDIRECT_TO_ACCOUNT_PAGE", "")
@patch("app.routes.config.settings.OIDC_ISSUER", "https://id.example.com/realms/test/")
def test_config_account_page_defaults_to_keycloak_account_console(authenticated_client: TestClient) -> None:
    """Test account page falls back to the Keycloak account console of the OIDC issuer."""
    response = authenticated_client.get("/api/v1/config")
    assert response.status_code == 200
    assert response.json()["redirect_to_account_page"] == "https://id.example.com/realms/test/account"


@patch("app.routes.config.settings.REDIRECT_TO_ACCOUNT_PAGE", "https://account.example.com")
@patch("app.routes.config.settings.OIDC_ISSUER", "https://id.example.com/realms/test")
def test_config_account_page_uses_explicit_setting(authenticated_client: TestClient) -> None:
    """Test REDIRECT_TO_ACCOUNT_PAGE takes precedence over the OIDC issuer default."""
    response = authenticated_client.get("/api/v1/config")
    assert response.status_code == 200
    assert response.json()["redirect_to_account_page"] == "https://account.example.com"
