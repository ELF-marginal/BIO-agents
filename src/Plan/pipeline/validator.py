from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any

from src.Plan.models.contracts import Workflow
from src.Plan.utils.config import load_yaml_list, load_yaml_mapping
from src.Plan.utils.io import dump_json


PredicateKey = tuple[str, tuple[tuple[str, str], ...]]
FunctionKey = tuple[str, tuple[tuple[str, str], ...]]


def run_validator(
    *,
    workflow: Workflow,
    enabled: bool,
    output_dir: Path,
    api_domain_path: Path,
    start_lab_state_path: Path,
    safety_rules_path: Path,
    stop_on_error: bool = False,
) -> dict[str, Any]:
    if not enabled:
        result = {
            "enabled": False,
            "skipped_reason": "validator_disabled_by_config",
            "valid": True,
            "issue_count": 0,
            "issues": [],
        }
        dump_json(output_dir / "validation_result.json", result)
        return result

    result = simulate_workflow(
        workflow=workflow,
        api_domain=load_yaml_mapping(api_domain_path),
        lab_state=load_yaml_mapping(start_lab_state_path),
        safety_rules=load_yaml_list(safety_rules_path),
        stop_on_error=stop_on_error,
    )
    result["enabled"] = True
    dump_json(output_dir / "validation_result.json", result)
    return result


def simulate_workflow(
    *,
    workflow: Workflow,
    api_domain: dict[str, Any],
    lab_state: dict[str, Any],
    safety_rules: list[dict[str, Any]] | None = None,
    stop_on_error: bool = False,
) -> dict[str, Any]:
    state = domain_state_from_lab_state(lab_state)
    issues: list[dict[str, Any]] = []
    snapshots: list[dict[str, Any]] = []
    actions = api_domain.get("actions", {})
    actions = actions if isinstance(actions, dict) else {}

    for index, call in enumerate(workflow.api_calls):
        safety_issues = _check_safety_rules(safety_rules or [], call.api, call.args, call.call_id, index)
        issues.extend(safety_issues)
        if safety_issues and stop_on_error:
            snapshots.append(_snapshot(call.call_id, call.api, state, issues))
            break

        action = actions.get(call.api)
        if not isinstance(action, dict):
            issues.append(_issue("UnknownAPI", call.call_id, call.api, f"API {call.api} is not defined.", index))
            snapshots.append(_snapshot(call.call_id, call.api, state, issues))
            if stop_on_error:
                break
            continue

        parameter_issues = _validate_parameters(call.args, action.get("parameters", {}))
        for parameter_issue in parameter_issues:
            issues.append(_issue(parameter_issue["issue_type"], call.call_id, call.api, parameter_issue["message"], index))
        if parameter_issues:
            snapshots.append(_snapshot(call.call_id, call.api, state, issues))
            if stop_on_error:
                break
            continue

        precondition_issues = _check_preconditions(action.get("preconditions", {}), state, call.args)
        for message in precondition_issues:
            issues.append(_issue("PreconditionViolation", call.call_id, call.api, message, index))
        if precondition_issues:
            snapshots.append(_snapshot(call.call_id, call.api, state, issues))
            if stop_on_error:
                break
            continue

        _apply_effects(action.get("effects", {}), state, call.args)
        snapshots.append(_snapshot(call.call_id, call.api, state, issues))

    return {
        "valid": not any(issue.get("severity") == "error" for issue in issues),
        "issue_count": len(issues),
        "issues": issues,
        "final_state": serialize_domain_state(state),
        "state_snapshots": snapshots,
    }


def domain_state_from_lab_state(lab_state: dict[str, Any]) -> dict[str, Any]:
    predicates: set[PredicateKey] = set()
    functions: dict[FunctionKey, float] = {}
    init = lab_state.get("init", {})
    init = init if isinstance(init, dict) else {}
    for pred in init.get("predicates", []) or []:
        key = predicate_key(pred, {})
        if key:
            predicates.add(key)
    for func in init.get("functions", []) or []:
        key = function_key(func, {})
        value = func.get("value") if isinstance(func, dict) else None
        if key and isinstance(value, (int, float)):
            functions[key] = float(value)
    return {"predicates": predicates, "functions": functions}


def serialize_domain_state(state: dict[str, Any]) -> dict[str, Any]:
    return {
        "predicates": [
            {"predicate": name, "args": dict(args)}
            for name, args in sorted(state.get("predicates", set()))
        ],
        "functions": [
            {"function": name, "args": dict(args), "value": value}
            for (name, args), value in sorted(state.get("functions", {}).items())
        ],
    }


def predicate_key(item: Any, call_args: dict[str, Any]) -> PredicateKey | None:
    if not isinstance(item, dict) or not isinstance(item.get("predicate"), str):
        return None
    args = item.get("args", {})
    return (item["predicate"], _resolved_arg_tuple(args if isinstance(args, dict) else {}, call_args))


def function_key(item: Any, call_args: dict[str, Any]) -> FunctionKey | None:
    if not isinstance(item, dict) or not isinstance(item.get("function"), str):
        return None
    args = item.get("args", {})
    return (item["function"], _resolved_arg_tuple(args if isinstance(args, dict) else {}, call_args))


def _validate_parameters(args: dict[str, Any], parameters: Any) -> list[dict[str, str]]:
    if not isinstance(parameters, dict):
        return []
    issues: list[dict[str, str]] = []
    for name, spec in parameters.items():
        if name not in args:
            issues.append({"issue_type": "MissingParameter", "message": f"Missing required parameter: {name}"})
            continue
        if isinstance(spec, dict):
            numeric_value = _coerce_numeric(args[name])
            expected_type = spec.get("type")
            if expected_type in {"number", "integer"} and numeric_value is None:
                issues.append({"issue_type": "ParameterTypeError", "message": f"Parameter {name} must be numeric."})
            if expected_type == "integer" and numeric_value is not None and not numeric_value.is_integer():
                issues.append({"issue_type": "ParameterTypeError", "message": f"Parameter {name} must be integer."})
            if "min" in spec and numeric_value is not None and numeric_value < spec["min"]:
                issues.append({"issue_type": "ParameterRangeError", "message": f"Parameter {name} must be >= {spec['min']}."})
    return issues


def _check_preconditions(preconditions: Any, state: dict[str, Any], call_args: dict[str, Any]) -> list[str]:
    if not isinstance(preconditions, dict):
        return []
    if "all" in preconditions:
        issues: list[str] = []
        for item in preconditions.get("all", []) or []:
            issues.extend(_check_preconditions(item, state, call_args))
        return issues
    if "predicate" in preconditions:
        key = predicate_key(preconditions, call_args)
        return [] if key in state["predicates"] else [f"Predicate precondition failed: {preconditions}"]
    if "numeric" in preconditions:
        numeric = preconditions["numeric"]
        left = _resolve_numeric(numeric.get("left"), call_args, state)
        right = _resolve_numeric(numeric.get("right"), call_args, state)
        op = str(numeric.get("op", "=="))
        return [] if _compare_numeric(left, op, right) else [f"Numeric precondition failed: {numeric}"]
    return []


def _apply_effects(effects: Any, state: dict[str, Any], call_args: dict[str, Any]) -> None:
    if not isinstance(effects, dict):
        return
    for pred in effects.get("delete", []) or []:
        key = predicate_key(pred, call_args)
        if key:
            state["predicates"].discard(key)
    for pred in effects.get("add", []) or []:
        key = predicate_key(pred, call_args)
        if key:
            state["predicates"].add(key)
    for effect in effects.get("numeric", []) or []:
        key = function_key(effect, call_args)
        value = _resolve_numeric(effect.get("value"), call_args, state)
        if not key or value is None:
            continue
        current = state["functions"].get(key, 0.0)
        op = effect.get("op")
        if op == "+=":
            state["functions"][key] = current + value
        elif op == "-=":
            state["functions"][key] = current - value
        elif op == "=":
            state["functions"][key] = value


def _check_safety_rules(
    safety_rules: list[dict[str, Any]],
    call_api: str,
    call_args: dict[str, Any],
    call_id: str,
    call_index: int,
) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    for rule in safety_rules:
        if not isinstance(rule, dict):
            continue
        metadata = rule.get("metadata", {})
        trigger_api = metadata.get("trigger_api") if isinstance(metadata, dict) else None
        if isinstance(trigger_api, str) and trigger_api != call_api:
            continue
        required_args = rule.get("required_args", [])
        if isinstance(required_args, list):
            for arg in required_args:
                if isinstance(arg, str) and arg not in call_args:
                    issues.append(_issue("safety_violation", call_id, call_api, f"Safety required arg missing: {arg}", call_index))
    return issues


def _resolved_arg_tuple(args: dict[str, Any], call_args: dict[str, Any]) -> tuple[tuple[str, str], ...]:
    resolved: list[tuple[str, str]] = []
    for key, value in sorted(args.items()):
        resolved.append((str(key), str(call_args.get(value, value) if isinstance(value, str) else value)))
    return tuple(resolved)


def _resolve_numeric(value_spec: Any, call_args: dict[str, Any], state: dict[str, Any]) -> float | None:
    if isinstance(value_spec, (int, float)):
        return float(value_spec)
    if isinstance(value_spec, dict):
        if "parameter" in value_spec:
            return _coerce_numeric(call_args.get(value_spec["parameter"]))
        if "value" in value_spec:
            return _coerce_numeric(value_spec.get("value"))
        if "function" in value_spec:
            key = function_key(value_spec, call_args)
            return state["functions"].get(key) if key else None
    return None


def _coerce_numeric(value: Any) -> float | None:
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, dict) and isinstance(value.get("value"), (int, float)):
        return float(value["value"])
    return None


def _compare_numeric(actual: Any, op: str, expected: Any) -> bool:
    if not isinstance(actual, (int, float)) or not isinstance(expected, (int, float)):
        return False
    if op in {"=", "=="}:
        return abs(float(actual) - float(expected)) < 1e-9
    if op == ">=":
        return float(actual) >= float(expected)
    if op == ">":
        return float(actual) > float(expected)
    if op == "<=":
        return float(actual) <= float(expected)
    if op == "<":
        return float(actual) < float(expected)
    return False


def _snapshot(call_id: str, api: str, state: dict[str, Any], issues: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "after_call_id": call_id,
        "api": api,
        "state": deepcopy(serialize_domain_state(state)),
        "issue_count": len(issues),
    }


def _issue(issue_type: str, call_id: str | None, api: str | None, message: str, call_index: int) -> dict[str, Any]:
    return {
        "issue_type": issue_type,
        "severity": "error",
        "call_id": call_id,
        "api": api,
        "call_index": call_index,
        "message": message,
        "suggestion": None,
    }
