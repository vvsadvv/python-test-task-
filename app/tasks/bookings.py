import logging

from celery.result import AsyncResult

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.services.processing import BookingProcessor, ExternalServiceError
from app.tasks.celery_app import celery_app

settings = get_settings()
logger = logging.getLogger(__name__)


def get_retry_countdown(retry_count: int) -> int:
    backoff = settings.booking_task_retry_backoff_seconds * (2**retry_count)
    return min(backoff, settings.booking_task_retry_backoff_max_seconds)


def execute_booking_confirmation(task, booking_id: str, processor: BookingProcessor) -> str:
    try:
        status = processor.process(booking_id)
    except ExternalServiceError as exc:
        retry_count = task.request.retries
        if retry_count >= settings.booking_task_max_retries:
            final_status = processor.mark_failed(booking_id)
            logger.warning(
                "Booking confirmation failed after retries exhausted",
                extra={
                    "event": "booking_confirmation_retries_exhausted",
                    "booking_id": booking_id,
                    "status": final_status.value if final_status is not None else "missing",
                    "task_id": task.request.id,
                    "retry_count": retry_count,
                },
            )
            raise

        countdown = get_retry_countdown(retry_count)
        logger.warning(
            "Retrying booking confirmation task",
            extra={
                "event": "booking_confirmation_retry_scheduled",
                "booking_id": booking_id,
                "task_id": task.request.id,
                "retry_count": retry_count + 1,
                "countdown": countdown,
            },
        )
        raise task.retry(
            exc=exc,
            countdown=countdown,
            max_retries=settings.booking_task_max_retries,
        ) from exc

    return status.value if status is not None else "missing"


@celery_app.task(bind=True, name="bookings.confirm", acks_late=True)
def confirm_booking(self, booking_id: str) -> str:
    processor = BookingProcessor(
        session_factory=SessionLocal,
        failure_probability=settings.booking_failure_probability,
    )
    return execute_booking_confirmation(self, booking_id, processor)


def enqueue_booking_confirmation(booking_id: str) -> AsyncResult:
    return confirm_booking.delay(booking_id)
