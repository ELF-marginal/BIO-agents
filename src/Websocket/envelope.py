from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import uuid4


Message = dict[str, Any]


def utc_now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def ensure_envelope_defaults(message: Message, version: str) -> Message:
    message.setdefault("version", version)
    message.setdefault("request_id", str(uuid4()))
    message.setdefault("timestamp", utc_now())
    message.setdefault("options", {})
    return message


def build_error_message(
    *,
    request_id: str | None,
    detail: str,
    version: str,
    error_type: str = "protocol_error",
) -> Message:
    return {
        "version": version,
        "request_id": request_id or str(uuid4()),
        "type": "error",
        "timestamp": utc_now(),
        "payload": {
            "task_no": 0,
            "error_API_no": 0,
            "error_type": error_type,
            "detail": detail,
        },
        "options": {},
    }
