"""Central configuration. Reads from .env (see .env.example).

Everything cloud-swappable is a setting here so the move to AWS later is a
config change, not a code change.
"""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    anthropic_api_key: str = ""

    # Model routing (per architecture doc: cheap model segments, balanced model generates)
    segment_model: str = "claude-haiku-4-5-20251001"
    generate_model: str = "claude-sonnet-4-6"

    # Local-first infra (swap for S3 / Postgres later)
    storage_dir: str = "storage"
    database_url: str = "sqlite:///./storage/visuallearn.db"

    frontend_origin: str = "http://localhost:3000"


settings = Settings()
