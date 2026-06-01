from __future__ import annotations

from src.Plan.models.contracts import PlanRequest
from src.Plan.utils.io import ensure_dir
from src.runtime.run_context import RunContext

from .config import MainConfig
from .models import MainPlanContext, MainTaskRequest


class MainContextBuilder:
    def __init__(self, *, config: MainConfig, run_context: RunContext) -> None:
        self.config = config
        self.run_context = run_context

    def build_plan_context(self, task: MainTaskRequest) -> MainPlanContext:
        main_output_dir = self.run_context.main_dir / f"task_{task.task_no:04d}"
        plan_output_dir = self.run_context.plan_dir / f"task_{task.task_no:04d}"
        ensure_dir(main_output_dir)
        ensure_dir(plan_output_dir)
        return MainPlanContext(
            task_no=task.task_no,
            start_lab_state_path=self.config.start_lab_state_path,
            terminate_lab_state_path=self.config.terminate_lab_state_path,
            api_domain_path=self.config.api_domain_path,
            safety_rules_path=self.config.safety_rules_path,
            main_output_dir=main_output_dir,
            plan_output_dir=plan_output_dir,
        )

    @staticmethod
    def to_plan_request(task: MainTaskRequest, context: MainPlanContext) -> PlanRequest:
        return PlanRequest(
            task_no=task.task_no,
            protocol_text=task.protocol_text,
            start_lab_state_path=context.start_lab_state_path,
            terminate_lab_state_path=context.terminate_lab_state_path,
            api_domain_path=context.api_domain_path,
            safety_rules_path=context.safety_rules_path,
            output_dir=context.plan_output_dir,
        )
