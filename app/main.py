from fastapi import FastAPI

from app.api.routes.bookings import router as bookings_router
from app.core.config import Settings, get_settings
from app.core.logging import configure_logging
from app.utils.rate_limit import SimpleRateLimiter


def create_app(settings: Settings | None = None) -> FastAPI:
    app_settings = settings or get_settings()
    configure_logging(app_settings)

    app = FastAPI(title=app_settings.app_name)
    app.state.rate_limiter = SimpleRateLimiter(
        max_requests=app_settings.rate_limit_max_requests,
        window_seconds=app_settings.rate_limit_window_seconds,
    )

    @app.get("/health", tags=["health"])
    def healthcheck() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(bookings_router, prefix=app_settings.api_prefix)
    return app


app = create_app()
