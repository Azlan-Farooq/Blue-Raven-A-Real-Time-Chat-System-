from typing import Annotated, Literal, Protocol
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StrictBool

ID = Annotated[int, Field(strict=True, gt=0, le=9223372036854775807)]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Decision(Contract):
    subject_id: ID
    allowed: StrictBool
    role: Literal["member", "room_admin", "system_admin"]
    authz_version: Annotated[int, Field(strict=True, ge=0)]
    valid_until: AwareDatetime
    reason_code: str


class Eligibility(Contract):
    allowed: StrictBool
    verified_address: str | None = None
    reason: str


class User(Contract):
    id: ID
    username: str
    active: StrictBool
    created_at: AwareDatetime


class UserPage(Contract):
    items: list[User] = Field(max_length=100)
    next_cursor: str | None = None
    active_count: int = Field(ge=0)


class Recipients(Contract):
    items: list[ID] = Field(max_length=100)
    next_cursor: str | None = Field(default=None, max_length=2048)


class Lease(Contract):
    lease_id: UUID
    expires_at: AwareDatetime
    events: list[dict] = Field(max_length=100)


class Snapshot(Contract):
    epoch: str
    count: int = Field(ge=0)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    items: list[dict] = Field(max_length=100)
    next_cursor: str | None = Field(default=None, max_length=2048)


class GoPolicy(Protocol):
    def ready(self) -> None: ...

    def authorize(self, credential: str, action: str, room_id: int | None = None) -> Decision: ...
    def users(self, credential: str, limit: int, cursor: str | None) -> UserPage: ...
    def update_user(self, credential: str, user_id: int, active: bool, key: str, request_id: str) -> User: ...
    def eligibility(self, event_id: UUID, room_id: int, recipient_id: int) -> Eligibility: ...
    def recipients(self, room_id: int, cursor: str | None) -> Recipients: ...
    def lease(self, batch_size: int) -> Lease: ...
    def ack(self, lease_id: UUID, ids: list[UUID]) -> None: ...
    def snapshot(self, cursor: str | None) -> Snapshot: ...
