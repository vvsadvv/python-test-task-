import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.api.dependencies import (
    enforce_create_booking_rate_limit,
    get_app_settings,
    get_db_session,
)
from app.core.config import Settings
from app.db.models import BookingStatus
from app.schemas.booking import BookingCreate, BookingListResponse, BookingRead
from app.services.bookings import (
    BookingCancellationNotAllowedError,
    BookingNotFoundError,
    cancel_booking,
    create_booking_record,
    delete_booking_record,
    get_booking_by_id,
    list_bookings,
    mark_booking_task,
)
from app.tasks.bookings import enqueue_booking_confirmation

router = APIRouter(prefix="/bookings", tags=["bookings"])
logger = logging.getLogger(__name__)

SessionDep = Annotated[Session, Depends(get_db_session)]
SettingsDep = Annotated[Settings, Depends(get_app_settings)]
StatusFilterQuery = Annotated[BookingStatus | None, Query(alias="status")]
PageQuery = Annotated[int, Query(ge=1)]
PageSizeQuery = Annotated[int | None, Query(ge=1)]


@router.post(
    "",
    response_model=BookingRead,
    response_model_by_alias=True,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(enforce_create_booking_rate_limit)],
)
def create_booking(
    payload: BookingCreate,
    session: SessionDep,
) -> BookingRead:
    booking = create_booking_record(session, payload)

    try:
        async_result = enqueue_booking_confirmation(booking.id)
        mark_booking_task(session, booking.id, async_result.id)
    except Exception as exc:
        delete_booking_record(session, booking)
        logger.exception(
            "Failed to dispatch booking confirmation task",
            extra={"event": "booking_task_dispatch_failed", "booking_id": booking.id},
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Booking could not be queued for background processing.",
        ) from exc

    return booking


@router.get(
    "/{booking_id}",
    response_model=BookingRead,
    response_model_by_alias=True,
)
def get_booking(
    booking_id: str,
    session: SessionDep,
) -> BookingRead:
    booking = get_booking_by_id(session, booking_id)
    if booking is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found."
        )

    return booking


@router.get("", response_model=BookingListResponse, response_model_by_alias=True)
def get_bookings(
    session: SessionDep,
    settings: SettingsDep,
    status_filter: StatusFilterQuery = None,
    page: PageQuery = 1,
    page_size: PageSizeQuery = None,
) -> BookingListResponse:
    effective_page_size = min(
        page_size or settings.default_page_size, settings.max_page_size
    )
    items, total = list_bookings(
        session=session,
        status_filter=status_filter,
        page=page,
        page_size=effective_page_size,
    )
    return BookingListResponse(
        items=items,
        page=page,
        page_size=effective_page_size,
        total=total,
    )


@router.delete("/{booking_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_booking(
    booking_id: str,
    session: SessionDep,
) -> Response:
    try:
        cancel_booking(session, booking_id)
    except BookingNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Booking not found."
        ) from exc
    except BookingCancellationNotAllowedError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Only pending bookings can be cancelled.",
        ) from exc

    return Response(status_code=status.HTTP_204_NO_CONTENT)
