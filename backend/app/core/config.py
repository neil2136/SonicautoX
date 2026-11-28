import sys
from pydantic_settings import BaseSettings
from functools import lru_cache

_KNOWN_WEAK_KEYS = {
    "changeme-secret-key-at-least-32-chars-long",
    "sonicautox-dev-secret-key-change-in-production-2024",
    "",
}


class Settings(BaseSettings):
    PROJECT_NAME: str = "SonicAutoX"
    VERSION: str = "1.0.0"
    API_V1_STR: str = "/api/v1"

    # Database
    DATABASE_URL: str = "postgresql+asyncpg://sonicautox:sonicautox@db:5432/sonicautox"
    DATABASE_SYNC_URL: str = "postgresql://sonicautox:sonicautox@db:5432/sonicautox"

    # CORS — comma-separated list of allowed origins
    CORS_ORIGINS: str = "http://10.8.105.152,http://localhost:5173"

    # JWT
    SECRET_KEY: str = ""
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7  # 7 days

    # RabbitMQ
    RABBITMQ_URL: str = "amqp://guest:guest@rabbitmq:5672/"

    # Redis
    REDIS_URL: str = "redis://redis:6379/0"

    # Anthropic
    ANTHROPIC_API_KEY: str = ""
    AI_MODEL: str = "claude-sonnet-4-6"

    # SSH defaults
    SSH_CONNECT_TIMEOUT: int = 30
    SSH_COMMAND_TIMEOUT: int = 120

    class Config:
        env_file = ".env"
        case_sensitive = True


@lru_cache()
def get_settings() -> Settings:
    s = Settings()
    if s.SECRET_KEY in _KNOWN_WEAK_KEYS or len(s.SECRET_KEY) < 32:
        print(
            "FATAL: SECRET_KEY is missing or insecure. "
            "Set a strong SECRET_KEY (≥32 chars) in .env before starting.",
            file=sys.stderr,
        )
        sys.exit(1)
    return s


settings = get_settings()
