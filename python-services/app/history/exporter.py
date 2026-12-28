import csv
import io
import json

from app.core.exceptions import ApiError
from app.history.schemas import Message

MAX_ROWS = 5000
MAX_BYTES = 5 * 1024 * 1024


def safe_cell(value):
    if isinstance(value, str) and (
        value.startswith(("\t", "\r", "\n")) or value.lstrip().startswith(("=", "+", "-", "@"))
    ):
        return "'" + value
    return value


def encode_export(rows, fmt):
    out = io.BytesIO()

    def append(value):
        data = value.encode("utf-8")
        if out.tell() + len(data) > MAX_BYTES:
            raise ApiError(422, "export_too_large", "Narrow the date range (5 MiB maximum)")
        out.write(data)

    def csv_line(values):
        s = io.StringIO(newline="")
        csv.writer(s, quoting=csv.QUOTE_ALL).writerow([safe_cell(v) for v in values])
        return s.getvalue()

    append("[" if fmt == "json" else csv_line(["id", "room_id", "sender_id", "content", "timestamp"]))
    for i, row in enumerate(rows):
        if i >= MAX_ROWS:
            raise ApiError(422, "export_too_large", "Narrow the date range (5000 rows maximum)")
        item = Message.model_validate(dict(row)).model_dump(mode="json")
        if fmt == "json":
            append(("," if i else "") + json.dumps(item, ensure_ascii=False))
        else:
            append(csv_line(item.values()))
    if fmt == "json":
        append("]")
    return out.getvalue()
