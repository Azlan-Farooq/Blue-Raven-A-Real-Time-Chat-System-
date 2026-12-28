from datetime import datetime

from pydantic import BaseModel


class Message(BaseModel):
    id: int
    room_id: int
    sender_id: int
    content: str
    timestamp: datetime


class HistoryPage(BaseModel):
    items: list[Message]
    next_cursor: str | None
    projection_as_of: datetime | None
    history_may_lag: bool = True
