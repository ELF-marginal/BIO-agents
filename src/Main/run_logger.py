from __future__ import annotations

from typing import Any

from src.Plan.models.contracts import PlanResult
from src.Plan.utils.io import dump_json

from .models import MainFeedback, MainPlanContext, MainTaskRequest, Message
from .schema_adapter import plan_result_summary


class MainRunLogger:
    def __init__(self, *, enabled: bool) -> None:
        self.enabled = enabled

    def log_plan_start(self, *, task: MainTaskRequest, context: MainPlanContext) -> None:
        if not self.enabled:
            return
        dump_json(context.main_output_dir / "websocket_request.json", task.source_message)
        dump_json(
            context.main_output_dir / "main_task_request.json",
            {
                "task_no": task.task_no,
                "request_id": task.request_id,
                "protocol_text": task.protocol_text,
            },
        )
        dump_json(
            context.main_output_dir / "plan_context.json",
            {
                "task_no": context.task_no,
                "start_lab_state_path": str(context.start_lab_state_path),
                "terminate_lab_state_path": str(context.terminate_lab_state_path),
                "api_domain_path": str(context.api_domain_path),
                "safety_rules_path": str(context.safety_rules_path),
                "main_output_dir": str(context.main_output_dir),
                "plan_output_dir": str(context.plan_output_dir),
            },
        )

    def log_plan_success(
        self,
        *,
        context: MainPlanContext,
        plan_result: PlanResult,
        websocket_response: Message,
    ) -> None:
        if not self.enabled:
            return
        dump_json(context.main_output_dir / "plan_result_summary.json", plan_result_summary(plan_result))
        dump_json(context.main_output_dir / "websocket_response.json", websocket_response)

    def log_error(self, *, context: MainPlanContext | None, error: Exception, extra: dict[str, Any] | None = None) -> None:
        if not self.enabled or context is None:
            return
        dump_json(
            context.main_output_dir / "error.json",
            {
                "error_type": type(error).__name__,
                "message": str(error),
                "extra": extra or {},
            },
        )

    def log_feedback(self, *, feedback: MainFeedback, output_dir: Any) -> None:
        if not self.enabled:
            return
        dump_json(
            output_dir / f"{feedback.feedback_type}_feedback.json",
            {
                "task_no": feedback.task_no,
                "request_id": feedback.request_id,
                "feedback_type": feedback.feedback_type,
                "payload": feedback.payload,
            },
        )
