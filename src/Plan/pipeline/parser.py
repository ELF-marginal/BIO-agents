from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from src.Plan.llm_plan_client import LLMPlanClient
from src.Plan.models.contracts import ParsedProtocol, ParsedStep, ProtocolInput
from src.Plan.utils.config import resolve_project_path
from src.Plan.utils.io import dump_json
from src.Plan.utils.prompts import append_debug_prompt


class LLMParserOutput(BaseModel):
    decision: str = "accept"
    reasoning_summary: str = ""
    parsed_protocol: dict[str, Any]
    assumptions: list[str] = Field(default_factory=list)


async def run_parser(
    *,
    protocol: ProtocolInput,
    config: dict[str, Any],
    project_root: Path,
    output_dir: Path,
    llm_client: LLMPlanClient,
) -> dict[str, Any]:
    parser_config = config.get("parser", {})
    preprocess = preprocess_protocol_text(
        protocol.raw_text,
        max_chars=int(parser_config.get("max_chars", 8000)),
    )
    dump_json(output_dir / "parser_preprocess.json", preprocess)

    prompt_path = resolve_project_path(
        project_root,
        config.get("prompts", {}).get("parser_append_path", "rules/Plan/prompt_parser.txt"),
    )
    system_prompt = append_debug_prompt(_base_parser_prompt(), prompt_path)
    llm_input = {
        "protocol_text": preprocess["processed_text"],
        "task": "Parse protocol text into structured protocol steps. Return JSON only.",
    }
    dump_json(output_dir / "llm_parser_input.json", llm_input)
    parsed_payload = await llm_client.complete_json(
        task_name="parser",
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": _json_dumps(llm_input)},
        ],
    )
    dump_json(output_dir / "llm_parser_parsed_output.json", parsed_payload)

    parsed_output = LLMParserOutput.model_validate(_normalize_parser_output(parsed_payload))
    parsed = parsed_protocol_from_payload(
        protocol_id=protocol.protocol_id,
        payload=parsed_output.parsed_protocol,
    )
    dump_json(output_dir / "parsed_protocol.json", parsed.model_dump())
    result = {
        "enabled": True,
        "step_count": len(parsed.steps),
        "decision": parsed_output.decision,
        "reasoning_summary": parsed_output.reasoning_summary,
        "assumptions": parsed_output.assumptions,
    }
    dump_json(output_dir / "parser_result.json", result)
    return {"protocol": protocol, "parsed": parsed, "parser_result": result}


def preprocess_protocol_text(raw_text: str, max_chars: int = 8000) -> dict[str, Any]:
    text = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    replacements = {
        "\u03bcl": "uL",
        "\u00b5l": "uL",
        "ul": "uL",
        "\u03bcL": "uL",
        "\u00b5L": "uL",
        "\u2103": "C",
        "\u00b0C": "C",
    }
    normalized = text
    replacement_count = 0
    for source, target in replacements.items():
        count = normalized.count(source)
        replacement_count += count
        normalized = normalized.replace(source, target)
    normalized = re.sub(r"[ \t]+", " ", normalized)
    normalized = re.sub(r"\n{3,}", "\n\n", normalized).strip()
    clipped = normalized[:max_chars]
    return {
        "raw_text": raw_text,
        "processed_text": clipped,
        "replacement_count": replacement_count,
        "was_clipped": len(normalized) > max_chars,
        "raw_length": len(raw_text),
        "processed_length": len(clipped),
    }


def parsed_protocol_from_payload(protocol_id: str, payload: dict[str, Any]) -> ParsedProtocol:
    steps_raw = payload.get("steps", payload.get("protocol_steps", []))
    if not isinstance(steps_raw, list) or not steps_raw:
        raise RuntimeError("Parser output contains no protocol steps")

    steps: list[ParsedStep] = []
    for index, item in enumerate(steps_raw, start=1):
        if not isinstance(item, dict):
            raise RuntimeError("Parser step must be an object")
        entities = item.get("entities", {})
        parameters = item.get("parameters", {})
        steps.append(
            ParsedStep(
                step_id=str(item.get("step_id", f"s{index}")),
                raw_text=str(item.get("raw_text", "")),
                action=str(item.get("action", "unknown")),
                entities=entities if isinstance(entities, dict) else {},
                parameters=parameters if isinstance(parameters, dict) else {},
            )
        )
    return ParsedProtocol(protocol_id=protocol_id, steps=steps)


def _normalize_parser_output(payload: dict[str, Any]) -> dict[str, Any]:
    if "parsed_protocol" in payload:
        out = dict(payload)
        out.setdefault("decision", "accept")
        out.setdefault("reasoning_summary", "")
        out.setdefault("assumptions", [])
        return out
    if "steps" in payload or "protocol_steps" in payload:
        return {
            "decision": "accept",
            "reasoning_summary": "normalized_direct_parsed_protocol_output",
            "parsed_protocol": payload,
            "assumptions": [],
        }
    raise RuntimeError("Parser output must contain parsed_protocol or steps")


def _base_parser_prompt() -> str:
    return (
        "You are a strict lab protocol parser. Return JSON only, no markdown. "
        "Output schema: {\"decision\":\"accept\",\"reasoning_summary\":\"...\","
        "\"parsed_protocol\":{\"protocol_id\":\"...\",\"steps\":[{\"step_id\":\"s1\","
        "\"raw_text\":\"...\",\"action\":\"...\",\"entities\":{},\"parameters\":{}}]},"
        "\"assumptions\":[]}. Keep explicit numeric values and units in parameters."
    )


def _json_dumps(payload: dict[str, Any]) -> str:
    import json

    return json.dumps(payload, ensure_ascii=False)
