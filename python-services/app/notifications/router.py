from uuid import UUID

from fastapi import APIRouter

from app.history.router import Cursor, Limit, Token
from app.notifications import service
from app.notifications.schemas import PointerPage, Preferences

router = APIRouter(prefix="/api/notifications", tags=["notifications"])


@router.get("/preferences", response_model=Preferences)
def prefs(token: Token):
    return service.preferences(token)


@router.put("/preferences", response_model=Preferences)
def prefs_update(body: Preferences, token: Token):
    return service.preferences(token, body)


@router.get("", response_model=PointerPage)
def pointers(token: Token, limit: Limit = 50, cursor: Cursor = None):
    return service.list_pointers(token, limit, cursor)


@router.post("/{id}/read")
def mark_read(id: UUID, token: Token):
    return service.mark_read(token, id)
