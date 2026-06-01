from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .envelope import build_error_message
from .errors import InvalidJsonError, WebsocketProtocolError
from .message_registry import WebsocketConfig
from .message_router import MessageRouter


Message = dict[str, Any]


class RobotConnection:
    def __init__(self, *, config: WebsocketConfig, router: MessageRouter) -> None:
        self.config = config
        self.router = router

    async def handle(self, websocket: Any) -> None:
        async for raw_message in websocket:
            request_id: str | None = None
            try:
                message = self._decode(raw_message)
                request_id = str(message.get("request_id", "")) or None
                await self._save_message(message, "in")

                response = await self.router.route(message)
                if response is not None:
                    await self._send(websocket, response)
            except WebsocketProtocolError as exc:
                error_message = build_error_message(
                    request_id=request_id,
                    detail=str(exc),
                    version=self.config.version,
                )
                await self._send(websocket, error_message)
            except Exception as exc:
                error_message = build_error_message(
                    request_id=request_id,
                    detail=f"Internal server error: {exc}",
                    version=self.config.version,
                    error_type="internal_error",
                )
                await self._send(websocket, error_message)

    @staticmethod
    def _decode(raw_message: str | bytes) -> Message:
        if isinstance(raw_message, bytes):
            raw_message = raw_message.decode("utf-8")
        try:
            parsed = json.loads(raw_message)
        except json.JSONDecodeError as exc:
            raise InvalidJsonError(str(exc)) from exc
        if not isinstance(parsed, dict):
            raise InvalidJsonError("Message must be a JSON object")
        return parsed

    async def _send(self, websocket: Any, message: Message) -> None:
        await self._save_message(message, "out")
        await websocket.send(json.dumps(message, ensure_ascii=False))

    async def _save_message(self, message: Message, direction: str) -> None:
        if not self.config.save_messages:
            return
        self.config.save_dir.mkdir(parents=True, exist_ok=True)
        request_id = str(message.get("request_id", "no_request_id"))
        message_type = str(message.get("type", "unknown"))
        path = _next_message_path(self.config.save_dir, request_id, direction, message_type)
        path.write_text(json.dumps(message, ensure_ascii=False, indent=2), encoding="utf-8")


def _next_message_path(save_dir: Path, request_id: str, direction: str, message_type: str) -> Path:
    prefix = f"{request_id}_{direction}_{message_type}"
    index = 1
    while True:
        path = save_dir / f"{prefix}_{index:04d}.json"
        if not path.exists():
            return path
        index += 1
