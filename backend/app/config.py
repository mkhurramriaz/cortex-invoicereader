# from pydantic_settings import BaseSettings, SettingsConfigDict


# class Settings(BaseSettings):
#     model_config = SettingsConfigDict(env_file=".env", extra="ignore")

#     mongo_uri: str = "mongodb://localhost:27017"
#     mongo_db: str = "cortex_invoicereader"

#     jwt_secret: str = "change-me"
#     jwt_algorithm: str = "HS256"
#     access_token_expire_minutes: int = 480

#     upload_dir: str = "uploads"
#     max_upload_mb: int = 15
#     cors_origins: str = "http://localhost:5173"

#     first_admin_email: str = "admin@example.com"
#     first_admin_password: str = "ChangeMe123!"

#     extractor_mode: str = "vision"  # "vision" | "mock"
#     anthropic_api_key: str = ""
#     vision_model: str = "claude-sonnet-5-5"


# settings = Settings()
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore"
    )

    mongo_uri: str = "mongodb://localhost:27017"
    mongo_db: str = "cortex_invoicereader"

    jwt_secret: str = "change-me"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 480

    upload_dir: str = "uploads"
    max_upload_mb: int = 15
    cors_origins: str = "http://localhost:5173"

    first_admin_email: str = "admin@example.com"
    first_admin_password: str = "ChangeMe123!"

    extractor_mode: str = "vision"  # vision | mock
    groq_api_key: str = ""
    vision_model: str = "qwen/qwen3.8-27b"


settings = Settings()

