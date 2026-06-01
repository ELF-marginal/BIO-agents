from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


Message = dict[str, Any]


@dataclass(frozen=True)
class MainTaskRequest:
    task_no: int
    request_id: str
    protocol_text: str
    source_message: Message


@dataclass(frozen=True)
class MainPlanContext:
    task_no: int
    start_lab_state_path: Path
    terminate_lab_state_path: Path
    api_domain_path: Path
    safety_rules_path: Path
    main_output_dir: Path
    plan_output_dir: Path


@dataclass
class MainTaskResult:
    task_request: MainTaskRequest
    plan_context: MainPlanContext
    websocket_response: Message
    diagnostics: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class MainFeedback:
    task_no: int
    request_id: str
    feedback_type: str
    payload: Message
