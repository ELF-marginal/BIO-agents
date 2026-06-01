from __future__ import annotations

from pathlib import Path

from src.Plan.plan_agent import PlanAgent
from src.runtime.run_context import RunContext

from .config import load_config
from .context_builder import MainContextBuilder
from .interface import MainAgentInterface, Message
from .models import MainPlanContext
from .run_logger import MainRunLogger
from .schema_adapter import (
    plan_result_to_websocket_message,
    robot_feedback_to_main_feedback,
    websocket_plan_to_main_task,
)


class MainAgent(MainAgentInterface):
    """Main orchestrator between websocket transport and internal agents."""

    def __init__(self, *, run_context: RunContext | None = None) -> None:
        self.project_root = Path(__file__).resolve().parents[2]
        if run_context is None:
            from src.runtime.run_context import create_server_run_context

            run_context = create_server_run_context(self.project_root)
        self.run_context = run_context
        self.config = load_config(self.project_root)
        self.context_builder = MainContextBuilder(config=self.config, run_context=self.run_context)
        self.logger = MainRunLogger(enabled=self.config.save_main_events)
        self.plan_agent = PlanAgent(project_root=self.project_root)

    async def handle_plan_request(self, message: Message) -> Message:
        task = websocket_plan_to_main_task(message)
        context: MainPlanContext | None = None
        try:
            if not self.config.plan_enabled:
                raise RuntimeError("Plan agent is disabled by configs/main.yaml")

            context = self.context_builder.build_plan_context(task)
            self.logger.log_plan_start(task=task, context=context)
            plan_request = self.context_builder.to_plan_request(task, context)
            plan_result = await self.plan_agent.plan(plan_request)
            response = plan_result_to_websocket_message(
                source_message=message,
                task=task,
                plan_result=plan_result,
            )
            self.logger.log_plan_success(
                context=context,
                plan_result=plan_result,
                websocket_response=response,
            )
            return response
        except Exception as exc:
            self.logger.log_error(context=context, error=exc, extra={"message_type": "plan"})
            raise

    async def handle_robot_error(self, message: Message) -> Message | None:
        feedback = robot_feedback_to_main_feedback(message)
        output_dir = self.run_context.main_dir / f"task_{feedback.task_no:04d}"
        output_dir.mkdir(parents=True, exist_ok=True)
        self.logger.log_feedback(feedback=feedback, output_dir=output_dir)
        return None

    async def handle_robot_success(self, message: Message) -> Message | None:
        feedback = robot_feedback_to_main_feedback(message)
        output_dir = self.run_context.main_dir / f"task_{feedback.task_no:04d}"
        output_dir.mkdir(parents=True, exist_ok=True)
        self.logger.log_feedback(feedback=feedback, output_dir=output_dir)
        return None
