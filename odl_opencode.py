"""OpenCode CLI integration: session management and command execution."""

import subprocess
import random
import string
from pathlib import Path
from typing import Optional, NamedTuple
import logging

logger = logging.getLogger(__name__)

__all__ = [
    "OpenCodeResult",
    "generate_session_title",
    "get_session_id_by_title",
    "build_opencode_command",
    "call_opencode",
]


class OpenCodeResult(NamedTuple):
    """Result of calling opencode."""
    success: bool
    session_id: Optional[str]
    title: Optional[str]  # The title used for this session


def generate_session_title(role: str) -> str:
    """Generate a unique session title for open-demo-loop.

    Format: [open-demo-loop]-[role]-[random_short_number]

    Args:
        role: One of 'planner', 'executor', 'evaluator'

    Returns:
        Generated title string
    """
    random_num = random.randint(1000, 9999)
    return f"[open-demo-loop]-{role}-{random_num}"


def get_session_id_by_title(title: str) -> Optional[str]:
    """Get session_id by searching for matching title in opencode session list.

    Uses JSON format output for reliable parsing.

    Args:
        title: The title to search for

    Returns:
        session_id string if found, None otherwise
    """
    import json
    import os

    try:
        # opencode session list needs to run from home directory for proper output
        home_dir = os.path.expanduser("~")
        result = subprocess.run(
            ["opencode", "session", "list", "--format", "json"],
            capture_output=True,
            text=True,
            timeout=30,
            cwd=home_dir,
        )

        if result.returncode != 0:
            logger.warning("opencode session list failed with return code %d", result.returncode)
            return None

        if not result.stdout:
            logger.warning("opencode session list returned empty output")
            return None

        # Parse JSON output
        sessions = json.loads(result.stdout)
        for session in sessions:
            if session.get("title") == title:
                session_id = session.get("id")
                logger.debug("Found session_id: %s for title: %s", session_id, title)
                return session_id

        logger.debug("No session found with title: %s", title)
        return None

    except json.JSONDecodeError as e:
        logger.error("Failed to parse session list JSON: %s", e)
        return None
    except subprocess.TimeoutExpired:
        logger.warning("Timeout while getting session list")
        return None
    except FileNotFoundError:
        logger.error("opencode CLI not found")
        return None


def build_opencode_command(
    prompt: str,
    model: str,
    root: str,
    session_id: Optional[str] = None,
    title: Optional[str] = None,
) -> list:
    """Build opencode run command.

    Args:
        prompt: The prompt to send
        model: Model to use
        root: Working directory
        session_id: Optional session to continue
        title: Optional title for new session

    Returns:
        Command list for subprocess
    """
    cmd = [
        "opencode",
        "run",
        prompt,
        "--model",
        model,
        "--dir",
        root,
    ]

    if session_id:
        cmd.extend(["-s", session_id])

    if title and not session_id:
        # Only set title for new sessions
        cmd.extend(["--title", title])

    logger.debug("Built command: %s", " ".join(cmd[:3]) + "...")  # Don't log full prompt

    return cmd


def call_opencode(
    prompt: str,
    model: str,
    root: str,
    role: str,
    session_id: Optional[str] = None,
    title: Optional[str] = None,
    timeout: Optional[int] = None,
) -> OpenCodeResult:
    """Call opencode to execute a task.

    Args:
        prompt: The prompt to send
        model: Model to use
        root: Working directory
        role: Role name (planner, executor, evaluator)
        session_id: Optional session to continue (None = new session)
        title: Title for session (will be generated if None and no session_id)
        timeout: Timeout in seconds (None = no timeout)

    Returns:
        OpenCodeResult with success status, session_id, and title
    """
    # Generate title for new session if not provided
    new_title = None
    if session_id is None:
        if title is None:
            new_title = generate_session_title(role)
        else:
            new_title = title

    cmd = build_opencode_command(prompt, model, root, session_id, new_title)

    logger.info(
        "Calling opencode (model=%s, role=%s, session=%s, title=%s, timeout=%s)",
        model,
        role,
        session_id or "new",
        new_title or "existing",
        timeout or "none",
    )

    try:
        result = subprocess.run(
            cmd,
            cwd=root,
            timeout=timeout,
        )

        success = result.returncode == 0

        if success:
            logger.info("opencode call succeeded")
        else:
            logger.warning("opencode call failed with return code %d", result.returncode)

        # If this was a new session and it succeeded, find the session_id by title
        found_session_id = None
        if success and session_id is None and new_title:
            found_session_id = get_session_id_by_title(new_title)
            if found_session_id:
                logger.info(
                    "New session created: %s with title: %s",
                    found_session_id,
                    new_title,
                )

        return OpenCodeResult(
            success=success, session_id=found_session_id, title=new_title
        )

    except subprocess.TimeoutExpired:
        logger.error("opencode call timed out after %d seconds", timeout)
        return OpenCodeResult(success=False, session_id=None, title=new_title)

    except FileNotFoundError:
        logger.error("opencode CLI not found")
        return OpenCodeResult(success=False, session_id=None, title=new_title)