from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


@dataclass(frozen=True)
class RunContext:
    run_id: str
    run_root: Path
    websocket_dir: Path
    main_dir: Path
    plan_dir: Path


def create_server_run_context(project_root: Path) -> RunContext:
    run_id = f"server_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    run_root = project_root / "runs" / run_id
    context = RunContext(
        run_id=run_id,
        run_root=run_root,
        websocket_dir=run_root / "websocket",
        main_dir=run_root / "main",
        plan_dir=run_root / "plan",
    )
    for directory in (
        context.websocket_dir / "messages",
        context.main_dir,
        context.plan_dir,
    ):
        directory.mkdir(parents=True, exist_ok=True)
    return context
