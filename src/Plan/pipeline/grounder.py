from __future__ import annotations

from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from src.Plan.llm_plan_client import LLMPlanClient
from src.Plan.models.contracts import ApiCall, ParsedProtocol, Workflow
from src.Plan.utils.config import load_yaml_list, load_yaml_mapping, resolve_project_path
from src.Plan.utils.io import dump_json
from src.Plan.utils.prompts import append_debug_prompt


class LLMGroundingOutput(BaseModel):
    decision: str = "accept"
    reasoning_summary: str = ""
    workflow: dict[str, Any]
    contains_unregistered_api: bool = False
    unregistered_apis: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)


async def run_grounder(
    *,
    parsed_protocol: ParsedProtocol,
    config: dict[str, Any],
    project_root: Path,
    output_dir: Path,
    llm_client: LLMPlanClient,
    api_domain_path: Path,
    start_lab_state_path: Path,
    terminate_lab_state_path: Path,
    safety_rules_path: Path,
) -> dict[str, Any]:
    api_domain = load_yaml_mapping(api_domain_path)
    start_lab_state = load_yaml_mapping(start_lab_state_path)
    terminate_lab_state = load_yaml_mapping(terminate_lab_state_path)
    safety_rules = load_yaml_list(safety_rules_path)

    prompt_path = resolve_project_path(
        project_root,
        config.get("prompts", {}).get("grounder_append_path", "rules/Plan/prompt_ground.txt"),
    )
    system_prompt = append_debug_prompt(_base_grounder_prompt(), prompt_path)
    llm_input = {
        "protocol_id": parsed_protocol.protocol_id,
        "parsed_protocol": parsed_protocol.model_dump(),
        "api_domain": api_domain,
        "available_apis": _available_apis(api_domain),
        "safety_rules": safety_rules,
        "start_lab_state": start_lab_state,
        "terminate_lab_state": terminate_lab_state,
        "grounding_task_instruction": (
            "Convert parsed protocol steps into API workflow calls. Use only APIs from api_domain.actions. "
            "After completing the protocol steps, use suitable APIs to adjust the laboratory state to terminate_lab_state."
        ),
    }
    dump_json(output_dir / "llm_grounding_input.json", llm_input)
    parsed_payload = await llm_client.complete_json(
        task_name="grounder",
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": _json_dumps(llm_input)},
        ],
    )
    dump_json(output_dir / "llm_grounding_parsed_output.json", parsed_payload)

    grounding_output = LLMGroundingOutput.model_validate(_normalize_grounding_output(parsed_payload))
    workflow = workflow_from_payload(parsed_protocol.protocol_id, grounding_output.workflow)
    grounding_validation = validate_registered_apis(workflow, api_domain)
    result = {
        "enabled": True,
        "decision": grounding_output.decision,
        "reasoning_summary": grounding_output.reasoning_summary,
        "contains_unregistered_api": bool(
            grounding_output.contains_unregistered_api or grounding_validation["contains_unregistered_api"]
        ),
        "unregistered_apis": sorted(
            set(grounding_output.unregistered_apis) | set(grounding_validation["unregistered_apis"])
        ),
        "assumptions": grounding_output.assumptions,
    }
    dump_json(output_dir / "grounded_workflow.json", workflow.model_dump())
    dump_json(output_dir / "grounding_result.json", result)
    return {"workflow": workflow, "grounding_result": result}


def workflow_from_payload(protocol_id: str, payload: dict[str, Any]) -> Workflow:
    calls_raw = payload.get("api_calls", [])
    if not isinstance(calls_raw, list):
        raise RuntimeError("Grounder workflow.api_calls must be a list")
    calls: list[ApiCall] = []
    for index, item in enumerate(calls_raw, start=1):
        if not isinstance(item, dict):
            raise RuntimeError("API call must be an object")
        args = item.get("args", {})
        calls.append(
            ApiCall(
                call_id=str(item.get("call_id", f"c{index}")),
                api=str(item.get("api", "")),
                args=args if isinstance(args, dict) else {},
                source_step_id=item.get("source_step_id"),
            )
        )
    return Workflow(
        workflow_id=f"wf_{protocol_id}",
        protocol_id=protocol_id,
        api_calls=_renumber_calls(calls),
    )


def validate_registered_apis(workflow: Workflow, api_domain: dict[str, Any]) -> dict[str, Any]:
    registered = {item["name"] for item in _available_apis(api_domain)}
    unregistered = sorted({call.api for call in workflow.api_calls if call.api not in registered})
    return {
        "contains_unregistered_api": bool(unregistered),
        "unregistered_apis": unregistered,
    }


def _normalize_grounding_output(payload: dict[str, Any]) -> dict[str, Any]:
    if "workflow" in payload:
        out = dict(payload)
        out.setdefault("decision", "accept")
        out.setdefault("reasoning_summary", "")
        out.setdefault("contains_unregistered_api", False)
        out.setdefault("unregistered_apis", [])
        out.setdefault("assumptions", [])
        return out
    if "api_calls" in payload:
        return {
            "decision": "accept",
            "reasoning_summary": "normalized_direct_workflow_output",
            "workflow": {"api_calls": payload.get("api_calls", [])},
            "contains_unregistered_api": bool(payload.get("contains_unregistered_api", False)),
            "unregistered_apis": payload.get("unregistered_apis", []),
            "assumptions": payload.get("assumptions", []),
        }
    raise RuntimeError("Grounder output must contain workflow or api_calls")


def _available_apis(api_domain: dict[str, Any]) -> list[dict[str, Any]]:
    actions = api_domain.get("actions", {})
    if isinstance(actions, dict):
        return [
            {
                "name": str(name),
                "parameters": spec.get("parameters", {}) if isinstance(spec, dict) else {},
                "preconditions": spec.get("preconditions", {}) if isinstance(spec, dict) else {},
                "effects": spec.get("effects", {}) if isinstance(spec, dict) else {},
            }
            for name, spec in actions.items()
        ]
    apis = api_domain.get("apis", [])
    return [item for item in apis if isinstance(item, dict) and isinstance(item.get("name"), str)]


def _renumber_calls(calls: list[ApiCall]) -> list[ApiCall]:
    return [
        ApiCall(call_id=f"c{index}", api=call.api, args=call.args, source_step_id=call.source_step_id)
        for index, call in enumerate(calls, start=1)
    ]


def _base_grounder_prompt() -> str:
    return (
        "You convert parsed lab protocol JSON into API workflow JSON. Return JSON only, no markdown. "
        "Output schema: {\"decision\":\"accept\",\"reasoning_summary\":\"...\","
        "\"workflow\":{\"api_calls\":[{\"call_id\":\"c1\",\"api\":\"...\",\"args\":{},"
        "\"source_step_id\":\"s1\"}]},\"contains_unregistered_api\":false,"
        "\"unregistered_apis\":[],\"assumptions\":[]}. Use only API names from available_apis. "
        "You must consider start_lab_state, api_domain, safety_rules, and terminate_lab_state. "
        "After completing the protocol steps, call suitable APIs when needed to adjust the lab state to terminate_lab_state. "
        "If a required API is unavailable, include a placeholder API name and set contains_unregistered_api=true."
    )


def _json_dumps(payload: dict[str, Any]) -> str:
    import json

    return json.dumps(payload, ensure_ascii=False)
