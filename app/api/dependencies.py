from collections.abc import Generator

from fastapi import HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import SessionLocal
from app.utils.rate_limit import RateLimitExceededError


def get_db_session() -> Generator[Session, None, None]:
    with SessionLocal() as session:
        yield session


def get_app_settings() -> Settings:
    return get_settings()


def enforce_create_booking_rate_limit(request: Request) -> None:
    limiter = request.app.state.rate_limiter
    client_host = request.headers.get("x-forwarded-for")
    if not client_host and request.client is not None:
        client_host = request.client.host

    client_id = f"create-booking:{client_host or 'anonymous'}"
    try:
        limiter.check(client_id)
    except RateLimitExceededError as exc:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                f"Rate limit exceeded. Retry after {exc.retry_after} seconds."
            ),
            headers={"Retry-After": str(exc.retry_after)},
        ) from exc
