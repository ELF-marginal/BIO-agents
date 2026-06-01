from __future__ import annotations

from pathlib import Path
from typing import Any

from src.Plan.llm_plan_client import LLMPlanClient
from src.Plan.models.contracts import ApiCall, ParsedProtocol, Workflow
from src.Plan.pipeline.validator import run_validator
from src.Plan.utils.config import load_yaml_mapping, resolve_project_path
from src.Plan.utils.io import dump_json
from src.Plan.utils.prompts import append_debug_prompt


async def run_repair(
    *,
    workflow: Workflow,
    parsed_protocol: ParsedProtocol,
    protocol_text: str,
    validation_result: dict[str, Any],
    config: dict[str, Any],
    project_root: Path,
    output_dir: Path,
    llm_client: LLMPlanClient,
    repair_enabled: bool,
    validator_enabled: bool,
    api_domain_path: Path,
    start_lab_state_path: Path,
    safety_rules_path: Path,
) -> dict[str, Any]:
    if not repair_enabled:
        return _skip(output_dir, "repair_disabled_by_config", workflow, validation_result)
    if not validator_enabled:
        return _skip(output_dir, "validator_disabled", workflow, validation_result)
    if validation_result.get("issue_count", 0) <= 0:
        return _skip(output_dir, "no_validation_errors", workflow, validation_result)

    repair_config = config.get("repair", {})
    current_workflow = workflow
    current_validation = validation_result
    rounds: list[dict[str, Any]] = []
    max_rounds = int(repair_config.get("max_repair_rounds", 1))

    for round_index in range(1, max_rounds + 1):
        llm_input = build_repair_input(
            protocol_text=protocol_text,
            parsed_protocol=parsed_protocol,
            workflow=current_workflow,
            validation_result=current_validation,
            api_domain=load_yaml_mapping(api_domain_path),
        )
        dump_json(output_dir / f"llm_repair_input_round_{round_index}.json", llm_input)
        prompt_path = resolve_project_path(
            project_root,
            config.get("prompts", {}).get("repair_append_path", "rules/Plan/prompt_repair.txt"),
        )
        parsed_payload = await llm_client.complete_json(
            task_name=f"repair_round_{round_index}",
            messages=[
                {"role": "system", "content": append_debug_prompt(_base_repair_prompt(), prompt_path)},
                {"role": "user", "content": _json_dumps(llm_input)},
            ],
        )
        operations = normalize_operations(parsed_payload)
        patched, patch_result = apply_operations(current_workflow, operations)
        round_payload = {
            "round": round_index,
            "operations": operations,
            "patch_result": patch_result,
            "workflow_before_patch": current_workflow.model_dump(),
            "workflow_after_patch": patched.model_dump() if patched else None,
            "validation_before": current_validation,
        }
        if patched is None:
            rounds.append(round_payload)
            break

        current_workflow = patched
        current_validation = run_validator(
            workflow=current_workflow,
            enabled=True,
            output_dir=output_dir,
            api_domain_path=api_domain_path,
            start_lab_state_path=start_lab_state_path,
            safety_rules_path=safety_rules_path,
            stop_on_error=bool(config.get("validator", {}).get("stop_on_error", False)),
        )
        round_payload["validation_after"] = current_validation
        rounds.append(round_payload)
        if current_validation.get("valid", False):
            break

    result = {
        "enabled": True,
        "repaired": current_workflow != workflow,
        "repair_success": bool(current_validation.get("valid", False)),
        "workflow": current_workflow.model_dump(),
        "validation_result": current_validation,
        "rounds": rounds,
    }
    dump_json(output_dir / "repair_result.json", result)
    return result


def build_repair_input(
    *,
    protocol_text: str,
    parsed_protocol: ParsedProtocol,
    workflow: Workflow,
    validation_result: dict[str, Any],
    api_domain: dict[str, Any],
) -> dict[str, Any]:
    return {
        "protocol_text": protocol_text,
        "parsed_steps": [step.model_dump() for step in parsed_protocol.steps],
        "workflow_before_repair": workflow.model_dump(),
        "validation_issues": validation_result.get("issues", []),
        "api_domain": api_domain,
        "available_apis": sorted((api_domain.get("actions") or {}).keys()) if isinstance(api_domain.get("actions"), dict) else [],
        "task": "Repair the workflow with minimal operations so validation passes. Return JSON only.",
    }


def normalize_operations(payload: dict[str, Any]) -> list[dict[str, Any]]:
    operations = payload.get("operations", payload.get("repair_operations", []))
    if isinstance(operations, dict):
        operations = [operations]
    if not isinstance(operations, list):
        raise RuntimeError("Repair output operations must be a list")
    normalized: list[dict[str, Any]] = []
    for item in operations:
        if not isinstance(item, dict):
            continue
        op = item.get("op", item.get("operation"))
        target_call_id = item.get("target_call_id", item.get("reference_call_id"))
        if not isinstance(op, str) or not isinstance(target_call_id, str):
            continue
        out = {"op": op, "target_call_id": target_call_id}
        if "new_call" in item:
            out["new_call"] = item["new_call"]
        elif op != "delete_call":
            out["new_call"] = None
        normalized.append(out)
    return normalized


def apply_operations(workflow: Workflow, operations: list[dict[str, Any]]) -> tuple[Workflow | None, dict[str, Any]]:
    calls = [ApiCall.model_validate(call.model_dump()) for call in workflow.api_calls]
    applied: list[dict[str, Any]] = []
    for operation in operations:
        index = _find_call_index(calls, operation["target_call_id"])
        if index is None:
            return None, {"patch_applied": False, "error": "target_call_id_not_found", "applied_operations": applied}
        op = operation["op"]
        if op == "delete_call":
            deleted = calls.pop(index)
            applied.append({"op": op, "target_call_id": operation["target_call_id"], "deleted_call": deleted.model_dump()})
            continue
        new_call_payload = operation.get("new_call")
        if not isinstance(new_call_payload, dict) or not isinstance(new_call_payload.get("api"), str):
            return None, {"patch_applied": False, "error": "new_call_required", "applied_operations": applied}
        new_call = ApiCall(
            call_id=str(new_call_payload.get("call_id", "")),
            api=new_call_payload["api"],
            args=new_call_payload.get("args", {}) if isinstance(new_call_payload.get("args", {}), dict) else {},
            source_step_id=new_call_payload.get("source_step_id"),
        )
        if op == "insert_before":
            calls.insert(index, new_call)
        elif op == "insert_after":
            calls.insert(index + 1, new_call)
        elif op == "replace_call":
            calls[index] = new_call
        else:
            return None, {"patch_applied": False, "error": "operation_not_supported", "applied_operations": applied}
        applied.append(operation)

    patched = Workflow(
        workflow_id=workflow.workflow_id,
        protocol_id=workflow.protocol_id,
        api_calls=[
            ApiCall(call_id=f"c{index}", api=call.api, args=call.args, source_step_id=call.source_step_id)
            for index, call in enumerate(calls, start=1)
        ],
    )
    return patched, {"patch_applied": True, "error": None, "applied_operations": applied}


def _skip(output_dir: Path, reason: str, workflow: Workflow, validation_result: dict[str, Any]) -> dict[str, Any]:
    result = {
        "enabled": False,
        "skipped_reason": reason,
        "repaired": False,
        "repair_success": bool(validation_result.get("valid", True)),
        "workflow": workflow.model_dump(),
        "validation_result": validation_result,
        "rounds": [],
    }
    dump_json(output_dir / "repair_result.json", result)
    return result


def _find_call_index(calls: list[ApiCall], call_id: str) -> int | None:
    for index, call in enumerate(calls):
        if call.call_id == call_id:
            return index
    return None


def _base_repair_prompt() -> str:
    return (
        "You repair API workflows. Return JSON only. "
        "Allowed operations: insert_before, insert_after, replace_call, delete_call. "
        "Return {\"decision\":\"repair\",\"reasoning_summary\":\"...\",\"operations\":[...],\"assumptions\":[]}. "
        "Use only available APIs and make the smallest local change that fixes validation issues."
    )


def _json_dumps(payload: dict[str, Any]) -> str:
    import json

    return json.dumps(payload, ensure_ascii=False)
