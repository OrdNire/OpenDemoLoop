"""End-to-end test for open-demo-loop CLI."""

import subprocess
import sys
import tempfile
from pathlib import Path

import pytest


def run_cli(args: list[str], timeout: int = 10) -> subprocess.CompletedProcess:
    """Run open-demo-loop CLI with given arguments."""
    cmd = ["open-demo-loop"] + args
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)


class TestCLIHelp:
    """Test CLI help and version commands."""

    def test_help(self):
        """Test --help output."""
        result = run_cli(["--help"])
        assert result.returncode == 0
        assert "Dev-Harness" in result.stdout or "open-demo-loop" in result.stdout

    def test_version(self):
        """Test --version output."""
        result = run_cli(["--version"])
        assert result.returncode == 0
        assert "0.1.0" in result.stdout


class TestFileOperations:
    """Test file operations module."""

    def test_config_save_load(self):
        """Test config save and load roundtrip."""
        sys.path.insert(0, str(Path(__file__).parent.parent))
        import odl_files

        with tempfile.TemporaryDirectory() as tmpdir:
            config = odl_files.Config(
                user_prompt="test task",
                workspace=tmpdir,
                planner_model="model-a",
                executor_model="model-b",
                evaluator_model="model-c",
                timeout=100,
            )
            config_path = Path(tmpdir) / "config.yaml"
            odl_files.save_config(config, config_path)
            loaded = odl_files.load_config(config_path)

            assert loaded.user_prompt == config.user_prompt
            assert loaded.workspace == config.workspace
            assert loaded.planner_model == config.planner_model
            assert loaded.executor_model == config.executor_model
            assert loaded.evaluator_model == config.evaluator_model
            assert loaded.timeout == config.timeout

    def test_plan_validation(self):
        """Test plan.json validation."""
        sys.path.insert(0, str(Path(__file__).parent.parent))
        import odl_files

        # Valid plan
        valid_plan = {
            "user_prompt": "test",
            "plan": {
                "task-01": "First task",
                "task-02": "Second task",
            },
        }
        assert odl_files.validate_plan_schema(valid_plan) is True

        # Invalid: missing user_prompt
        with pytest.raises(ValueError):
            odl_files.validate_plan_schema({"plan": {"task-01": "test"}})

        # Invalid: wrong key format
        with pytest.raises(ValueError):
            odl_files.validate_plan_schema({
                "user_prompt": "test",
                "plan": {"wrong-key": "test"},
            })

    def test_signal_files(self):
        """Test signal file operations."""
        sys.path.insert(0, str(Path(__file__).parent.parent))
        import odl_files

        with tempfile.TemporaryDirectory() as tmpdir:
            dir_path = Path(tmpdir)

            # Check non-existent
            assert not odl_files.check_signal_file(dir_path, odl_files.SIGNAL_PROTOCOL_NEXT)

            # Create and check
            odl_files.create_signal_file(dir_path, odl_files.SIGNAL_PROTOCOL_NEXT)
            assert odl_files.check_signal_file(dir_path, odl_files.SIGNAL_PROTOCOL_NEXT)

    def test_workspace_structure(self):
        """Test workspace structure creation."""
        sys.path.insert(0, str(Path(__file__).parent.parent))
        import odl_files

        with tempfile.TemporaryDirectory() as tmpdir:
            config = odl_files.Config(
                user_prompt="test",
                workspace=tmpdir,
                planner_model="model",
                executor_model="model",
                evaluator_model="model",
            )
            harness_dir = odl_files.create_workspace_structure(config)

            assert harness_dir.exists()
            assert harness_dir.name == ".open-demo-loop"
            assert (harness_dir / "plan" / "plan.json").exists()
            assert (harness_dir / "task").exists()
            assert (harness_dir / "config.yaml").exists()


class TestOpenCodeIntegration:
    """Test opencode integration (mocked)."""

    def test_session_title_format(self):
        """Test session title generation format."""
        sys.path.insert(0, str(Path(__file__).parent.parent))
        import odl_opencode

        title = odl_opencode.generate_session_title("planner")
        assert title.startswith("[open-demo-loop]-planner-")
        # Random number is 4 digits
        assert len(title.split("-")[-1]) == 4

    def test_command_building(self):
        """Test opencode command building."""
        sys.path.insert(0, str(Path(__file__).parent.parent))
        import odl_opencode

        # Basic command
        cmd = odl_opencode.build_opencode_command(
            prompt="test prompt",
            model="test-model",
            root="/tmp",
        )
        assert cmd[0] == "opencode"
        assert cmd[1] == "run"
        assert "--model" in cmd
        assert "test-model" in cmd
        assert "--dir" in cmd
        assert "/tmp" in cmd

        # With session_id
        cmd = odl_opencode.build_opencode_command(
            prompt="test",
            model="model",
            root="/tmp",
            session_id="session-123",
        )
        assert "-s" in cmd
        assert "session-123" in cmd


class TestPromptTemplates:
    """Test prompt template loading."""

    def test_load_templates(self):
        """Test all prompt templates can be loaded."""
        sys.path.insert(0, str(Path(__file__).parent.parent))
        import odl_core

        templates = [
            "plan_prompt",
            "protocol_exe_prompt",
            "protocol_eval_prompt",
            "run_exe_prompt",
            "run_eval_prompt",
        ]

        for name in templates:
            template = odl_core.load_prompt_template(name)
            # Test substitution works
            result = template.substitute(
                user_prompt="test",
                task_id="task-01",
                task_desc="test task",
                protocol_path="/tmp/PROTOCOL.md",
                eval_path="/tmp/EVAL.md",
                task_dir="/tmp/task-01",
                harness_dir="/tmp/.open-demo-loop",
            )
            assert "open-demo-loop" in result