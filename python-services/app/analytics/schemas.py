from datetime import datetime

from pydantic import BaseModel


class Volume(BaseModel):
    period: datetime
    message_count: int


class Stats(BaseModel):
    message_count: int
    distinct_senders: int
    successful_logins: int | None = None
    active_registered_users: int | None = None
    notification_states: dict[str, int] | None = None
    fanout_failed: int | None = None
    quarantined_events: int | None = None
    daily_volume: list[Volume]
    weekly_volume: list[Volume]
    window: dict[str, datetime]
    projection_as_of: datetime | None
    history_may_lag: bool = True
