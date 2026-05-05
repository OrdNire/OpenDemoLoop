# Open Demo Loop

An orchestration framework that coordinates OpenCode CLI through three roles: Planner, Executor, and Evaluator.

## Workflow

```
User Request → Planner generates plan → Negotiation → Execution
                    ↓                        ↓              ↓
               plan.json               PROTOCOL.md      EVAL.md
```

### Three-Role Collaboration

| Role | Responsibility |
|------|------|
| **Planner** | Breaks down user request into executable sub-task sequence |
| **Executor** | Implements tasks, responds to evaluation with actual code output |
| **Evaluator** | Defines evaluation criteria, validates results, decides whether to proceed |

### Execution Phases

1. **Plan Phase**: Planner generates `plan.json`, decomposing tasks
2. **Negotiation Phase**: Executor and Evaluator negotiate execution strategy and evaluation criteria, reaching consensus in `PROTOCOL.md`
3. **Execution Phase**: Executor implements, Evaluator evaluates, iterates until criteria are met

## Installation

```bash
pip install -e .
```

Or install from source:

```bash
git clone https://github.com/your-org/open-demo-loop.git
cd open-demo-loop
pip install -e .
```

## Usage

### Basic Usage

```bash
open-demo-loop --prompt "Create a Todo application" --workspace ./my-project
```

### Interactive Mode

Without `--prompt`, enters interactive mode:

```bash
open-demo-loop
# System will prompt for task description
```

### Parameters

| Parameter | Description | Default |
|-----------|-------------|---------|
| `-p, --prompt` | Task description | Interactive input |
| `-w, --workspace` | Working directory | Current directory |
| `--planner-model` | Model for Planner | bailian-coding-plan/qwen3.6-plus |
| `--executor-model` | Model for Executor | bailian-coding-plan/qwen3.6-plus |
| `--evaluator-model` | Model for Evaluator | bailian-coding-plan/qwen3.6-plus |
| `-t, --timeout` | Timeout in seconds | No limit |
| `-v, --verbose` | Verbose logging | Off |

## Project Structure

```
.open-demo-loop/
├── config.yaml          # Configuration file
├── plan/
│   └── plan.json        # Task plan
└── task/
    ├── task-01/
    │   ├── PROTOCOL.md      # Negotiated protocol
    │   ├── EVAL.md          # Evaluation record
    │   ├── .PROTOCOL_NEXT   # Negotiation complete signal
    │   └── .TASK_NEXT       # Task complete signal
    ├── task-02/
    └── task-03/
```

## Dependencies

- Python >= 3.10
- Click >= 8.0
- PyYAML >= 6.0
- [OpenCode CLI](https://github.com/opencode-ai/opencode) (requires separate installation)

## Development

### Running Tests

```bash
pip install -e ".[dev]"
pytest test/ -v
```

### Project Modules

| File | Function |
|------|----------|
| `odl_cli.py` | CLI entry point |
| `odl_core.py` | Core orchestration logic |
| `odl_files.py` | File operations |
| `odl_opencode.py` | OpenCode CLI integration |
| `prompts/en/*.md` | Role prompt templates |

## License

MIT