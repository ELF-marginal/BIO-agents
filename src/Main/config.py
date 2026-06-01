from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from src.Plan.utils.config import load_yaml_mapping, resolve_project_path


@dataclass(frozen=True)
class MainConfig:
    plan_enabled: bool
    start_lab_state_path: Path
    terminate_lab_state_path: Path
    api_domain_path: Path
    safety_rules_path: Path
    save_main_events: bool


def load_config(project_root: Path) -> MainConfig:
    payload = load_yaml_mapping(project_root / "configs" / "main.yaml")
    agents = payload.get("agents", {})
    plan_agent = agents.get("plan", {}) if isinstance(agents, dict) else {}
    plan_inputs = payload.get("plan_inputs", {})
    plan_inputs = plan_inputs if isinstance(plan_inputs, dict) else {}
    logging = payload.get("logging", {})
    logging = logging if isinstance(logging, dict) else {}

    return MainConfig(
        plan_enabled=bool(plan_agent.get("enabled", True)) if isinstance(plan_agent, dict) else True,
        start_lab_state_path=_path(project_root, plan_inputs, "start_lab_state_path", "tests/start_lab_status.yaml"),
        terminate_lab_state_path=_path(project_root, plan_inputs, "terminate_lab_state_path", "tests/terminate_lab_state.yaml"),
        api_domain_path=_path(project_root, plan_inputs, "api_domain_path", "tests/api_domain.yaml"),
        safety_rules_path=_path(project_root, plan_inputs, "safety_rules_path", "tests/safety_rules.yaml"),
        save_main_events=bool(logging.get("save_main_events", True)),
    )


def _path(project_root: Path, payload: dict[str, Any], key: str, default: str) -> Path:
    return resolve_project_path(project_root, payload.get(key, default))
