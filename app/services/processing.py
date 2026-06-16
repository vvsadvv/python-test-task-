from __future__ import annotations

import logging
import random
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import Booking, BookingStatus, utcnow

logger = logging.getLogger(__name__)


class ExternalServiceError(Exception):
    pass


class NotificationSender(Protocol):
    def send_confirmation(self, booking: Booking) -> None:
        ...


class MockNotificationSender:
    def send_confirmation(self, booking: Booking) -> None:
        logger.info(
            "Mock confirmation notification sent",
            extra={
                "event": "mock_notification_sent",
                "booking_id": booking.id,
                "service_type": booking.service_type,
                "status": booking.status.value,
            },
        )


class BookingProcessor:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        failure_probability: float,
        notification_sender: NotificationSender | None = None,
    ) -> None:
        self.session_factory = session_factory
        self.failure_probability = failure_probability
        self.notification_sender = notification_sender or MockNotificationSender()

    def _external_confirmation_call(self, booking: Booking) -> None:
        if random.random() < self.failure_probability:
            raise ExternalServiceError("Mock external service failure.")

    def process(self, booking_id: str) -> BookingStatus | None:
        with self.session_factory() as session:
            booking = self._lock_booking(session, booking_id)
            if booking is None:
                logger.info(
                    "Booking disappeared before processing",
                    extra={
                        "event": "booking_missing",
                        "booking_id": booking_id,
                    },
                )
                return None

            if booking.status is not BookingStatus.PENDING:
                logger.info(
                    "Booking already processed, skipping duplicate task",
                    extra={
                        "event": "booking_already_processed",
                        "booking_id": booking.id,
                        "status": booking.status.value,
                    },
                )
                return booking.status

            try:
                self._external_confirmation_call(booking)
            except ExternalServiceError:
                logger.warning(
                    "Booking confirmation attempt failed",
                    extra={
                        "event": "booking_confirmation_attempt_failed",
                        "booking_id": booking.id,
                        "status": booking.status.value,
                    },
                )
                raise

            booking.status = BookingStatus.CONFIRMED
            booking.processed_at = utcnow()
            session.commit()

        try:
            self.notification_sender.send_confirmation(booking)
        except Exception:
            logger.exception(
                "Mock confirmation notification failed",
                extra={
                    "event": "mock_notification_failed",
                    "booking_id": booking.id,
                    "status": booking.status.value,
                },
            )
        return booking.status

    def mark_failed(self, booking_id: str) -> BookingStatus | None:
        with self.session_factory() as session:
            booking = self._lock_booking(session, booking_id)
            if booking is None:
                logger.info(
                    "Booking disappeared before final failure marking",
                    extra={
                        "event": "booking_missing_during_failure_mark",
                        "booking_id": booking_id,
                    },
                )
                return None

            if booking.status is not BookingStatus.PENDING:
                logger.info(
                    "Booking already settled before failure marking",
                    extra={
                        "event": "booking_already_settled_before_failure_mark",
                        "booking_id": booking.id,
                        "status": booking.status.value,
                    },
                )
                return booking.status

            booking.status = BookingStatus.FAILED
            booking.processed_at = utcnow()
            session.commit()
            logger.warning(
                "Booking confirmation failed permanently",
                extra={
                    "event": "booking_confirmation_failed",
                    "booking_id": booking.id,
                    "status": booking.status.value,
                },
            )
            return booking.status

    @staticmethod
    def _lock_booking(session: Session, booking_id: str) -> Booking | None:
        return session.scalar(
            select(Booking).where(Booking.id == booking_id).with_for_update()
        )
