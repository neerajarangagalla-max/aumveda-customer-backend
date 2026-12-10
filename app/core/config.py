from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parents[2]
ENV_FILE = BASE_DIR / ".env"


class Settings(BaseSettings):
    app_name: str = "AUMVEDA Backend"
    app_env: str = "development"

    host: str = Field(min_length=1)
    port: int = Field(gt=0, le=65535)

    api_v1_prefix: str = Field(min_length=1)

    supabase_url: str

    supabase_anon_key: str | None = None
    supabase_secret_key: str | None = None
    supabase_service_role_key: str | None = None

    mobile_reset_url: str = Field(
        default="",
        validation_alias="MOBILE_RESET_URL",
    )
    vendor_branding_bucket: str = Field(
        default="",
        validation_alias="VENDOR_BRANDING_BUCKET",
    )
    http_redirect_hosts: str = Field(
        default="",
        validation_alias="ALLOWED_HTTP_REDIRECT_HOSTS",
    )
    admin_reset_url: str = ""
    vendor_invite_redirect_url: str = ""
    enable_owner_password_recovery: bool = Field(
        default=False,
        validation_alias="AUMVEDA_ENABLE_OWNER_PASSWORD_RECOVERY",
    )
    vendor_web_reset_url: str = Field(
        default="",
        validation_alias="AUMVEDA_VENDOR_WEB_RESET_URL",
    )
    vendor_mobile_reset_url: str = Field(
        default="",
        validation_alias="AUMVEDA_VENDOR_MOBILE_RESET_URL",
    )
    vendor_reset_base_url: str = Field(
        default="",
        validation_alias="AUMVEDA_VENDOR_RESET_BASE_URL",
    )

    cors_origins: str = ""

    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    @property
    def allowed_origins(self) -> list[str]:
        return [
            origin.strip()
            for origin in self.cors_origins.split(",")
            if origin.strip()
        ]

    @property
    def allowed_http_redirect_hosts(self) -> set[str]:
        return {
            host.strip().lower().rstrip(".")
            for host in self.http_redirect_hosts.split(",")
            if host.strip()
        }

    @property
    def auth_client_key(self) -> str:
        if not self.supabase_anon_key:
            raise ValueError("SUPABASE_ANON_KEY is not configured")
        return self.supabase_anon_key

    @property
    def admin_client_key(self) -> str:
        if not self.supabase_service_role_key:
            raise ValueError("SUPABASE_SERVICE_ROLE_KEY is not configured")
        return self.supabase_service_role_key


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()