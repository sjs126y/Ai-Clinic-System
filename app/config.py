from __future__ import annotations

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}

    # DeepSeek
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com/v1"
    deepseek_model: str = "deepseek-chat"

    # Database
    database_url: str = "postgresql+asyncpg://clinic:clinic123@localhost:5432/ai_clinic"

    # Redis
    redis_url: str = "redis://localhost:6380/0?protocol=2"

    # JWT
    jwt_secret: str = "change-me"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 24  # 24h

    # Rate limiting
    rate_login_max: int = 20
    rate_triage_max: int = 10

    # Agent 强度模式: fast / balanced / thorough / review
    agent_mode: str = "balanced"

    # App
    app_host: str = "0.0.0.0"
    app_port: int = 8000


settings = Settings()
