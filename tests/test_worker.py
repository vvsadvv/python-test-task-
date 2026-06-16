from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.db.models import Booking, BookingStatus
from app.services.processing import BookingProcessor, ExternalServiceError
from app.tasks.bookings import execute_booking_confirmation, get_retry_countdown


def create_booking_for_worker_test(db_session_factory) -> str:
    with db_session_factory() as session:
        booking = Booking(
            name="Worker Test",
            scheduled_at=datetime.now(UTC) + timedelta(hours=1),
            service_type="consultation",
            status=BookingStatus.PENDING,
        )
        session.add(booking)
        session.commit()
        session.refresh(booking)
        return booking.id


def test_worker_confirms_booking_and_sends_notification(
    db_session_factory, monkeypatch
) -> None:
    booking_id = create_booking_for_worker_test(db_session_factory)
    notification_sender = MagicMock()
    processor = BookingProcessor(
        session_factory=db_session_factory,
        failure_probability=0.15,
        notification_sender=notification_sender,
    )
    external_call = MagicMock(return_value=None)
    monkeypatch.setattr(processor, "_external_confirmation_call", external_call)

    result = processor.process(booking_id)
    duplicate_result = processor.process(booking_id)

    assert result is BookingStatus.CONFIRMED
    assert duplicate_result is BookingStatus.CONFIRMED
    external_call.assert_called_once()
    notification_sender.send_confirmation.assert_called_once()

    with db_session_factory() as session:
        booking = session.get(Booking, booking_id)
        assert booking is not None
        assert booking.status is BookingStatus.CONFIRMED
        assert booking.processed_at is not None


def test_worker_marks_booking_failed_on_external_error(
    db_session_factory, monkeypatch
) -> None:
    booking_id = create_booking_for_worker_test(db_session_factory)
    processor = BookingProcessor(
        session_factory=db_session_factory,
        failure_probability=0.15,
        notification_sender=MagicMock(),
    )

    def raise_error(_booking: Booking) -> None:
        raise ExternalServiceError("boom")

    monkeypatch.setattr(processor, "_external_confirmation_call", raise_error)

    task = SimpleNamespace(
        request=SimpleNamespace(retries=3, id="task-final"),
        retry=MagicMock(),
    )

    with pytest.raises(ExternalServiceError):
        execute_booking_confirmation(task, booking_id, processor)

    task.retry.assert_not_called()

    with db_session_factory() as session:
        booking = session.get(Booking, booking_id)
        assert booking is not None
        assert booking.status is BookingStatus.FAILED
        assert booking.processed_at is not None


def test_worker_schedules_retry_with_exponential_backoff(
    db_session_factory, monkeypatch
) -> None:
    booking_id = create_booking_for_worker_test(db_session_factory)
    processor = BookingProcessor(
        session_factory=db_session_factory,
        failure_probability=0.15,
        notification_sender=MagicMock(),
    )

    def raise_error(_booking: Booking) -> None:
        raise ExternalServiceError("boom")

    retry_exc = RuntimeError("retry called")
    retry_mock = MagicMock(side_effect=retry_exc)
    task = SimpleNamespace(
        request=SimpleNamespace(retries=1, id="task-retry"),
        retry=retry_mock,
    )

    monkeypatch.setattr(processor, "_external_confirmation_call", raise_error)

    with pytest.raises(RuntimeError, match="retry called"):
        execute_booking_confirmation(task, booking_id, processor)

    retry_mock.assert_called_once()
    _, kwargs = retry_mock.call_args
    assert kwargs["countdown"] == get_retry_countdown(1)
    assert kwargs["max_retries"] == 3

    with db_session_factory() as session:
        booking = session.get(Booking, booking_id)
        assert booking is not None
        assert booking.status is BookingStatus.PENDING
        assert booking.processed_at is None
