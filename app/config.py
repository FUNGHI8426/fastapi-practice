from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# 指向 week2_fastapi/.env，確保任何位置啟動都能正確讀到環境變數
ENV_PATH = Path(__file__).resolve().parent.parent / ".env"


class Settings(BaseSettings):
    app_name: str = "python轉職商店"
    database_url: str = "postgresql://postgres:postgres@localhost:5432/flash_sale_db"

    SECRET_KEY: str
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    ALGORITHM: str = "HS256"

    REDIS_URL: str = "redis://localhost:6379/0"
    REDIS_CACHE_TTL_SECONDS: int = 60
    REDIS_NULL_CACHE_TTL_SECONDS: int = 30
    REDIS_RATE_LIMIT_REQUESTS: int = 10
    REDIS_RATE_LIMIT_WINDOW_SECONDS: int = 60

    model_config = SettingsConfigDict(
        env_file=ENV_PATH,
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
