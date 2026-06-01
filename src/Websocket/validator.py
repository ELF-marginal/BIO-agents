from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator, RefResolver

from .errors import MessageValidationError, UnknownMessageTypeError
from .message_registry import MessageSpec, WebsocketConfig


Message = dict[str, Any]


class MessageValidator:
    def __init__(self, config: WebsocketConfig) -> None:
        self.config = config
        self._schema_cache: dict[Path, Draft202012Validator] = {}
        self._envelope_validator = self._load_validator(config.envelope_schema_path)

    def validate_incoming(self, message: Message) -> MessageSpec:
        self._validate_with(self._envelope_validator, message)
        message_type = str(message.get("type", ""))
        spec = self.config.incoming.get(message_type)
        if spec is None:
            raise UnknownMessageTypeError(f"Unknown incoming message type: {message_type}")
        self._validate_with(self._load_validator(spec.schema_path), message)
        return spec

    def validate_outgoing(self, message: Message) -> MessageSpec | None:
        self._validate_with(self._envelope_validator, message)
        message_type = str(message.get("type", ""))
        spec = self.config.outgoing.get(message_type)
        if spec is None:
            return None
        self._validate_with(self._load_validator(spec.schema_path), message)
        return spec

    def _load_validator(self, schema_path: Path) -> Draft202012Validator:
        schema_path = schema_path.resolve()
        cached = self._schema_cache.get(schema_path)
        if cached is not None:
            return cached

        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        resolver = RefResolver(base_uri=schema_path.parent.as_uri() + "/", referrer=schema)
        validator = Draft202012Validator(schema, resolver=resolver)
        self._schema_cache[schema_path] = validator
        return validator

    @staticmethod
    def _validate_with(validator: Draft202012Validator, message: Message) -> None:
        errors = sorted(validator.iter_errors(message), key=lambda item: item.path)
        if not errors:
            return
        first = errors[0]
        location = ".".join(str(part) for part in first.path) or "<root>"
        raise MessageValidationError(f"{location}: {first.message}")
