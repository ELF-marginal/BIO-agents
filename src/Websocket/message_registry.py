from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml


@dataclass
class MessageSpec:
    message_type: str
    direction: str
    schema_path: Path
    handler: str | None = None


@dataclass
class WebsocketConfig:
    root_dir: Path
    host: str
    port: int
    path: str
    max_message_size: int
    version: str
    envelope_schema_path: Path
    save_messages: bool
    save_dir: Path
    incoming: dict[str, MessageSpec]
    outgoing: dict[str, MessageSpec]


def load_config(config_path: Path) -> WebsocketConfig:
    root_dir = config_path.resolve().parents[1]
    raw = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}

    server = raw.get("server", {})
    protocol = raw.get("protocol", {})
    logging = raw.get("logging", {})

    incoming = _load_specs(root_dir, raw.get("messages", {}))
    outgoing = _load_specs(root_dir, raw.get("outgoing_messages", {}))

    return WebsocketConfig(
        root_dir=root_dir,
        host=server.get("host", "127.0.0.1"),
        port=int(server.get("port", 8765)),
        path=server.get("path", "/ws"),
        max_message_size=int(server.get("max_message_size", 1048576)),
        version=protocol.get("version", "1.0"),
        envelope_schema_path=root_dir / protocol.get(
            "envelope_schema", "schemas/Websocket/envelope.schema.json"
        ),
        save_messages=bool(logging.get("save_messages", False)),
        save_dir=root_dir / logging.get("save_dir", "runs/Websocket/messages"),
        incoming=incoming,
        outgoing=outgoing,
    )


def _load_specs(root_dir: Path, raw_specs: dict[str, Any]) -> dict[str, MessageSpec]:
    specs: dict[str, MessageSpec] = {}
    for message_type, raw_spec in raw_specs.items():
        specs[message_type] = MessageSpec(
            message_type=message_type,
            direction=raw_spec["direction"],
            schema_path=root_dir / raw_spec["schema"],
            handler=raw_spec.get("handler"),
        )
    return specs
