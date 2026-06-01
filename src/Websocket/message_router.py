from __future__ import annotations

from typing import Any

from src.Main.interface import MainAgentInterface

from .envelope import ensure_envelope_defaults
from .errors import WebsocketProtocolError
from .message_registry import WebsocketConfig
from .validator import MessageValidator


Message = dict[str, Any]


class MessageRouter:
    def __init__(
        self,
        *,
        config: WebsocketConfig,
        main_agent: MainAgentInterface,
        validator: MessageValidator,
    ) -> None:
        self.config = config
        self.main_agent = main_agent
        self.validator = validator

    async def route(self, message: Message) -> Message | None:
        spec = self.validator.validate_incoming(message)
        response = await self._dispatch(spec.handler, message)
        if response is None:
            return None

        ensure_envelope_defaults(response, self.config.version)
        self.validator.validate_outgoing(response)
        return response

    async def _dispatch(self, handler_name: str | None, message: Message) -> Message | None:
        if handler_name:
            handler = getattr(self.main_agent, handler_name, None)
            if handler is None or not callable(handler):
                raise WebsocketProtocolError(f"Main agent handler not found: {handler_name}")
            return await handler(message)
        return await self.main_agent.handle_message(message)
