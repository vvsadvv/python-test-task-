from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "booking-service"
    environment: str = "dev"
    api_prefix: str = ""
    database_url: str = Field(
        default="sqlite:///./booking.db", alias="DATABASE_URL"
    )
    celery_broker_url: str = Field(
        default="redis://localhost:6379/0", alias="CELERY_BROKER_URL"
    )
    celery_result_backend: str = Field(
        default="redis://localhost:6379/1", alias="CELERY_RESULT_BACKEND"
    )
    booking_failure_probability: float = Field(
        default=0.15, alias="BOOKING_FAILURE_PROBABILITY", ge=0, le=1
    )
    booking_task_max_retries: int = Field(
        default=3, alias="BOOKING_TASK_MAX_RETRIES", ge=0
    )
    booking_task_retry_backoff_seconds: int = Field(
        default=5, alias="BOOKING_TASK_RETRY_BACKOFF_SECONDS", ge=1
    )
    booking_task_retry_backoff_max_seconds: int = Field(
        default=60, alias="BOOKING_TASK_RETRY_BACKOFF_MAX_SECONDS", ge=1
    )
    default_page_size: int = Field(default=20, alias="DEFAULT_PAGE_SIZE", ge=1)
    max_page_size: int = Field(default=100, alias="MAX_PAGE_SIZE", ge=1)
    rate_limit_max_requests: int = Field(
        default=10, alias="RATE_LIMIT_MAX_REQUESTS", ge=1
    )
    rate_limit_window_seconds: int = Field(
        default=60, alias="RATE_LIMIT_WINDOW_SECONDS", ge=1
    )
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    log_json: bool = Field(default=True, alias="LOG_JSON")
    celery_task_always_eager: bool = Field(
        default=False, alias="CELERY_TASK_ALWAYS_EAGER"
    )

    model_config = SettingsConfigDict(
        env_file=(".env.local",),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
        populate_by_name=True,
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
