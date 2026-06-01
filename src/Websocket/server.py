from __future__ import annotations

from pathlib import Path
from typing import Any

import websockets

from src.Main.main_agent import MainAgent
from src.runtime.run_context import create_server_run_context

from .connection import RobotConnection
from .message_registry import load_config
from .message_router import MessageRouter
from .validator import MessageValidator


class WebsocketServer:
    def __init__(self, config_path: Path | None = None) -> None:
        if config_path is None:
            config_path = Path(__file__).resolve().parents[2] / "configs" / "websocket.yaml"
        self.config = load_config(config_path)
        self.run_context = create_server_run_context(self.config.root_dir)
        self.config.save_dir = self.run_context.websocket_dir / "messages"
        self.validator = MessageValidator(self.config)
        self.main_agent = MainAgent(run_context=self.run_context)
        self.router = MessageRouter(
            config=self.config,
            main_agent=self.main_agent,
            validator=self.validator,
        )
        self.connection = RobotConnection(config=self.config, router=self.router)
        self._active_websocket: Any | None = None

    async def serve_forever(self) -> None:
        print(
            f"Websocket server listening on "
            f"ws://{self.config.host}:{self.config.port}{self.config.path}"
        )
        print(f"Run output directory: {self.run_context.run_root}")
        async with websockets.serve(
            self._handle_connection,
            self.config.host,
            self.config.port,
            max_size=self.config.max_message_size,
        ):
            await _wait_forever()

    async def _handle_connection(self, websocket: Any, *_args: Any) -> None:
        if self._active_websocket is not None:
            await websocket.close(code=1013, reason="Robot already connected")
            return

        self._active_websocket = websocket
        try:
            await self.connection.handle(websocket)
        finally:
            self._active_websocket = None


async def _wait_forever() -> None:
    import asyncio

    await asyncio.Future()
