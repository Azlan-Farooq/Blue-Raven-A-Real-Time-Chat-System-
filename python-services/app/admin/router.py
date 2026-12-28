from typing import Annotated

from fastapi import APIRouter, Header, Request

from app.admin import service
from app.admin.schemas import UpdateUser
from app.analytics.schemas import Stats
from app.analytics.service import aggregate
from app.history.router import Cursor, End, Limit, Room, Start, Token
from app.security.contracts import User, UserPage

router = APIRouter(prefix="/api/admin", tags=["administration"])


@router.get("/stats", response_model=Stats)
def stats(token: Token, start: Start = None, end: End = None):
    return aggregate(token, start, end)


@router.get("/rooms/{roomId}/stats", response_model=Stats)
def room_stats(roomId: Room, token: Token, start: Start = None, end: End = None):
    return aggregate(token, start, end, roomId)


@router.get("/users", response_model=UserPage)
def users(token: Token, limit: Limit = 50, cursor: Cursor = None):
    return service.users(token, limit, cursor)


@router.patch("/users/{id}", response_model=User)
def update(
    id: Room,
    body: UpdateUser,
    request: Request,
    token: Token,
    key: Annotated[
        str, Header(alias="Idempotency-Key", min_length=16, max_length=128, pattern=r"^[A-Za-z0-9._-]+$")
    ],
):
    return service.update(token, id, body.active, key, request.state.request_id)
