from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "TraceLite"
    app_version: str = "0.6.0"
    database_url: str = "postgresql://tracelite:tracelite@db:5432/tracelite"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
