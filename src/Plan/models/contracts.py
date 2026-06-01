from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field


class ProtocolInput(BaseModel):
    protocol_id: str
    title: str = "Untitled Protocol"
    source: str = "main_agent"
    raw_text: str


class ParsedStep(BaseModel):
    step_id: str
    raw_text: str
    action: str
    entities: dict[str, Any] = Field(default_factory=dict)
    parameters: dict[str, Any] = Field(default_factory=dict)


class ParsedProtocol(BaseModel):
    protocol_id: str
    steps: list[ParsedStep]


class ApiCall(BaseModel):
    call_id: str
    api: str
    args: dict[str, Any] = Field(default_factory=dict)
    source_step_id: str | None = None


class Workflow(BaseModel):
    workflow_id: str
    protocol_id: str
    api_calls: list[ApiCall]


@dataclass(frozen=True)
class PlanRequest:
    task_no: int
    protocol_text: str
    start_lab_state_path: Path
    terminate_lab_state_path: Path
    api_domain_path: Path
    safety_rules_path: Path
    output_dir: Path


@dataclass
class PlanResult:
    task_no: int
    workflow: Workflow
    output_files: dict[str, str] = field(default_factory=dict)
    diagnostics: dict[str, Any] = field(default_factory=dict)
