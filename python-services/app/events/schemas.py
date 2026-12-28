from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, Field, StrictBool, model_validator

from app.security.contracts import ID, Contract


class MessageData(Contract):
    id: ID
    room_id: ID
    sender_id: ID
    content: str = Field(max_length=16384)
    timestamp: AwareDatetime

    @model_validator(mode="after")
    def byte_limit(self):
        if len(self.content.encode()) > 16384 or "\x00" in self.content:
            raise ValueError("Invalid message size or NUL")
        return self


class Deleted(Contract):
    room_id: ID


class Login(Contract):
    user_id: ID
    occurred_at: AwareDatetime


class Account(Contract):
    user_id: ID
    active: StrictBool
    version: Annotated[int, Field(strict=True, ge=0)]


class Membership(Contract):
    room_id: ID
    user_id: ID
    operation: Literal["added", "removed", "updated"]
    version: Annotated[int, Field(strict=True, ge=0)]


class Aggregate(Contract):
    kind: Literal["room", "user"]
    id: ID


class Envelope(Contract):
    event_id: UUID
    schema_version: Literal[1]
    type: Literal[
        "message.created", "room.deleted", "user.login", "account.status_changed", "membership.changed"
    ]
    occurred_at: AwareDatetime
    aggregate: Aggregate
    data: dict

    def payload(self):
        model = {
            "message.created": MessageData,
            "room.deleted": Deleted,
            "user.login": Login,
            "account.status_changed": Account,
            "membership.changed": Membership,
        }[self.type]
        payload = model.model_validate(self.data)
        kind = "room" if hasattr(payload, "room_id") else "user"
        if self.aggregate.kind != kind or self.aggregate.id != getattr(payload, f"{kind}_id"):
            raise ValueError("Aggregate mismatch")
        return payload
