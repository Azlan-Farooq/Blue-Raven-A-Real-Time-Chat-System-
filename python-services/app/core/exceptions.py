from pydantic import BaseModel


class ErrorDetail(BaseModel):
    code: str
    message: str
    request_id: str


class ErrorEnvelope(BaseModel):
    error: ErrorDetail


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, headers=None):
        self.status = status
        self.code = code
        self.message = message
        self.headers = headers or {}


def unavailable():
    return ApiError(503, "dependency_unavailable", "Required dependency unavailable")


def missing():
    return ApiError(404, "room_unavailable", "Room or resource is unavailable")
