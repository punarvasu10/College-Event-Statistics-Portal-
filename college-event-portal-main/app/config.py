from datetime import date
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "College Event Statistics Portal"
    app_env: str = "local"
    database_url: str = "sqlite:///./college_events.db"
    session_secret: str = "dev-only-change-me"
    auto_create_tables: bool = True
    seed_sample_data: bool = False
    bootstrap_admin_email: str = "admin@example.com"
    bootstrap_admin_password: str = "Admin@12345"
    bootstrap_admin_name: str = "Portal Administrator"
    force_https: bool = False
    allowed_hosts: str = "*"
    university_excel_path: str = "data/OJAS_2K26_student_list_synthetic-data.xlsx"
    import_university_excel_on_startup: bool = False
    ojas_default_event_date: date = date(2026, 3, 1)
    ojas_default_venue: str = "OJAS 2K26 Venue - To be updated"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() in {"prod", "production"}

    @property
    def allowed_host_list(self) -> list[str]:
        if self.allowed_hosts.strip() == "*":
            return ["*"]
        return [item.strip() for item in self.allowed_hosts.split(",") if item.strip()]

    @property
    def sqlalchemy_database_url(self) -> str:
        url = self.database_url.strip()
        if url.startswith("postgres://"):
            return url.replace("postgres://", "postgresql+psycopg://", 1)
        if url.startswith("postgresql://") and "+psycopg" not in url:
            return url.replace("postgresql://", "postgresql+psycopg://", 1)
        return url


@lru_cache
def get_settings() -> Settings:
    return Settings()
