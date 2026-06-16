from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.db.models import BookingStatus


class BookingCreate(BaseModel):
    model_config = ConfigDict(populate_by_name=True, str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=255)
    scheduled_at: datetime = Field(alias="datetime")
    service_type: str = Field(min_length=1, max_length=100)

    @field_validator("scheduled_at")
    @classmethod
    def validate_scheduled_at(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("datetime must include timezone information.")
        if value <= datetime.now(UTC):
            raise ValueError("datetime must be in the future.")
        return value.astimezone(UTC)


class BookingRead(BaseModel):
    model_config = ConfigDict(from_attributes=True, populate_by_name=True)

    id: str
    name: str
    scheduled_at: datetime = Field(alias="datetime")
    service_type: str
    status: BookingStatus
    created_at: datetime
    updated_at: datetime
    processed_at: datetime | None


class BookingListResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    items: list[BookingRead]
    page: int
    page_size: int
    total: int
