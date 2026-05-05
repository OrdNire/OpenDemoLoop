"""Core orchestration: plan, negotiate, execute."""

from pathlib import Path
from typing import Optional
from string import Template
from enum import Enum
import logging

import odl_files
import odl_opencode

logger = logging.getLogger(__name__)

__all__ = [
    'TaskStatus',
    'load_prompt_template',
    'run_plan',
    'negotiate_task',
    'execute_task',
]


class TaskStatus(Enum):
    """Status of task execution."""
    SUCCESS = "success"
    FORCE_COMPLETE = "force_complete"
    FAILED = "failed"


def load_prompt_template(prompt_name: str) -> Template:
    """Load prompt template from prompts/en/ directory."""
    prompt_path = Path(__file__).parent / "prompts" / "en" / f"{prompt_name}.md"
    return Template(prompt_path.read_text(encoding='utf-8'))


def run_plan(config: odl_files.Config, harness_dir: Path, max_retries: int = 3) -> Optional[odl_files.Plan]:
    """Generate execution plan via Planner.

    Args:
        config: Configuration with user_prompt, models
        harness_dir: .open-demo-loop directory path
        max_retries: Maximum retries on validation failure

    Returns:
        Plan object if successful, None if failed after retries
    """
    plan_json_path = harness_dir / "plan" / "plan.json"

    # Load and format plan prompt
    template = load_prompt_template("plan_prompt")
    prompt = template.substitute(
        user_prompt=config.user_prompt,
        harness_dir=str(harness_dir),
    )

    logger.info("Starting plan generation...")

    for attempt in range(1, max_retries + 1):
        # Call planner
        result = odl_opencode.call_opencode(
            prompt=prompt,
            model=config.planner_model,
            root=config.workspace,
            role="planner",
            session_id=config.planner_session_id,
            title=config.planner_title,
            timeout=config.timeout,
        )

        if result.success and result.session_id:
            # Update session_id and title in config
            config.planner_session_id = result.session_id
            if result.title:
                config.planner_title = result.title
            odl_files.save_config(config, harness_dir / "config.yaml")

        if not result.success:
            logger.error("Planner call failed, attempt %d/%d", attempt, max_retries)
            continue

        # Validate plan.json
        try:
            if not plan_json_path.exists() or plan_json_path.stat().st_size == 0:
                logger.error("plan.json not created, attempt %d/%d", attempt, max_retries)
                continue

            plan = odl_files.load_plan(plan_json_path)
            logger.info("plan.json validated, generated %d tasks", len(plan.tasks))
            return plan
        except (ValueError, FileNotFoundError) as e:
            logger.error("plan.json validation failed: %s, attempt %d/%d", e, attempt, max_retries)
            continue

    logger.error("Plan phase failed after %d retries", max_retries)
    return None


def negotiate_task(
    config: odl_files.Config,
    harness_dir: Path,
    task_id: str,
    task_desc: str,
    max_rounds: int = 10,
) -> TaskStatus:
    """Execute negotiation between Executor and Evaluator.

    Args:
        config: Configuration
        harness_dir: .open-demo-loop directory
        task_id: Task identifier (task-01, etc.)
        task_desc: Task description from plan
        max_rounds: Maximum negotiation rounds

    Returns:
        TaskStatus indicating result
    """
    task_dir = odl_files.get_task_directory(harness_dir, task_id)
    protocol_path = odl_files.create_protocol_template(task_dir, task_desc)

    logger.info("[%s] Negotiation phase started", task_id)

    exe_template = load_prompt_template("protocol_exe_prompt")
    eval_template = load_prompt_template("protocol_eval_prompt")

    round_num = 0
    while not odl_files.check_signal_file(task_dir, odl_files.SIGNAL_PROTOCOL_NEXT):
        round_num += 1
        if round_num > max_rounds:
            logger.warning("[%s] Negotiation exceeded %d rounds, forcing proceed", task_id, max_rounds)
            odl_files.create_signal_file(task_dir, odl_files.SIGNAL_PROTOCOL_NEXT)
            return TaskStatus.FORCE_COMPLETE

        logger.info("[%s] Negotiation round %d: Executor -> Evaluator", task_id, round_num)

        # Executor
        exe_prompt = exe_template.substitute(
            task_id=task_id,
            task_desc=task_desc,
            protocol_path=str(protocol_path),
        )
        exe_result = odl_opencode.call_opencode(
            prompt=exe_prompt,
            model=config.executor_model,
            root=config.workspace,
            role="executor",
            session_id=config.executor_session_id,
            title=config.executor_title,
            timeout=config.timeout,
        )
        if exe_result.success and exe_result.session_id:
            config.executor_session_id = exe_result.session_id
            if exe_result.title:
                config.executor_title = exe_result.title
            odl_files.save_config(config, harness_dir / "config.yaml")

        if not exe_result.success:
            logger.warning("[%s] Executor call failed in round %d", task_id, round_num)
            continue

        # Evaluator
        eval_prompt = eval_template.substitute(
            task_id=task_id,
            task_desc=task_desc,
            protocol_path=str(protocol_path),
            task_dir=str(task_dir),
        )
        eval_result = odl_opencode.call_opencode(
            prompt=eval_prompt,
            model=config.evaluator_model,
            root=config.workspace,
            role="evaluator",
            session_id=config.evaluator_session_id,
            title=config.evaluator_title,
            timeout=config.timeout,
        )
        if eval_result.success and eval_result.session_id:
            config.evaluator_session_id = eval_result.session_id
            if eval_result.title:
                config.evaluator_title = eval_result.title
            odl_files.save_config(config, harness_dir / "config.yaml")

        if not eval_result.success:
            logger.warning("[%s] Evaluator call failed in round %d", task_id, round_num)
            continue

    logger.info("[%s] Negotiation complete, consensus reached", task_id)
    return TaskStatus.SUCCESS


def execute_task(
    config: odl_files.Config,
    harness_dir: Path,
    task_id: str,
    task_desc: str,
    max_rounds: int = 10,
) -> TaskStatus:
    """Execute task with iterative evaluation.

    Args:
        config: Configuration
        harness_dir: .open-demo-loop directory
        task_id: Task identifier
        task_desc: Task description
        max_rounds: Maximum execution-evaluation rounds

    Returns:
        TaskStatus indicating result
    """
    task_dir = odl_files.get_task_directory(harness_dir, task_id)
    protocol_path = task_dir / "PROTOCOL.md"
    eval_path = odl_files.create_eval_template(task_dir, task_desc, protocol_path)

    logger.info("[%s] Execution phase started", task_id)

    exe_template = load_prompt_template("run_exe_prompt")
    eval_template = load_prompt_template("run_eval_prompt")

    round_num = 0
    while not odl_files.check_signal_file(task_dir, odl_files.SIGNAL_TASK_NEXT):
        round_num += 1
        if round_num > max_rounds:
            logger.warning("[%s] Execution exceeded %d rounds, forcing proceed", task_id, max_rounds)
            odl_files.create_signal_file(task_dir, odl_files.SIGNAL_TASK_NEXT)
            return TaskStatus.FORCE_COMPLETE

        logger.info("[%s] Execution round %d: Executor -> Evaluator", task_id, round_num)

        # Executor
        exe_prompt = exe_template.substitute(
            task_id=task_id,
            task_desc=task_desc,
            protocol_path=str(protocol_path),
            eval_path=str(eval_path),
        )
        exe_result = odl_opencode.call_opencode(
            prompt=exe_prompt,
            model=config.executor_model,
            root=config.workspace,
            role="executor",
            session_id=config.executor_session_id,
            title=config.executor_title,
            timeout=config.timeout,
        )
        if exe_result.success and exe_result.session_id:
            config.executor_session_id = exe_result.session_id
            if exe_result.title:
                config.executor_title = exe_result.title
            odl_files.save_config(config, harness_dir / "config.yaml")

        if not exe_result.success:
            logger.warning("[%s] Executor call failed in round %d", task_id, round_num)
            continue

        # Evaluator
        eval_prompt = eval_template.substitute(
            task_id=task_id,
            task_desc=task_desc,
            protocol_path=str(protocol_path),
            eval_path=str(eval_path),
            task_dir=str(task_dir),
        )
        eval_result = odl_opencode.call_opencode(
            prompt=eval_prompt,
            model=config.evaluator_model,
            root=config.workspace,
            role="evaluator",
            session_id=config.evaluator_session_id,
            title=config.evaluator_title,
            timeout=config.timeout,
        )
        if eval_result.success and eval_result.session_id:
            config.evaluator_session_id = eval_result.session_id
            if eval_result.title:
                config.evaluator_title = eval_result.title
            odl_files.save_config(config, harness_dir / "config.yaml")

        if not eval_result.success:
            logger.warning("[%s] Evaluator call failed in round %d", task_id, round_num)
            continue

    logger.info("[%s] Task complete", task_id)
    return TaskStatus.SUCCESS