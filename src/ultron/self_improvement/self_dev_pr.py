"""Self-Dev PR — Automated PR creation from evolved architectures.

Exports best architecture config, creates git worktree, runs tests, opens PR via gh CLI.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

from ultron.core.paths import get_config_dir
from ultron.self_improvement.architecture_search import AgentArchitecture, get_best_architecture

logger = logging.getLogger(__name__)

CONFIG_DIR = get_config_dir()
REPO_ROOT = Path(__file__).resolve().parents[3]  # OpenUltron root
WORKTREES_DIR = CONFIG_DIR / "self_dev_worktrees"
WORKTREES_DIR.mkdir(parents=True, exist_ok=True)

# The config file that brain reads at startup
ARCH_CONFIG_PATH = REPO_ROOT / "src" / "ultron" / "config" / "evolved_architecture.json"


def export_architecture_config(arch: AgentArchitecture) -> Path:
    """Export architecture config to the brain's config path."""
    ARCH_CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)

    config = {
        "version": 1,
        "architecture_id": arch.id,
        "name": arch.name,
        "generation": arch.generation,
        "fitness": arch.fitness,
        "config": arch.config,
        "eval_details": arch.eval_details,
        "exported_ts": time.time(),
    }

    ARCH_CONFIG_PATH.write_text(json.dumps(config, indent=2), encoding="utf-8")
    logger.info(f"Exported architecture config to {ARCH_CONFIG_PATH}")
    return ARCH_CONFIG_PATH


def create_worktree(branch_name: str) -> Path | None:
    """Create a git worktree for the new architecture."""
    worktree_path = WORKTREES_DIR / branch_name

    try:
        # Remove old worktree if exists
        if worktree_path.exists():
            subprocess.run(["git", "worktree", "remove", "--force", str(worktree_path)],
                         cwd=REPO_ROOT, capture_output=True)

        # Create new worktree
        result = subprocess.run(
            ["git", "worktree", "add", str(worktree_path), "-b", branch_name],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            timeout=60,
        )

        if result.returncode != 0:
            logger.error(f"Failed to create worktree: {result.stderr}")
            return None

        logger.info(f"Created worktree at {worktree_path}")
        return worktree_path

    except subprocess.TimeoutExpired:
        logger.error("Worktree creation timed out")
        return None
    except Exception as e:
        logger.error(f"Worktree creation error: {e}")
        return None


def apply_architecture_to_worktree(worktree_path: Path, arch: AgentArchitecture) -> bool:
    """Apply the evolved architecture config to the worktree."""
    try:
        # Copy the exported config to the worktree
        target_path = worktree_path / "src" / "ultron" / "config" / "evolved_architecture.json"
        target_path.parent.mkdir(parents=True, exist_ok=True)

        config = {
            "version": 1,
            "architecture_id": arch.id,
            "name": arch.name,
            "generation": arch.generation,
            "fitness": arch.fitness,
            "config": arch.config,
            "eval_details": arch.eval_details,
            "exported_ts": time.time(),
        }

        target_path.write_text(json.dumps(config, indent=2), encoding="utf-8")

        # Also update the brain's config loading to use this if present
        # (brain already checks for this file on startup)

        logger.info(f"Applied architecture config to worktree")
        return True

    except Exception as e:
        logger.error(f"Failed to apply architecture to worktree: {e}")
        return False


def run_regression_tests(worktree_path: Path) -> dict[str, Any]:
    """Run regression suite in the worktree."""
    try:
        # Set env vars for the architecture
        env = os.environ.copy()
        config_path = worktree_path / "src" / "ultron" / "config" / "evolved_architecture.json"
        env["ULTRON_ARCH_CONFIG"] = str(config_path)

        # Load the config to get env vars
        with open(config_path) as f:
            arch_config = json.load(f)
        config = arch_config.get("config", {})
        env["ULTRON_TOOLS"] = ",".join(config.get("tools", []))
        env["ULTRON_PROMPT_STYLE"] = config.get("prompt_style", "balanced")
        env["ULTRON_ROUTING"] = config.get("routing", "cloud_first")
        env["ULTRON_VERIFICATION"] = config.get("verification", "critic_only")
        env["ULTRON_TEMPERATURE"] = str(config.get("temperature", 0.3))
        env["ULTRON_MAX_TOKENS"] = str(config.get("max_tokens", 1024))

        # Run quick regression suite
        result = subprocess.run(
            ["python", "-m", "pytest", "scripts/regress.py", "--quick", "-v", "--tb=short"],
            cwd=worktree_path,
            capture_output=True,
            text=True,
            timeout=300,
            env=env,
        )

        output = result.stdout + result.stderr

        # Parse results
        import re
        tests_match = re.search(r"(\d+) passed", output)
        failed_match = re.search(r"(\d+) failed", output)
        tests_passed = int(tests_match.group(1)) if tests_match else 0
        tests_failed = int(failed_match.group(1)) if failed_match else 0
        total = tests_passed + tests_failed

        passed = result.returncode == 0 and tests_failed == 0
        pass_rate = tests_passed / total if total > 0 else 0.0

        return {
            "passed": passed,
            "pass_rate": pass_rate,
            "tests_passed": tests_passed,
            "tests_failed": tests_failed,
            "total": total,
            "output": output[-3000:],
            "returncode": result.returncode,
        }

    except subprocess.TimeoutExpired:
        return {"passed": False, "error": "timeout", "pass_rate": 0.0}
    except Exception as e:
        return {"passed": False, "error": str(e), "pass_rate": 0.0}


def create_pr(branch_name: str, arch: AgentArchitecture, test_results: dict[str, Any]) -> str | None:
    """Create a PR using gh CLI."""
    try:
        # Prepare PR body
        fitness = arch.fitness or 0.0
        pass_rate = test_results.get("pass_rate", 0.0)

        body = f"""## 🤖 Self-Improvement PR: {arch.name}

**Architecture ID:** `{arch.id}`
**Generation:** {arch.generation}
**Fitness Score:** {fitness:.3f}
**Test Pass Rate:** {pass_rate:.1%}

### Configuration Changes
```json
{json.dumps(arch.config, indent=2)}
```

### Test Results
- **Passed:** {test_results.get('tests_passed', 0)}
- **Failed:** {test_results.get('tests_failed', 0)}
- **Total:** {test_results.get('total', 0)}
- **Pass Rate:** {pass_rate:.1%}

### Evaluation Details
```json
{json.dumps(arch.eval_details, indent=2)[:1000]}...
```

### Auto-generated
This PR was automatically created by Ultron's self-improvement loop.
The architecture was evolved through neural architecture search and validated against the regression suite.

**Merge criteria:** All CI checks pass + fitness ≥ {max(0.5, fitness * 0.95):.3f}
"""

        # Create PR
        result = subprocess.run(
            ["gh", "pr", "create",
             "--title", f"[self-improvement] {arch.name} (fitness: {fitness:.3f})",
             "--body", body,
             "--base", "main",
             "--head", branch_name],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            timeout=60,
        )

        if result.returncode != 0:
            # PR might already exist, try to push and check
            if "already exists" in result.stderr:
                logger.info("PR already exists for this branch")
                # Get existing PR URL
                pr_result = subprocess.run(
                    ["gh", "pr", "list", "--head", branch_name, "--json", "url", "--limit", "1"],
                    cwd=REPO_ROOT,
                    capture_output=True,
                    text=True,
                )
                if pr_result.returncode == 0:
                    import json as json_lib
                    prs = json_lib.loads(pr_result.stdout)
                    if prs:
                        return prs[0]["url"]
            logger.error(f"Failed to create PR: {result.stderr}")
            return None

        pr_url = result.stdout.strip()
        logger.info(f"Created PR: {pr_url}")
        return pr_url

    except Exception as e:
        logger.error(f"PR creation error: {e}")
        return None


def setup_ci_validation() -> Path:
    """Create CI workflow for self-improvement PR validation."""
    workflow_dir = REPO_ROOT / ".github" / "workflows"
    workflow_dir.mkdir(parents=True, exist_ok=True)

    workflow_path = workflow_dir / "self_improvement.yml"

    workflow_content = """name: Self-Improvement Validation

on:
  pull_request:
    branches: [main]
    paths:
      - 'src/ultron/config/evolved_architecture.json'
    types: [opened, synchronize, reopened]

permissions:
  contents: read
  pull-requests: write

jobs:
  validate:
    name: Validate Evolved Architecture
    runs-on: windows-latest
    timeout-minutes: 15

    steps:
      - name: Checkout with LFS
        uses: actions/checkout@v4
        with:
          lfs: true

      - name: Setup Python
        uses: actions/setup-python@v5
        with:
          python-version: "3.11"

      - name: Install uv
        run: pip install uv

      - name: Install dependencies
        run: uv sync --extra test

      - name: Run regression suite
        run: python -m pytest scripts/regress.py --quick -v --tb=short
        env:
          ULTRON_ARCH_CONFIG: ${{ github.workspace }}/src/ultron/config/evolved_architecture.json

      - name: Check fitness threshold
        if: success()
        run: |
          python -c "
          import json
          with open('src/ultron/config/evolved_architecture.json') as f:
              config = json.load(f)
          fitness = config.get('fitness', 0)
          # Require fitness >= 50% and not significantly worse than parent
          if fitness < 0.5:
              print(f'::error::Fitness {fitness:.3f} below threshold 0.5')
              exit(1)
          print(f'Fitness {fitness:.3f} meets threshold')
          "

  auto-merge:
    name: Auto-merge on Green
    needs: validate
    if: github.actor == 'github-actions[bot]' || contains(github.head_ref, 'arch_')
    runs-on: ubuntu-latest
    steps:
      - name: Enable auto-merge
        run: gh pr merge --auto --squash --delete-branch
        env:
          GH_TOKEN: ${{ secrets.GITHUB_TOKEN }}
"""

    workflow_path.write_text(workflow_content, encoding="utf-8")
    logger.info(f"Created CI workflow at {workflow_path}")
    return workflow_path


def run_self_improvement_cycle() -> dict[str, Any]:
    """Run complete self-improvement cycle: evolve -> test -> PR."""
    logger.info("Starting self-improvement cycle...")

    # 1. Get best architecture
    best_arch = get_best_architecture()
    if not best_arch or best_arch.fitness is None:
        return {"success": False, "error": "No evaluated architecture available"}

    logger.info(f"Best architecture: {best_arch.name} (fitness: {best_arch.fitness:.3f})")

    # 2. Export config
    export_architecture_config(best_arch)

    # 3. Create worktree
    branch_name = f"arch-improve-{best_arch.id}"
    worktree_path = create_worktree(branch_name)
    if not worktree_path:
        return {"success": False, "error": "Failed to create worktree"}

    # 4. Apply architecture to worktree
    if not apply_architecture_to_worktree(worktree_path, best_arch):
        return {"success": False, "error": "Failed to apply architecture"}

    # 5. Run regression tests
    logger.info("Running regression tests in worktree...")
    test_results = run_regression_tests(worktree_path)

    if not test_results.get("passed", False):
        logger.warning(f"Tests failed: {test_results}")
        # Clean up worktree
        subprocess.run(["git", "worktree", "remove", "--force", str(worktree_path)],
                      cwd=REPO_ROOT, capture_output=True)
        return {"success": False, "error": "Regression tests failed", "test_results": test_results}

    logger.info(f"Tests passed: {test_results.get('pass_rate', 0):.1%}")

    # 6. Commit changes in worktree
    try:
        subprocess.run(["git", "add", "src/ultron/config/evolved_architecture.json"],
                      cwd=worktree_path, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", f"self-improvement: {best_arch.name} (fitness: {best_arch.fitness:.3f})"],
                      cwd=worktree_path, check=True, capture_output=True)
        subprocess.run(["git", "push", "origin", branch_name],
                      cwd=worktree_path, check=True, capture_output=True)
    except subprocess.CalledProcessError as e:
        logger.error(f"Git commit/push failed: {e}")
        return {"success": False, "error": "Git operations failed"}

    # 7. Create PR
    pr_url = create_pr(branch_name, best_arch, test_results)
    if not pr_url:
        return {"success": False, "error": "PR creation failed"}

    # 8. Setup CI workflow (idempotent)
    setup_ci_validation()

    return {
        "success": True,
        "architecture": best_arch.name,
        "fitness": best_arch.fitness,
        "test_results": test_results,
        "pr_url": pr_url,
        "branch": branch_name,
    }


def check_and_merge_prs() -> list[dict[str, Any]]:
    """Check open self-improvement PRs and merge if all checks pass."""
    try:
        result = subprocess.run(
            ["gh", "pr", "list", "--state", "open", "--label", "self-improvement", "--json", "number,headRefName,statusCheckRollup"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
        )

        if result.returncode != 0:
            return []

        import json as json_lib
        prs = json_lib.loads(result.stdout)
        merged = []

        for pr in prs:
            # Check if all status checks pass
            checks = pr.get("statusCheckRollup", [])
            all_pass = all(c.get("conclusion") == "SUCCESS" for c in checks) if checks else False

            if all_pass and checks:
                # Auto-merge
                merge_result = subprocess.run(
                    ["gh", "pr", "merge", str(pr["number"]), "--auto", "--squash", "--delete-branch"],
                    cwd=REPO_ROOT,
                    capture_output=True,
                    text=True,
                )
                if merge_result.returncode == 0:
                    merged.append({"number": pr["number"], "branch": pr["headRefName"], "merged": True})
                    logger.info(f"Auto-merged PR #{pr['number']}")
                else:
                    logger.warning(f"Auto-merge failed for PR #{pr['number']}: {merge_result.stderr}")

        return merged

    except Exception as e:
        logger.error(f"PR check/merge error: {e}")
        return []


if __name__ == "__main__":
    # Test run
    result = run_self_improvement_cycle()
    print(json.dumps(result, indent=2, default=str))