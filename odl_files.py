"""File operations for open-demo-loop: config, plan.json, templates."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional
import yaml
import json
import re
import logging

logger = logging.getLogger(__name__)

# Signal file constants
SIGNAL_PROTOCOL_NEXT = ".PROTOCOL_NEXT"
SIGNAL_TASK_NEXT = ".TASK_NEXT"

__all__ = [
    'Config',
    'Plan',
    'load_config',
    'save_config',
    'validate_plan_schema',
    'load_plan',
    'create_protocol_template',
    'create_eval_template',
    'create_workspace_structure',
    'check_signal_file',
    'create_signal_file',
    'get_task_directory',
    'SIGNAL_PROTOCOL_NEXT',
    'SIGNAL_TASK_NEXT',
]


@dataclass
class Config:
    """Configuration for a open-demo-loop run."""
    user_prompt: str
    workspace: str
    planner_model: str
    executor_model: str
    evaluator_model: str
    timeout: Optional[int] = None  # seconds, None = no timeout
    planner_session_id: Optional[str] = None
    executor_session_id: Optional[str] = None
    evaluator_session_id: Optional[str] = None
    planner_title: Optional[str] = None  # Session title for planner
    executor_title: Optional[str] = None  # Session title for executor
    evaluator_title: Optional[str] = None  # Session title for evaluator


def load_config(config_path: Path) -> Config:
    """Load config from YAML file with error handling."""
    if not config_path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")

    try:
        with open(config_path, 'r', encoding='utf-8') as f:
            data = yaml.safe_load(f)
    except yaml.YAMLError as e:
        raise ValueError(f"Invalid YAML in config file: {e}")

    if data is None:
        raise ValueError(f"Config file is empty: {config_path}")

    # Validate required fields
    required_fields = ['user_prompt', 'workspace']
    for field_name in required_fields:
        if field_name not in data:
            raise ValueError(f"Config missing required field: {field_name}")

    roles = data.get('roles', {})
    timeout = data.get('timeout')  # Optional

    return Config(
        user_prompt=data['user_prompt'],
        workspace=data['workspace'],
        planner_model=roles.get('planner', {}).get('model', ''),
        executor_model=roles.get('executor', {}).get('model', ''),
        evaluator_model=roles.get('evaluator', {}).get('model', ''),
        timeout=timeout,
        planner_session_id=roles.get('planner', {}).get('session_id'),
        executor_session_id=roles.get('executor', {}).get('session_id'),
        evaluator_session_id=roles.get('evaluator', {}).get('session_id'),
        planner_title=roles.get('planner', {}).get('title'),
        executor_title=roles.get('executor', {}).get('title'),
        evaluator_title=roles.get('evaluator', {}).get('title'),
    )


def save_config(config: Config, config_path: Path) -> None:
    """Save config to YAML file."""
    data = {
        'user_prompt': config.user_prompt,
        'workspace': config.workspace,
        'timeout': config.timeout,
        'roles': {
            'planner': {
                'model': config.planner_model,
                'session_id': config.planner_session_id,
                'title': config.planner_title,
            },
            'executor': {
                'model': config.executor_model,
                'session_id': config.executor_session_id,
                'title': config.executor_title,
            },
            'evaluator': {
                'model': config.evaluator_model,
                'session_id': config.evaluator_session_id,
                'title': config.evaluator_title,
            },
        },
    }
    with open(config_path, 'w', encoding='utf-8') as f:
        yaml.dump(data, f, default_flow_style=False, allow_unicode=True)


@dataclass
class Plan:
    """Execution plan from planner."""
    user_prompt: str
    tasks: dict  # {"task-01": "description", ...}


def validate_plan_schema(plan_data: dict) -> bool:
    """Validate plan.json schema.

    Rules:
    - Must have 'user_prompt' (string)
    - Must have 'plan' (object)
    - Each key in 'plan' must match 'task-XX' pattern
    - Each value must be non-empty string
    """
    if 'user_prompt' not in plan_data:
        raise ValueError("plan.json missing 'user_prompt' field")
    if not isinstance(plan_data['user_prompt'], str):
        raise ValueError("'user_prompt' must be a string")

    if 'plan' not in plan_data:
        raise ValueError("plan.json missing 'plan' field")
    if not isinstance(plan_data['plan'], dict):
        raise ValueError("'plan' must be an object")

    task_pattern = re.compile(r'^task-\d+$')
    for key, value in plan_data['plan'].items():
        if not task_pattern.match(key):
            raise ValueError(f"Invalid task key '{key}', must match 'task-XX' pattern")
        if not isinstance(value, str):
            raise ValueError(f"Task '{key}' value must be a string")
        if not value.strip():
            raise ValueError(f"Task '{key}' value cannot be empty")

    return True


def load_plan(plan_path: Path) -> Plan:
    """Load and validate plan from JSON file with error handling."""
    if not plan_path.exists():
        raise FileNotFoundError(f"Plan file not found: {plan_path}")

    if plan_path.stat().st_size == 0:
        raise ValueError(f"Plan file is empty: {plan_path}")

    try:
        with open(plan_path, 'r', encoding='utf-8') as f:
            data = json.load(f)
    except json.JSONDecodeError as e:
        raise ValueError(f"Invalid JSON in plan file: {e}")

    validate_plan_schema(data)
    return Plan(
        user_prompt=data['user_prompt'],
        tasks=data['plan'],
    )


PROTOCOL_TEMPLATE = """# Task Description
{task_desc}

# Task Protocol
(To be negotiated: execution strategy + evaluation criteria)

# Feedback

## executor
(Executor writes negotiation opinions, objections)

## evaluator
(Evaluator writes negotiation opinions, final decision)
"""

EVAL_TEMPLATE = """# Task Description
{task_desc}

# Protocol Path
{protocol_path}

# Suggestions

## Round 1
(Evaluator writes first round suggestions)
"""


def create_protocol_template(task_dir: Path, task_desc: str) -> Path:
    """Create PROTOCOL.md template file in task directory."""
    protocol_path = task_dir / "PROTOCOL.md"
    content = PROTOCOL_TEMPLATE.format(task_desc=task_desc)
    protocol_path.write_text(content, encoding='utf-8')
    logger.debug(f"Created PROTOCOL.md at {protocol_path}")
    return protocol_path


def create_eval_template(task_dir: Path, task_desc: str, protocol_path: Path) -> Path:
    """Create EVAL.md template file in task directory."""
    eval_path = task_dir / "EVAL.md"
    content = EVAL_TEMPLATE.format(
        task_desc=task_desc,
        protocol_path=str(protocol_path.absolute()),
    )
    eval_path.write_text(content, encoding='utf-8')
    logger.debug(f"Created EVAL.md at {eval_path}")
    return eval_path


def create_workspace_structure(config: Config) -> Path:
    """Create .open-demo-loop directory structure in workspace."""
    harness_dir = Path(config.workspace) / ".open-demo-loop"
    harness_dir.mkdir(parents=True, exist_ok=True)
    logger.info(f"Created harness directory: {harness_dir}")

    # Create plan directory
    plan_dir = harness_dir / "plan"
    plan_dir.mkdir(exist_ok=True)

    # Create empty plan.json (will be filled by planner)
    plan_json = plan_dir / "plan.json"
    plan_json.write_text("", encoding='utf-8')

    # Create task directory
    task_dir = harness_dir / "task"
    task_dir.mkdir(exist_ok=True)

    # Create config.yaml
    config_path = harness_dir / "config.yaml"
    save_config(config, config_path)

    return harness_dir


def check_signal_file(directory: Path, signal_name: str) -> bool:
    """Check if signal file exists in directory."""
    signal_path = directory / signal_name
    return signal_path.exists()


def create_signal_file(directory: Path, signal_name: str) -> None:
    """Create signal file in directory."""
    signal_path = directory / signal_name
    signal_path.write_text("", encoding='utf-8')
    logger.debug(f"Created signal file: {signal_path}")


def get_task_directory(harness_dir: Path, task_id: str) -> Path:
    """Get or create task directory path."""
    task_dir = harness_dir / "task" / task_id
    task_dir.mkdir(parents=True, exist_ok=True)
    return task_dir