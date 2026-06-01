from __future__ import annotations

import argparse
import asyncio
import json
from datetime import UTC, datetime
from uuid import uuid4

import websockets


def utc_now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def build_plan_request(protocol_text: str) -> dict:
    return {
        "version": "1.0",
        "request_id": str(uuid4()),
        "type": "plan",
        "timestamp": utc_now(),
        "payload": {
            "task_no": 1,
            "protocol_text": protocol_text,
        },
        "options": {},
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Send one plan request to the websocket server.")
    parser.add_argument("--uri", default="ws://127.0.0.1:8765/ws")
    parser.add_argument("--protocol-text", default="Test protocol text.")
    return parser.parse_args()


async def main() -> None:
    args = parse_args()
    message = build_plan_request(args.protocol_text)
    async with websockets.connect(args.uri) as websocket:
        await websocket.send(json.dumps(message, ensure_ascii=False))
        response = await websocket.recv()
        print(response)


if __name__ == "__main__":
    asyncio.run(main())
