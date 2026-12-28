from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Path, Query, Response

from app.history import service
from app.history.schemas import HistoryPage
from app.security.policy import credential

router = APIRouter(prefix="/api", tags=["history"])
Room = Annotated[int, Path(gt=0, le=9223372036854775807)]
Token = Annotated[str, Depends(credential)]
Limit = Annotated[int, Query(ge=1, le=100)]
Start = Annotated[datetime | None, Query(alias="from")]
End = Annotated[datetime | None, Query(alias="to")]
Cursor = Annotated[str | None, Query(max_length=4096)]


@router.get("/messages/{roomId}", response_model=HistoryPage)
def history(
    roomId: Room, token: Token, limit: Limit = 50, cursor: Cursor = None, start: Start = None, end: End = None
):
    return service.history(token, roomId, start, end, None, limit, cursor)


@router.get("/search", response_model=HistoryPage)
def search(
    token: Token,
    roomId: Annotated[int, Query(gt=0, le=9223372036854775807)],
    q: Annotated[str, Query(min_length=1, max_length=200)],
    limit: Limit = 50,
    cursor: Cursor = None,
    start: Start = None,
    end: End = None,
):
    return service.history(token, roomId, start, end, q, limit, cursor)


@router.get("/messages/{roomId}/export")
def export(
    roomId: Room, token: Token, format: Literal["json", "csv"] = "json", start: Start = None, end: End = None
):
    data = service.export(token, roomId, start, end, format)
    return Response(
        data,
        media_type="application/json" if format == "json" else "text/csv",
        headers={"Content-Disposition": f'attachment; filename="room-{roomId}.{format}"'},
    )
