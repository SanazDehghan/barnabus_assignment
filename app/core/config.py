from pydantic_settings import BaseSettings
from typing import Optional


class Settings(BaseSettings):
    """Application settings with environment variable support."""

    # Application
    APP_NAME: str = "ETL Query Engine"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False
    LOG_LEVEL: str = "INFO"

    # Database
    DATABASE_URL: str = "postgresql://etl_user:etl_password@localhost:5432/etl_database"
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20

    # Redis
    REDIS_URL: str = "redis://localhost:6379/0"
    REDIS_CACHE_TTL: int = 3600  # 1 hour

    # File Storage
    RAW_DATA_PATH: str = "data/raw"
    LINEAGE_DATA_PATH: str = "data/lineage"

    # Query Settings
    MAX_QUERY_LIMIT: int = 1000
    DEFAULT_QUERY_LIMIT: int = 50

    # Maintenance Settings
    ARCHIVE_STALE_DAYS: int = 30
    ARCHIVE_SCHEMA_NAME: str = "archived"

    class Config:
        env_file = ".env"
        case_sensitive = True


settings = Settings()