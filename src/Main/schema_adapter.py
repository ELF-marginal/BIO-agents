from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from src.Plan.models.contracts import PlanResult

from .models import MainFeedback, MainTaskRequest, Message


def websocket_plan_to_main_task(message: Message) -> MainTaskRequest:
    payload = message.get("payload", {})
    if not isinstance(payload, dict):
        raise RuntimeError("payload must be an object")
    task_no = int(payload.get("task_no", 1))
    protocol_text = str(payload.get("protocol_text", ""))
    if not protocol_text.strip():
        raise RuntimeError("payload.protocol_text is required")
    return MainTaskRequest(
        task_no=task_no,
        request_id=str(message.get("request_id", "")),
        protocol_text=protocol_text,
        source_message=message,
    )


def plan_result_to_websocket_message(
    *,
    source_message: Message,
    task: MainTaskRequest,
    plan_result: PlanResult,
) -> Message:
    return {
        "version": source_message.get("version", "1.0"),
        "request_id": task.request_id,
        "type": "plan",
        "timestamp": _utc_now(),
        "payload": plan_result_to_websocket_payload(task.task_no, plan_result),
        "options": {},
    }


def plan_result_to_websocket_payload(task_no: int, plan_result: PlanResult) -> Message:
    workflow = [
        {
            "API_no": index,
            "API_name": call.api,
            "args": call.args,
        }
        for index, call in enumerate(plan_result.workflow.api_calls, start=1)
    ]
    return {
        "task_no": task_no,
        "sum_API": len(workflow),
        "workflow": workflow,
    }


def robot_feedback_to_main_feedback(message: Message) -> MainFeedback:
    payload = message.get("payload", {})
    payload = payload if isinstance(payload, dict) else {}
    return MainFeedback(
        task_no=int(payload.get("task_no", 0)),
        request_id=str(message.get("request_id", "")),
        feedback_type=str(message.get("type", "unknown")),
        payload=payload,
    )


def plan_result_summary(plan_result: PlanResult) -> dict[str, Any]:
    return {
        "task_no": plan_result.task_no,
        "api_count": len(plan_result.workflow.api_calls),
        "workflow_id": plan_result.workflow.workflow_id,
        "diagnostics": plan_result.diagnostics,
        "output_files": plan_result.output_files,
    }


def _utc_now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")
