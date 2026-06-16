from datetime import UTC, datetime, timedelta

from app.db.models import Booking, BookingStatus


def make_payload(
    name: str = "Alice",
    service_type: str = "consultation",
    offset_minutes: int = 60,
) -> dict[str, str]:
    scheduled_at = datetime.now(UTC) + timedelta(minutes=offset_minutes)
    return {
        "name": name,
        "datetime": scheduled_at.isoformat(),
        "service_type": service_type,
    }


def test_create_and_get_booking(client) -> None:
    create_response = client.post("/bookings", json=make_payload())

    assert create_response.status_code == 201
    created = create_response.json()
    assert created["status"] == BookingStatus.PENDING.value
    assert created["name"] == "Alice"
    assert "datetime" in created

    get_response = client.get(f"/bookings/{created['id']}")

    assert get_response.status_code == 200
    fetched = get_response.json()
    assert fetched["id"] == created["id"]
    assert fetched["status"] == BookingStatus.PENDING.value


def test_list_bookings_supports_filtering_and_pagination(
    client, db_session_factory
) -> None:
    first_id = client.post("/bookings", json=make_payload(name="First")).json()["id"]
    second_id = client.post("/bookings", json=make_payload(name="Second")).json()["id"]
    third_id = client.post("/bookings", json=make_payload(name="Third")).json()["id"]

    with db_session_factory() as session:
        first = session.get(Booking, first_id)
        second = session.get(Booking, second_id)
        third = session.get(Booking, third_id)
        assert first is not None and second is not None and third is not None

        first.status = BookingStatus.CONFIRMED
        second.status = BookingStatus.FAILED
        session.commit()

    response = client.get("/bookings", params={"status": "pending", "page": 1, "page_size": 1})

    assert response.status_code == 200
    data = response.json()
    assert data["page"] == 1
    assert data["page_size"] == 1
    assert data["total"] == 1
    assert len(data["items"]) == 1
    assert data["items"][0]["id"] == third_id
    assert data["items"][0]["status"] == BookingStatus.PENDING.value


def test_delete_pending_booking_removes_record(client) -> None:
    booking_id = client.post("/bookings", json=make_payload()).json()["id"]

    delete_response = client.delete(f"/bookings/{booking_id}")
    get_response = client.get(f"/bookings/{booking_id}")

    assert delete_response.status_code == 204
    assert get_response.status_code == 404


def test_delete_non_pending_booking_returns_conflict(
    client, db_session_factory
) -> None:
    booking_id = client.post("/bookings", json=make_payload()).json()["id"]

    with db_session_factory() as session:
        booking = session.get(Booking, booking_id)
        assert booking is not None
        booking.status = BookingStatus.CONFIRMED
        session.commit()

    response = client.delete(f"/bookings/{booking_id}")

    assert response.status_code == 409
    assert response.json()["detail"] == "Only pending bookings can be cancelled."


def test_create_booking_rejects_past_datetime(client) -> None:
    response = client.post("/bookings", json=make_payload(offset_minutes=-15))

    assert response.status_code == 422


def test_create_booking_rate_limit_is_enforced(client) -> None:
    assert client.post("/bookings", json=make_payload(name="One")).status_code == 201
    assert client.post("/bookings", json=make_payload(name="Two")).status_code == 201
    assert client.post("/bookings", json=make_payload(name="Three")).status_code == 201

    response = client.post("/bookings", json=make_payload(name="Four"))

    assert response.status_code == 429
    retry_after = int(response.headers["Retry-After"])
    assert 1 <= retry_after <= 60


def test_create_booking_rolls_back_when_queue_dispatch_fails(
    client, db_session_factory, monkeypatch
) -> None:
    def raise_dispatch_error(_booking_id: str):
        raise RuntimeError("queue unavailable")

    monkeypatch.setattr(
        "app.api.routes.bookings.enqueue_booking_confirmation",
        raise_dispatch_error,
    )

    response = client.post("/bookings", json=make_payload())

    assert response.status_code == 503
    assert response.json()["detail"] == "Booking could not be queued for background processing."

    with db_session_factory() as session:
        assert session.query(Booking).count() == 0
