from __future__ import annotations


class WebsocketProtocolError(Exception):
    """Base error for websocket protocol handling."""


class InvalidJsonError(WebsocketProtocolError):
    """Incoming websocket frame is not valid JSON."""


class UnknownMessageTypeError(WebsocketProtocolError):
    """Incoming message type is not registered."""


class MessageValidationError(WebsocketProtocolError):
    """Incoming or outgoing message failed schema validation."""
