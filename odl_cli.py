"""CLI entry point for open-demo-loop."""

import click
import logging
import time
from pathlib import Path
from typing import Optional

import odl_files
import odl_core

DEFAULT_MODEL = "bailian-coding-plan/qwen3.6-plus"

__all__ = ['cli', 'main']


@click.command()
@click.option("--prompt", "-p", help="User task description")
@click.option("--workspace", "-w", default=".", help="Workspace path")
@click.option("--planner-model", default=DEFAULT_MODEL, help="Planner model")
@click.option("--executor-model", default=DEFAULT_MODEL, help="Executor model")
@click.option("--evaluator-model", default=DEFAULT_MODEL, help="Evaluator model")
@click.option("--timeout", "-t", type=int, default=None, help="Timeout in seconds (default: no timeout)")
@click.option("--verbose", "-v", is_flag=True, help="Enable verbose logging")
@click.version_option(version="0.1.0", prog_name="open-demo-loop")
def cli(
    prompt: Optional[str],
    workspace: str,
    planner_model: str,
    executor_model: str,
    evaluator_model: str,
    timeout: Optional[int],
    verbose: bool,
):
    """Dev-Harness: Orchestrate opencode through Planner, Executor, Evaluator."""
    # Setup logging
    log_level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=log_level,
        format='[%(levelname)s] %(message)s',
    )
    logger = logging.getLogger(__name__)

    # Interactive fill for missing prompt
    if prompt is None:
        prompt = click.prompt("Enter task description", type=str)

    # Resolve workspace path
    workspace_path = Path(workspace).resolve()
    if not workspace_path.exists():
        if click.confirm(f"Workspace {workspace_path} does not exist. Create it?", default=True):
            workspace_path.mkdir(parents=True, exist_ok=True)
        else:
            logger.error("Workspace does not exist, aborting")
            return

    # Interactive timeout prompt if not specified via CLI
    if timeout is None:
        configure_timeout = click.confirm(
            "Configure timeout for opencode calls?",
            default=False,
        )
        if configure_timeout:
            timeout = click.prompt(
                "Timeout in seconds",
                type=int,
                default=600,
                show_default=True,
            )
            if timeout == 0:
                timeout = None

    # Interactive model confirmation if using defaults
    if planner_model == DEFAULT_MODEL:
        use_default = click.confirm(
            f"Use default model '{DEFAULT_MODEL}' for all roles?",
            default=True,
        )
        if not use_default:
            planner_model = click.prompt(
                "Planner model",
                type=str,
                default=DEFAULT_MODEL,
                show_default=True,
            )
            executor_model = click.prompt(
                "Executor model",
                type=str,
                default=DEFAULT_MODEL,
                show_default=True,
            )
            evaluator_model = click.prompt(
                "Evaluator model",
                type=str,
                default=DEFAULT_MODEL,
                show_default=True,
            )

    # Create config
    config = odl_files.Config(
        user_prompt=prompt,
        workspace=str(workspace_path),
        planner_model=planner_model,
        executor_model=executor_model,
        evaluator_model=evaluator_model,
        timeout=timeout,
    )

    logger.info("Configuration complete, starting execution...")
    logger.info(f"Timeout: {timeout or 'none'}")
    start_time = time.time()

    # Create workspace structure
    harness_dir = odl_files.create_workspace_structure(config)

    # Plan phase
    logger.info("Calling Planner to generate execution plan...")
    plan = odl_core.run_plan(config, harness_dir)
    if plan is None:
        logger.error("Framework terminated due to Plan phase failure")
        return

    # Execute each task
    for task_id, task_desc in plan.tasks.items():
        # Negotiation
        status = odl_core.negotiate_task(config, harness_dir, task_id, task_desc)
        if status == odl_core.TaskStatus.FORCE_COMPLETE:
            logger.warning(f"[{task_id}] Negotiation forced to complete")

        # Execution
        status = odl_core.execute_task(config, harness_dir, task_id, task_desc)
        if status == odl_core.TaskStatus.FORCE_COMPLETE:
            logger.warning(f"[{task_id}] Execution forced to complete")

    logger.info("All tasks complete, framework finished")
    elapsed = time.time() - start_time
    hours = int(elapsed // 3600)
    minutes = int((elapsed % 3600) // 60)
    seconds = elapsed % 60
    if hours > 0:
        logger.info(f"Total execution time: {hours}h {minutes}m {seconds:.2f}s")
    elif minutes > 0:
        logger.info(f"Total execution time: {minutes}m {seconds:.2f}s")
    else:
        logger.info(f"Total execution time: {seconds:.2f}s")


def main():
    """Entry point for console script."""
    cli()


if __name__ == "__main__":
    main()