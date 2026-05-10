from functools import lru_cache
from typing import List
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # App
    APP_NAME: str = "Livro Football Intelligence"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False

    # Database
    DATABASE_URL: str = "postgresql+asyncpg://livro:livro_secret@localhost:5432/livro"
    DATABASE_POOL_SIZE: int = 20
    DATABASE_MAX_OVERFLOW: int = 10

    # Redis
    REDIS_URL: str = "redis://:redis_secret@localhost:6379/0"
    REDIS_POOL_SIZE: int = 20

    # Security
    JWT_SECRET_KEY: str = "change_me_in_production"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 60 * 24  # 24 hours

    # CORS
    CORS_ORIGINS: str = "http://localhost:3000"

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",")]

    # OpenAI
    OPENAI_API_KEY: str = ""
    OPENAI_MODEL: str = "gpt-4o-mini"
    OPENAI_MAX_TOKENS: int = 500

    # API Football (https://www.api-football.com/)
    API_FOOTBALL_KEY: str = ""
    API_FOOTBALL_BASE_URL: str = "https://v3.football.api-sports.io"

    # The Odds API (https://the-odds-api.com/)
    ODDS_API_KEY: str = ""
    ODDS_API_BASE_URL: str = "https://api.the-odds-api.com/v4"

    # Ingestion
    LIVE_POLL_INTERVAL_SECONDS: int = 20
    SNAPSHOT_INTERVAL_SECONDS: int = 30
    SUPPORTED_LEAGUES: str = "39,140,135,78,61"  # PL,LaLiga,SerieA,Bundesliga,Ligue1

    @property
    def supported_leagues_list(self) -> List[int]:
        return [int(x) for x in self.SUPPORTED_LEAGUES.split(",")]

    # Momentum engine
    MOMENTUM_WINDOW_MINUTES: int = 10
    ALERT_MOMENTUM_THRESHOLD: float = 0.7
    ALERT_GOAL_PROB_THRESHOLD: float = 0.65

    # Notifications
    TELEGRAM_BOT_TOKEN: str = ""
    TELEGRAM_CHAT_ID: str = ""
    DISCORD_WEBHOOK_URL: str = ""


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
