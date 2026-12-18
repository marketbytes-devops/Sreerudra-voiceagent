from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    app_version: str = "v1.0.0-phase5"
    use_sqlite: bool = True
    sqlite_path: str = "data/dev.db"
    database_url: str = "postgresql://postgres:postgres@localhost:5432/sreerudra"
    redis_url: str = "redis://localhost:6379/0"
    jwt_secret: str = "dev-insecure-fallback-change-in-env"
    encryption_key: str = ""
    access_token_minutes: int = 480
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    # Voice & Telephony
    voice_provider_mode: str = "mock"  # "mock" locally | "elevenlabs" in staging/prod
    elevenlabs_api_key: str = ""
    elevenlabs_agent_id: str = ""
    elevenlabs_voice_id: str = ""
    exotel_sid: str = ""
    exotel_api_key: str = ""
    exotel_api_token: str = ""
    exotel_subdomain: str = "api.exotel.com"

    # Meta Tech Provider & Lead Ads (no BSP)
    whatsapp_access_token: str = ""
    meta_app_id: str = ""
    meta_app_secret: str = ""

    # Payments & Storage
    razorpay_key_id: str = ""
    razorpay_key_secret: str = ""
    razorpay_webhook_secret: str = "dev-razorpay-webhook-secret"
    paypal_client_id: str = ""
    paypal_client_secret: str = ""
    paypal_webhook_id: str = ""
    paypal_webhook_secret: str = "dev-paypal-webhook-secret"
    paypal_sandbox: bool = True
    s3_bucket: str = ""
    s3_region: str = "ap-south-1"
    recording_retention_days: int = 90


settings = Settings()
