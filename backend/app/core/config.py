"""Application settings, read from the environment (prefix HH_) or a .env file."""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="HH_", env_file=".env", extra="ignore")

    env: str = "development"
    database_url: str = "postgresql+asyncpg://household:household@localhost:5432/household"
    redis_url: str = "redis://localhost:6379/0"
    secret_key: str = "change-me"

    # Auth
    session_cookie_name: str = "hh_session"
    session_ttl_days: int = 30
    csrf_header_name: str = "X-CSRF-Token"

    # Households
    default_timezone: str = "America/Los_Angeles"

    # Uploads (bank statement pictures)
    upload_dir: str = "./var/uploads"
    max_upload_bytes: int = 10 * 1024 * 1024

    # Google Calendar (HOSTING.md step 7). Off until all three are set.
    google_client_id: str = ""
    google_client_secret: str = ""
    # The address people open the app at. Google sends them back here after they agree.
    public_url: str = ""

    @property
    def google_ready(self) -> bool:
        """The secret key encrypts the stored Google tokens, so a real one is needed when hosting."""
        weak_key = self.is_production and self.secret_key in ("", "change-me")
        return bool(self.google_client_id and self.google_client_secret and self.public_url) and not weak_key

    @property
    def is_production(self) -> bool:
        return self.env == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
