from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.Websocket.server import WebsocketServer


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Start the Agent websocket server.")
    parser.add_argument(
        "--config",
        type=Path,
        default=PROJECT_ROOT / "configs" / "websocket.yaml",
        help="Path to websocket.yaml.",
    )
    return parser.parse_args()


async def main() -> None:
    args = parse_args()
    server = WebsocketServer(config_path=args.config)
    await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
