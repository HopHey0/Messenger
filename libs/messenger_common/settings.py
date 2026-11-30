from sqlalchemy import URL
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", env_ignore_empty=True)
    jwt_secret: str = ""
    database_url: str = ""
    postgres_db: str = ""
    postgres_password: str = ""

    def database_connection(self) -> str | URL:
        if self.database_url:
            return self.database_url
        if not self.postgres_db or not self.postgres_password:
            raise RuntimeError("Укажите DATABASE_URL или POSTGRES_DB и POSTGRES_PASSWORD")
        return URL.create("postgresql+psycopg", username="messenger", password=self.postgres_password,
                          host="postgres", database=self.postgres_db)

    rabbit_host: str = "localhost"
    rabbit_port: int = 5672
    rabbit_user: str = "guest"
    rabbit_pass: str = "guest"
    files_url: str = "http://files"
    chats_url: str = "http://chats"
    subscriptions_url: str = "http://subscriptions"
    file_directory: str = "./data"
    file_max_bytes: int = 10 * 1024 * 1024
    file_async_threshold: int = 1024 * 1024
    file_processing_seconds: float = 1
    mail_backend: str = "console"
    dev_fixed_verification_code: str = ""
    status_ttl_seconds: int = 300
    push_fail: bool = False
    enable_internal_api: bool = False
    channel_subscribers: dict[str, list[str]] = {}
    demo_contacts: dict[str, list[str]] = {}
