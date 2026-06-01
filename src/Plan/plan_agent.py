from __future__ import annotations

from pathlib import Path

from src.Plan.models.contracts import PlanRequest, PlanResult
from src.Plan.pipeline.planner import run_plan_pipeline
from src.Plan.utils.config import load_plan_config


class PlanAgent:
    def __init__(self, *, project_root: Path) -> None:
        self.project_root = project_root

    async def plan(self, request: PlanRequest) -> PlanResult:
        config = load_plan_config(self.project_root)
        return await run_plan_pipeline(
            request=request,
            config=config,
            project_root=self.project_root,
        )
