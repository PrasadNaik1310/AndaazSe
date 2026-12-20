from functools import lru_cache

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore", case_sensitive=False
    )
    app_name: str = "Andaaz Se API"
    app_env: str = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"
    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/andaaz_se"
    log_level: str = "INFO"
    aws_region: str = "ap-south-1"
    transcribe_language_code: str = "hi-IN"
    s3_bucket_name: str | None = None
    max_audio_file_size_bytes: int = 50 * 1024 * 1024
    s3_presigned_url_expiry_seconds: int = 900
    # Recipe intelligence: "bedrock" uses Claude on Amazon Bedrock to phrase steps in
    # English; "rules" (the default) is fully offline and deterministic.
    recipe_llm_provider: str = "rules"
    bedrock_region: str | None = None
    bedrock_model_id: str = "anthropic.claude-opus-5-5"
    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:3000", "http://localhost:5173"]
    )

    @field_validator("cors_origins", mode="before")
    @classmethod
    def split_origins(cls, value):
        return (
            [v.strip() for v in value.split(",") if v.strip()] if isinstance(value, str) else value
        )

    @model_validator(mode="after")
    def production_config(self):
        if self.app_env.lower() == "production":
            if self.debug:
                raise ValueError("DEBUG must be false in production")
            if not self.cors_origins:
                raise ValueError("CORS_ORIGINS is required in production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
