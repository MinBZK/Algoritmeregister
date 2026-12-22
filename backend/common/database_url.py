import urllib.parse

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class DatabaseSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    postgres_user: str = Field(default="postgres")
    postgres_password: SecretStr = Field(default=SecretStr("postgres"))
    postgres_server: str = Field(default="localhost")
    postgres_db: str = Field(default="algreg_db")
    postgres_port: str = Field(default="5432")


def get_database_url() -> str:
    settings = DatabaseSettings()
    password = urllib.parse.quote(settings.postgres_password.get_secret_value())
    return (
        f"postgresql://{settings.postgres_user}:{password}"
        f"@{settings.postgres_server}:{settings.postgres_port}/{settings.postgres_db}"
    )
