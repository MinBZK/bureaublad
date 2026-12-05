import secrets
from typing import Annotated, Any, Literal, cast

from jose.constants import ALGORITHMS
from pydantic import AnyUrl, BeforeValidator, RedisDsn, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.types import LoggingLevelType


def parse_string_or_list(v: Any) -> list[str]:  # noqa: ANN401
    if isinstance(v, str) and not v.startswith("["):
        return [i.strip() for i in v.split(",") if i.strip()]
    if isinstance(v, list):
        for idx, item in enumerate(v):  # pyright: ignore[reportUnknownVariableType, reportUnknownArgumentType]
            if not isinstance(item, str):
                raise TypeError(f"List item at index {idx} must be string, got {type(item)}")  # pyright: ignore[reportUnknownArgumentType]
        return cast(list[str], v)
    raise ValueError(f"Must be string or list, got {type(v)}")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=True,
    )
    SECRET_KEY: str = secrets.token_urlsafe(32)
    DEBUG: bool = False
    ENVIRONMENT: Literal["dev", "test", "prod"] = "prod"

    # Session configuration
    SESSION_MAX_AGE: int = 24 * 60 * 60 * 7  # 7 days (should be >= refresh token lifetime)

    LOGGING_LEVEL: LoggingLevelType = "INFO"
    LOGGING_CONFIG: dict[str, Any] | None = None

    # Redis
    REDIS_URL: RedisDsn = RedisDsn("redis://redis:6379")

    # OpenID Connect
    OIDC_CLIENT_ID: str = "bureaublad"
    OIDC_CLIENT_SECRET: str | None = None
    OIDC_AUTHORIZATION_ENDPOINT: str = ""
    OIDC_LOGOUT_ENDPOINT: str = ""
    OIDC_POST_LOGOUT_REDIRECT_URI: str | None = None
    OIDC_POST_LOGIN_REDIRECT_URI: str = "/"
    OIDC_TOKEN_ENDPOINT: str = ""
    OIDC_REVOCATION_ENDPOINT: str | None = None  # RFC 7009 token revocation
    OIDC_JWKS_ENDPOINT: str = ""
    OIDC_USERNAME_CLAIM: str = "preferred_username"
    OIDC_NAME_CLAIM: str = "name"
    OIDC_EMAIL_CLAIM: str = "email"
    OIDC_SCOPES: str = "openid profile email"
    OIDC_AUDIENCE: str = "bureaublad"
    OIDC_ISSUER: str = ""
    OIDC_SIGNATURE_ALGORITM: str | list[str] = [ALGORITHMS.RS256, ALGORITHMS.HS256]
    ADMIN_ROLE_NAME: str = "admin"

    # La Suite Services
    OCS_URL: str | None = None
    OCS_ICON: str = "folder"
    OCS_TITLE: str = "NextCloud"
    OCS_BETA: bool = False

    DOCS_URL: str | None = None
    DOCS_ICON: str = "description"
    DOCS_TITLE: str = "Notities"
    DOCS_BETA: bool = False

    CALENDAR_URL: str | None = None
    CALENDAR_ICON: str = "calendar_today"
    CALENDAR_TITLE: str = "Kalender"
    CALENDAR_BETA: bool = False

    TASK_URL: str | None = None
    TASK_ICON: str = "check_circle"
    TASK_TITLE: str = "Taken"
    TASK_BETA: bool = False

    DRIVE_URL: str | None = None
    DRIVE_ICON: str = "cloud_drive"
    DRIVE_TITLE: str = "Bestanden"
    DRIVE_BETA: bool = False

    MEET_URL: str | None = None
    MEET_ICON: str = "video_call"
    MEET_TITLE: str = "Videobellen"
    MEET_BETA: bool = False

    CONVERSATION_URL: str | None = None
    CONVERSATION_ICON: str = "chat"
    CONVERSATION_TITLE: str = "AI Assistent"
    CONVERSATION_BETA: bool = False

    MATRIX_URL: str | None = None
    MATRIX_ICON: str = "forum"
    MATRIX_TITLE: str = "Chat"
    MATRIX_BETA: bool = False

    PROJECTS_URL: str | None = None
    PROJECTS_ICON: str = "project"
    PROJECTS_TITLE: str = "Projecten"
    PROJECTS_BETA: bool = True

    EMAIL_URL: str | None = None
    EMAIL_ICON: str = "mail"
    EMAIL_TITLE: str = "E-mail"
    EMAIL_BETA: bool = False

    DICTAPHONE_URL: str | None = None
    DICTAPHONE_ICON: str = "project"
    DICTAPHONE_TITLE: str = "Opnemen"
    DICTAPHONE_BETA: bool = True

    CONTACTS_URL: str | None = None
    CONTACTS_ICON: str = "contacts"
    CONTACTS_TITLE: str = "Contacten"
    CONTACTS_BETA: bool = False

    WIKI_URL: str | None = None
    WIKI_ICON: str = "menu_book"
    WIKI_TITLE: str = "Wiki"
    WIKI_BETA: bool = False

    # La Suite Find (global search). Search is disabled unless FIND_URL and the
    # Menshen token-exchange credentials are all configured.
    FIND_URL: str | None = None
    FIND_AUDIENCE: str = "find"  # Menshen audience id of the Find service
    FIND_SEARCH_SCOPE: str = ""  # Action scope Menshen exchanges into find:*:search scopes
    FIND_URL_TEMPLATES: dict[str, str] = {}  # Overrides: Find service name -> URL template with {id}

    MENSHEN_URL: str | None = None
    MENSHEN_CLIENT_ID: str = ""
    MENSHEN_CLIENT_SECRET: str | None = None

    THEME_CSS_URL: str = ""
    HELPDESK_URL: str = ""
    REDIRECT_TO_ACCOUNT_PAGE: str = ""

    # Branding
    APP_TITLE: str = "Mijn Bureau"
    APP_LOGO_URL: str = ""  # URL to a custom header logo image; empty keeps the default monogram

    CORS_ALLOW_ORIGINS: Annotated[list[AnyUrl], BeforeValidator(parse_string_or_list)] = []
    CORS_ALLOW_CREDENTIALS: bool = False
    CORS_ALLOW_METHODS: list[str] = ["*"]
    CORS_ALLOW_HEADERS: list[str] = ["*"]

    TRUSTED_HOSTS: Annotated[list[str], BeforeValidator(parse_string_or_list)] = ["*"]

    @computed_field
    @property
    def is_development(self) -> bool:
        """Check if running in development environment."""
        return self.ENVIRONMENT == "dev"

    @computed_field
    @property
    def is_testing(self) -> bool:
        """Check if running in test environment."""
        return self.ENVIRONMENT == "test"

    @computed_field
    @property
    def is_production(self) -> bool:
        """Check if running in production environment."""
        return self.ENVIRONMENT == "prod"

    def __init__(self, **kwargs: Any) -> None:  # noqa: ANN401
        super().__init__(**kwargs)
        self._apply_environment_defaults()

    def _apply_environment_defaults(self) -> None:
        """Apply environment-specific default values after initialization."""
        if self.ENVIRONMENT == "test":
            # Test environment defaults - always include testserver for test client
            if "testserver" not in self.TRUSTED_HOSTS:
                self.TRUSTED_HOSTS = ["testserver", *self.TRUSTED_HOSTS]  # pyright: ignore[reportConstantRedefinition]

            # Override DEBUG for tests unless explicitly set
            if not hasattr(self, "_debug_set"):
                self.DEBUG = True  # pyright: ignore[reportConstantRedefinition]

            # Use a more verbose logging level for tests
            if self.LOGGING_LEVEL == "INFO":
                self.LOGGING_LEVEL = "DEBUG"  # pyright: ignore[reportConstantRedefinition]

        elif self.ENVIRONMENT == "dev":
            # Development environment defaults
            if not hasattr(self, "_debug_set"):
                self.DEBUG = True  # pyright: ignore[reportConstantRedefinition]

        elif self.ENVIRONMENT == "prod":
            # Production environment defaults - ensure security
            if not hasattr(self, "_debug_set"):
                self.DEBUG = False  # pyright: ignore[reportConstantRedefinition]

    @classmethod
    def for_testing(cls, **overrides: Any) -> "Settings":  # noqa: ANN401
        """Create settings instance specifically for testing with safe defaults."""
        test_defaults = {
            "ENVIRONMENT": "test",
            "DEBUG": True,
            "TRUSTED_HOSTS": ["testserver", "localhost", "127.0.0.1"],
            "LOGGING_LEVEL": "DEBUG",
            "SECRET_KEY": "test-secret-key-not-for-production",
            **overrides,
        }
        return cls(**test_defaults)

    @computed_field
    @property
    def ocs_enabled(self) -> bool:
        return self.OCS_URL is not None

    @computed_field
    @property
    def docs_enabled(self) -> bool:
        return self.DOCS_URL is not None

    @computed_field
    @property
    def calendar_enabled(self) -> bool:
        return self.CALENDAR_URL is not None

    @computed_field
    @property
    def task_enabled(self) -> bool:
        return self.TASK_URL is not None

    @computed_field
    @property
    def drive_enabled(self) -> bool:
        return self.DRIVE_URL is not None

    @computed_field
    @property
    def meet_enabled(self) -> bool:
        return self.MEET_URL is not None

    @computed_field
    @property
    def conversation_enabled(self) -> bool:
        return self.CONVERSATION_URL is not None

    @computed_field
    @property
    def matrix_enabled(self) -> bool:
        return self.MATRIX_URL is not None

    @computed_field
    @property
    def contacts_enabled(self) -> bool:
        return self.CONTACTS_URL is not None

    @computed_field
    @property
    def oidc_discovery_endpoint(self) -> str:
        if self.OIDC_ISSUER:
            return f"{self.OIDC_ISSUER.rstrip('/')}/.well-known/openid-configuration"
        return ""

    @computed_field
    @property
    def account_page_url(self) -> str:
        """URL for the "My account" link.

        Uses REDIRECT_TO_ACCOUNT_PAGE when set, otherwise the Keycloak account console of the OIDC issuer.
        """
        if self.REDIRECT_TO_ACCOUNT_PAGE:
            return self.REDIRECT_TO_ACCOUNT_PAGE
        if self.OIDC_ISSUER:
            return f"{self.OIDC_ISSUER.rstrip('/')}/account"
        return ""

    @computed_field
    @property
    def search_enabled(self) -> bool:
        """Global search via La Suite Find is enabled when Find and Menshen are configured."""
        return bool(
            self.FIND_URL
            and self.MENSHEN_URL
            and self.MENSHEN_CLIENT_ID
            and self.MENSHEN_CLIENT_SECRET
            and self.FIND_SEARCH_SCOPE
        )

    @property
    def find_url_templates(self) -> dict[str, str]:
        """URL templates linking a Find result to its document, per Find service name.

        Defaults follow the La Suite Docs and Drive URL conventions; explicit
        FIND_URL_TEMPLATES entries override them.
        """
        templates: dict[str, str] = {}
        if self.DOCS_URL:
            templates["docs"] = f"{self.DOCS_URL.rstrip('/')}/docs/{{id}}"
        if self.DRIVE_URL:
            templates["drive"] = f"{self.DRIVE_URL.rstrip('/')}/explorer/items/{{id}}"
        templates.update(self.FIND_URL_TEMPLATES)
        return templates

    def find_document_url(self, service: str, document_id: str) -> str | None:
        """Build the deep link to a Find result, or None when the service has no template."""
        template = self.find_url_templates.get(service)
        if not template:
            return None
        return template.format(id=document_id)

    @computed_field
    @property
    def all_cors_origins(self) -> list[str]:
        return [str(origin).rstrip("/") for origin in self.CORS_ALLOW_ORIGINS]


settings = Settings()
