from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    app_env: str = "development"
    database_url: str = "postgresql://postgres:postgres@localhost:5432/sreerudra"
    redis_url: str = "redis://localhost:6379/0"
    jwt_secret: str = ""


settings = Settings()
