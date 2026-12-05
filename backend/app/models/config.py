from pydantic import BaseModel


class Component(BaseModel):
    name: str
    enabled: bool


class Service(BaseModel):
    name: str
    enabled: bool


class ApplicationsConfig(BaseModel):
    id: str
    icon: str | None = None
    url: str | None = None
    title: str | None = None
    beta: bool = False


class OIDCConfig(BaseModel):
    discovery_endpoint: str
    username_claim: str


class ConfigResponse(BaseModel):
    applications: list[ApplicationsConfig]
    helpdesk_url: str
    redirect_to_account_page: str = ""
    theme_css: str
    silent_login: bool = False
    is_admin: bool = False
    search_enabled: bool = False
    app_title: str = "Mijn Bureau"
    app_logo: str = ""
