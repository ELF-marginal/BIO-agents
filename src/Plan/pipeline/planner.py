from __future__ import annotations

from pathlib import Path
from typing import Any
from uuid import uuid4

from src.Plan.llm_plan_client import LLMPlanClient
from src.Plan.models.contracts import PlanRequest, PlanResult, ProtocolInput, Workflow
from src.Plan.pipeline.grounder import run_grounder
from src.Plan.pipeline.parser import run_parser
from src.Plan.pipeline.repair import run_repair
from src.Plan.pipeline.validator import run_validator
from src.Plan.utils.io import dump_json, ensure_dir


async def run_plan_pipeline(
    *,
    request: PlanRequest,
    config: dict[str, Any],
    project_root: Path,
) -> PlanResult:
    ensure_dir(request.output_dir)
    dump_json(
        request.output_dir / "main_plan_context.json",
        {
            "task_no": request.task_no,
            "start_lab_state_path": str(request.start_lab_state_path),
            "terminate_lab_state_path": str(request.terminate_lab_state_path),
            "api_domain_path": str(request.api_domain_path),
            "safety_rules_path": str(request.safety_rules_path),
        },
    )
    dump_json(request.output_dir / "plan_config_snapshot.json", config)

    protocol = ProtocolInput(
        protocol_id=f"task_{request.task_no}_{uuid4().hex[:8]}",
        title=f"Task {request.task_no}",
        source="main_agent",
        raw_text=request.protocol_text,
    )
    dump_json(request.output_dir / "protocol_input.json", protocol.model_dump())

    llm_client = LLMPlanClient(config=config, output_dir=request.output_dir)
    plan_config = config.get("plan", {})

    if not bool(plan_config.get("parser_enabled", True)):
        raise RuntimeError("parser_enabled must be true for PlanAgent to build a workflow")
    parser_result = await run_parser(
        protocol=protocol,
        config=config,
        project_root=project_root,
        output_dir=request.output_dir,
        llm_client=llm_client,
    )
    parsed = parser_result["parsed"]

    if not bool(plan_config.get("grounder_enabled", True)):
        raise RuntimeError("grounder_enabled must be true for PlanAgent to build a workflow")
    grounder_result = await run_grounder(
        parsed_protocol=parsed,
        config=config,
        project_root=project_root,
        output_dir=request.output_dir,
        llm_client=llm_client,
        api_domain_path=request.api_domain_path,
        start_lab_state_path=request.start_lab_state_path,
        terminate_lab_state_path=request.terminate_lab_state_path,
        safety_rules_path=request.safety_rules_path,
    )
    workflow: Workflow = grounder_result["workflow"]

    validator_enabled = bool(plan_config.get("validator_enabled", False))
    validation_result = run_validator(
        workflow=workflow,
        enabled=validator_enabled,
        output_dir=request.output_dir,
        api_domain_path=request.api_domain_path,
        start_lab_state_path=request.start_lab_state_path,
        safety_rules_path=request.safety_rules_path,
        stop_on_error=bool(config.get("validator", {}).get("stop_on_error", False)),
    )

    repair_result = await run_repair(
        workflow=workflow,
        parsed_protocol=parsed,
        protocol_text=request.protocol_text,
        validation_result=validation_result,
        config=config,
        project_root=project_root,
        output_dir=request.output_dir,
        llm_client=llm_client,
        repair_enabled=bool(plan_config.get("repair_enabled", False)),
        validator_enabled=validator_enabled,
        api_domain_path=request.api_domain_path,
        start_lab_state_path=request.start_lab_state_path,
        safety_rules_path=request.safety_rules_path,
    )
    workflow = Workflow.model_validate(repair_result["workflow"])

    dump_json(request.output_dir / "workflow.json", workflow.model_dump())
    summary = {
        "task_no": request.task_no,
        "workflow_id": workflow.workflow_id,
        "api_count": len(workflow.api_calls),
        "parser_enabled": True,
        "grounder_enabled": True,
        "validator_enabled": validator_enabled,
        "repair_enabled": bool(plan_config.get("repair_enabled", False)),
        "validation_valid": validation_result.get("valid", True),
        "repair_skipped_reason": repair_result.get("skipped_reason"),
    }
    dump_json(request.output_dir / "summary.json", summary)
    return PlanResult(
        task_no=request.task_no,
        workflow=workflow,
        output_files=_collect_output_files(request.output_dir),
        diagnostics=summary,
    )


def _collect_output_files(output_dir: Path) -> dict[str, str]:
    return {
        path.stem: str(path)
        for path in sorted(output_dir.glob("*.json"))
        if path.is_file()
    }
