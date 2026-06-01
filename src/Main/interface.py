from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


Message = dict[str, Any]


class MainAgentInterface(ABC):
    """Stable boundary between websocket transport and the multi-agent system."""

    async def handle_message(self, message: Message) -> Message | None:
        message_type = message.get("type")
        if message_type == "plan":
            return await self.handle_plan_request(message)
        if message_type == "error":
            return await self.handle_robot_error(message)
        if message_type == "success":
            return await self.handle_robot_success(message)
        return await self.handle_unknown_message(message)

    @abstractmethod
    async def handle_plan_request(self, message: Message) -> Message:
        """Build a plan response for a robot plan request."""

    @abstractmethod
    async def handle_robot_error(self, message: Message) -> Message | None:
        """Handle robot execution error feedback."""

    @abstractmethod
    async def handle_robot_success(self, message: Message) -> Message | None:
        """Handle robot execution success feedback."""

    async def handle_unknown_message(self, message: Message) -> Message | None:
        return None
