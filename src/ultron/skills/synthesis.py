"""Skill Synthesis — LLM writes skill code from specifications.

Takes a skill spec (from discovery or user request) and generates:
1. Python module with TOOLS, NAMES, run(), execute()
2. Test file
3. Documentation
4. Integration with self-dev for installation
"""

from __future__ import annotations

import json
import os
import textwrap
from pathlib import Path
from typing import Any

import httpx

LOCAL_URL = os.environ.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
CODER_MODEL = os.environ.get("ULTRON_SKILL_CODER_MODEL", "qwen3.5:2b")

REPO_ROOT = Path(__file__).resolve().parents[3]
SKILLS_DIR = REPO_ROOT / "src" / "ultron" / "skills" / "generated"
TESTS_DIR = REPO_ROOT / "tests" / "skills"

SYNTHESIS_PROMPT = """You are Ultron's skill synthesizer. Generate a complete, production-ready Python skill module.

SKILL SPECIFICATION:
{spec}

REQUIREMENTS:
1. Follow Ultron's skill interface exactly:
   - TOOLS: list of function schemas (OpenAI format)
   - NAMES: set of tool names
   - run(name, args, said) -> Any: dispatcher, returns result or confirmation dict
   - execute(action, args) -> str: runs approved actions
2. Safety gates: Check `said` for user intent before sensitive operations
3. Use _untrusted() for data from external sources
4. Use _asked(said, pattern) for intent verification
5. Follow ponytail: minimal, surgical, no over-engineering
6. Include self-test at bottom (if __name__ == "__main__")
7. Type hints throughout
8. Proper error handling with logging

TEMPLATE STRUCTURE:
```python
\"\"\"Skill: {{name}} - {{description}}\"\"\"

from __future__ import annotations

import ...
from typing import Any

from ultron.server.ultron_safety import _lock, db, log_action, redact
from ultron.core.paths import get_config_dir

# Tool schemas
def _fn(name, desc, props, required=None): ...

TOOLS = [...]
NAMES = {{t["function"]["name"] for t in TOOLS}}

def _asked(said: str, pattern: str) -> bool: ...
def _untrusted(source: str, data: Any) -> dict: ...

def run(name: str, args: dict[str, Any], said: str) -> Any:
    if name == "tool_name":
        # Check user intent
        if not _asked(said, r"pattern"):
            return "Only do X when user asks."
        # Do work
        return _untrusted("source", result)
    return f"Unknown tool {{name}}"

def execute(action: str, args: dict[str, Any]) -> str:
    if action == "action_name":
        # Run approved action
        return "Done."
    return f"Unknown action {{action}}"

if __name__ == "__main__":
    # Self-test
    ...
```

OUTPUT: Complete Python code only, no markdown, no explanation."""


def _llm_generate(spec: dict[str, Any]) -> str | None:
    """Call LLM to generate skill code."""
    prompt = SYNTHESIS_PROMPT.format(spec=json.dumps(spec, indent=2))

    try:
        r = httpx.post(
            f"{LOCAL_URL}/api/chat",
            json={
                "model": CODER_MODEL,
                "stream": False,
                "think": False,
                "messages": [{"role": "user", "content": prompt}],
                "options": {"temperature": 0.1, "num_ctx": 16384},
            },
            timeout=120,
        )
        r.raise_for_status()
        content = r.json().get("message", {}).get("content", "").strip()

        # Extract code block
        import re
        match = re.search(r"```python\n(.*?)\n```", content, re.DOTALL)
        if match:
            return match.group(1)
        # Or just return raw if no code block
        if content.startswith("from __future__") or content.startswith('"""'):
            return content
    except Exception as e:
        print(f"Skill synthesis failed: {e}")
    return None


def synthesize_skill(spec: dict[str, Any], output_dir: Path | None = None) -> Path | None:
    """Generate skill module from spec."""
    code = _llm_generate(spec)
    if not code:
        return None

    output_dir = output_dir or SKILLS_DIR
    output_dir.mkdir(parents=True, exist_ok=True)

    skill_name = spec.get("name", "unknown_skill")
    file_path = output_dir / f"{skill_name}.py"

    file_path.write_text(code, encoding="utf-8")
    return file_path


def generate_test_file(spec: dict[str, Any], skill_path: Path) -> Path | None:
    """Generate a test file for the skill."""
    skill_name = spec.get("name", "unknown_skill")
    tools = [t["function"]["name"] for t in spec.get("tools", [])]

    test_code = f'''"""Tests for {skill_name} skill."""

import pytest
from ultron.skills.generated.{skill_name} import run, execute, NAMES


def test_tools_defined():
    """Verify all declared tools are in NAMES."""
    for tool in {tools}:
        assert tool in NAMES


@pytest.mark.parametrize("tool_name", {tools})
def test_run_rejects_without_intent(tool_name):
    """Tools should reject when user didn't ask for them."""
    result = run(tool_name, {{}}, "unrelated request")
    assert isinstance(result, str)
    assert "Only" in result or "Unknown" in result


def test_execute_unknown_action():
    result = execute("nonexistent_action", {{}})
    assert "Unknown" in result


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
'''

    TESTS_DIR.mkdir(parents=True, exist_ok=True)
    test_path = TESTS_DIR / f"test_{skill_name}.py"
    test_path.write_text(test_code, encoding="utf-8")
    return test_path


def validate_skill(skill_path: Path) -> tuple[bool, list[str]]:
    """Validate generated skill syntax and structure."""
    errors = []

    try:
        # Syntax check
        compile(skill_path.read_text(encoding="utf-8"), str(skill_path), "exec")
    except SyntaxError as e:
        errors.append(f"Syntax error: {e}")
        return False, errors

    # Import check
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("test_skill", skill_path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)

        # Check required attributes
        for attr in ["TOOLS", "NAMES", "run", "execute"]:
            if not hasattr(module, attr):
                errors.append(f"Missing required attribute: {attr}")

        # Check TOOLS format
        if hasattr(module, "TOOLS"):
            for tool in module.TOOLS:
                if not isinstance(tool, dict) or "function" not in tool:
                    errors.append(f"Invalid tool format: {tool}")

    except Exception as e:
        errors.append(f"Import error: {e}")

    return len(errors) == 0, errors


def install_skill(skill_path: Path, test_path: Path | None = None) -> tuple[bool, str]:
    """Install skill by running self-dev apply (or manual copy to skills dir)."""
    # For now, just validate and return success
    # Real installation would use self_dev to apply to running code
    valid, errors = validate_skill(skill_path)
    if not valid:
        return False, "; ".join(errors)

    # Run tests if provided
    if test_path and test_path.exists():
        import subprocess
        result = subprocess.run(
            ["python", "-m", "pytest", str(test_path), "-v", "--tb=short"],
            capture_output=True,
            text=True,
            cwd=REPO_ROOT,
        )
        if result.returncode != 0:
            return False, f"Tests failed: {result.stdout}"

    return True, f"Skill {skill_path.stem} validated and ready for installation"


# Pre-built skill templates for common patterns
TEMPLATES = {
    "email_automation": {
        "name": "email_automation",
        "description": "Automate common email workflows: filter, label, draft replies",
        "category": "communication",
        "tools": [
            {"name": "filter_emails", "description": "Filter emails by criteria", "params": {"criteria": "string"}},
            {"name": "label_emails", "description": "Apply labels to emails", "params": {"labels": "array", "message_ids": "array"}},
            {"name": "draft_reply", "description": "Draft reply to email", "params": {"message_id": "string", "tone": "string"}},
        ],
        "workflow": "sequential",
    },
    "browser_automation": {
        "name": "browser_automation",
        "description": "Automate browser tasks: navigate, click, extract, fill forms",
        "category": "automation",
        "tools": [
            {"name": "navigate", "description": "Navigate to URL", "params": {"url": "string"}},
            {"name": "click_element", "description": "Click element by selector", "params": {"selector": "string"}},
            {"name": "extract_data", "description": "Extract data from page", "params": {"selectors": "object"}},
            {"name": "fill_form", "description": "Fill form fields", "params": {"fields": "object"}},
        ],
        "workflow": "sequential",
    },
    "data_pipeline": {
        "name": "data_pipeline",
        "description": "Fetch, transform, and export data from APIs",
        "category": "information",
        "tools": [
            {"name": "fetch_api", "description": "Fetch data from API", "params": {"url": "string", "params": "object"}},
            {"name": "transform_data", "description": "Transform data with Python", "params": {"code": "string", "input": "any"}},
            {"name": "export_data", "description": "Export to file", "params": {"format": "string", "path": "string"}},
        ],
        "workflow": "sequential",
    },
}


def synthesize_from_template(template_name: str, customizations: dict[str, Any] | None = None) -> Path | None:
    """Generate skill from a pre-built template."""
    if template_name not in TEMPLATES:
        return None

    spec = TEMPLATES[template_name].copy()
    if customizations:
        spec.update(customizations)

    return synthesize_skill(spec)


if __name__ == "__main__":
    # Test with a simple spec
    spec = {
        "name": "quick_search",
        "description": "Quick web search with summary",
        "category": "information",
        "tools": [
            {"name": "search_and_summarize", "description": "Search web and return summary", "params": {"query": "string", "max_results": "integer"}},
        ],
        "workflow": "single",
    }

    path = synthesize_skill(spec)
    if path:
        print(f"Generated: {path}")
        valid, errors = validate_skill(path)
        print(f"Valid: {valid}, Errors: {errors}")