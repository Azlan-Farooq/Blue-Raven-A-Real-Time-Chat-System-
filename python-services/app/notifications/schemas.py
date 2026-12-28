from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StrictBool


class Preferences(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email_enabled: StrictBool
    webhook_enabled: StrictBool


class Pointer(BaseModel):
    id: UUID
    room_id: int
    message_id: int
    read: bool
    created_at: datetime


class PointerPage(BaseModel):
    items: list[Pointer]
    next_cursor: str | None
