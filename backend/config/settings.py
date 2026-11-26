"""Central configuration, loaded from environment variables (see .env.example)."""
from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore", case_sensitive=False)

    # infra
    mongo_uri: str = "mongodb://localhost:27017"
    mongo_db: str = "stockpulse"
    redis_url: str = "redis://localhost:6379/0"
    documents_dir: str = "/data/documents"
    log_level: str = "INFO"

    # security
    api_key: str = Field(default="", description="Required X-API-Key; empty disables auth (dev only)")
    cors_origins: str = "http://localhost:3000"
    secrets_encryption_key: str = ""

    # SEC
    sec_user_agent: str = "StockPulseAI contact@example.com"
    sec_max_rps: float = 5.0
    sec_poll_seconds: int = 60

    # NSE / BSE
    nse_base_url: str = "https://www.nseindia.com"
    bse_api_base_url: str = "https://api.bseindia.com"
    nse_poll_seconds: int = 60
    bse_poll_seconds: int = 60
    rss_poll_seconds: int = 300

    # Ollama
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen3:4b"
    ollama_temperature: float = 0.1
    ollama_num_ctx: int = 4096
    ollama_timeout_seconds: int = 180
    ollama_max_retries: int = 2
    ollama_num_gpu: int = -1          # -1 = Ollama decides; 0 = force CPU
    max_doc_chars: int = 12000        # text sent to the model per chunk
    max_pdf_mb: int = 25
    rate_limit_per_minute: int = 300

    # notifications (env defaults; UI-saved values in Mongo override these)
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    email_from: str = ""
    email_to: str = ""

    display_timezone: str = "Asia/Kolkata"
    text_search: bool = True          # MongoDB $text; tests switch to regex (mongomock has no $text)

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
