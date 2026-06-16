from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Booking, BookingStatus
from app.schemas.booking import BookingCreate


class BookingNotFoundError(Exception):
    pass


class BookingCancellationNotAllowedError(Exception):
    pass


def create_booking_record(session: Session, payload: BookingCreate) -> Booking:
    booking = Booking(
        name=payload.name,
        scheduled_at=payload.scheduled_at,
        service_type=payload.service_type,
        status=BookingStatus.PENDING,
    )
    session.add(booking)
    session.commit()
    session.refresh(booking)
    return booking


def delete_booking_record(session: Session, booking: Booking) -> None:
    session.delete(booking)
    session.commit()


def get_booking_by_id(session: Session, booking_id: str) -> Booking | None:
    return session.get(Booking, booking_id)


def list_bookings(
    session: Session,
    status_filter: BookingStatus | None,
    page: int,
    page_size: int,
) -> tuple[list[Booking], int]:
    filters = []
    if status_filter is not None:
        filters.append(Booking.status == status_filter)

    total = session.scalar(select(func.count()).select_from(Booking).where(*filters))
    items = list(
        session.scalars(
            select(Booking)
            .where(*filters)
            .order_by(Booking.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    return items, int(total or 0)


def mark_booking_task(session: Session, booking_id: str, task_id: str) -> None:
    booking = get_booking_by_id(session, booking_id)
    if booking is None:
        return
    booking.task_id = task_id
    session.commit()


def cancel_booking(session: Session, booking_id: str) -> None:
    booking = get_booking_by_id(session, booking_id)
    if booking is None:
        raise BookingNotFoundError(booking_id)
    if booking.status is not BookingStatus.PENDING:
        raise BookingCancellationNotAllowedError(booking_id)

    session.delete(booking)
    session.commit()
