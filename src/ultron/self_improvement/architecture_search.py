"""Architecture Search — Neural Architecture Search for Agent Structure.

Automatically discovers optimal agent configurations:
- Tool combinations
- Prompt structures
- Model routing rules
- Planning horizons
- Verification strategies

Uses evolutionary search with regression suite as fitness function.
"""

from __future__ import annotations

import json
import os
import random
import sqlite3
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ultron.core.paths import get_config_dir

CONFIG_DIR = get_config_dir()
ARCH_SEARCH_DB = CONFIG_DIR / "architecture_search.db"

_lock = threading.Lock()


@dataclass
class AgentArchitecture:
    id: str
    name: str
    config: dict[str, Any]          # Full architecture config
    parent_ids: list[str]           # For lineage tracking
    generation: int
    fitness: float | None = None    # Regression suite score
    eval_details: dict = field(default_factory=dict)
    created_ts: float = field(default_factory=time.time)
    status: str = "pending"         # pending, evaluating, evaluated, archived


# Search space definition
SEARCH_SPACE = {
    # Tool selection
    "tool_sets": [
        ["get_weather", "web_search", "check_email", "draft_email"],
        ["get_weather", "web_search", "app_usage", "check_email", "draft_email"],
        ["get_weather", "web_search", "check_email", "draft_email", "browser_open", "browser_read"],
        ["get_weather", "web_search", "app_usage", "check_email", "draft_email", "desktop_click", "desktop_keys"],
        ["get_weather", "web_search", "app_usage", "check_email", "draft_email", "calendar_events", "add_calendar_event"],
    ],

    # Prompt templates
    "prompt_styles": [
        "concise",      # Ultra-short responses
        "balanced",     # Current default
        "detailed",     # Explanatory
        "technical",    # Developer-focused
    ],

    # Model routing
    "routing_strategies": [
        "cloud_first",          # Try cloud, fallback local
        "local_first",          # Try local, fallback cloud
        "task_based",           # Route by task type
        "cost_optimized",       # Prefer free models
        "quality_optimized",    # Prefer best models
    ],

    # Planning horizons
    "planning_horizons": [
        {"h0": True, "h1": False, "h2": False, "h3": False},   # Reactive only
        {"h0": True, "h1": True, "h2": False, "h3": False},    # Session planning
        {"h0": True, "h1": True, "h2": True, "h3": False},     # Daily planning
        {"h0": True, "h1": True, "h2": True, "h3": True},      # Full hierarchy
    ],

    # Verification
    "verification_modes": [
        "none",           # No verification
        "critic_only",    # LLM critic only
        "critic+tools",   # Critic + tool verification
        "full",           # Critic + tools + contingency
    ],

    # Temperature
    "temperatures": [0.1, 0.2, 0.3, 0.5, 0.7],

    # Max tokens
    "max_tokens": [512, 1024, 2048, 4096],
}


def _get_db() -> sqlite3.Connection:
    ARCH_SEARCH_DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(ARCH_SEARCH_DB, timeout=30)
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript("""
        CREATE TABLE IF NOT EXISTS architectures (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            config TEXT NOT NULL,
            parent_ids TEXT NOT NULL,
            generation INTEGER NOT NULL,
            fitness REAL,
            eval_details TEXT,
            created_ts REAL NOT NULL,
            status TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_arch_gen ON architectures(generation);
        CREATE INDEX IF NOT EXISTS idx_arch_fitness ON architectures(fitness);
        CREATE INDEX IF NOT EXISTS idx_arch_status ON architectures(status);
    """)
    return con


def random_architecture(name: str = "", generation: int = 0, parents: list[str] | None = None) -> AgentArchitecture:
    """Generate a random architecture from search space."""
    config = {
        "tools": random.choice(SEARCH_SPACE["tool_sets"]),
        "prompt_style": random.choice(SEARCH_SPACE["prompt_styles"]),
        "routing": random.choice(SEARCH_SPACE["routing_strategies"]),
        "planning": random.choice(SEARCH_SPACE["planning_horizons"]),
        "verification": random.choice(SEARCH_SPACE["verification_modes"]),
        "temperature": random.choice(SEARCH_SPACE["temperatures"]),
        "max_tokens": random.choice(SEARCH_SPACE["max_tokens"]),
    }

    arch_id = f"arch_{int(time.time() * 1000)}_{random.randint(1000, 9999)}"
    return AgentArchitecture(
        id=arch_id,
        name=name or arch_id,
        config=config,
        parent_ids=parents or [],
        generation=generation,
    )


def mutate_architecture(parent: AgentArchitecture, mutation_rate: float = 0.3) -> AgentArchitecture:
    """Create mutated offspring from parent."""
    config = parent.config.copy()

    for key in config:
        if random.random() < mutation_rate:
            if key in SEARCH_SPACE:
                config[key] = random.choice(SEARCH_SPACE[key])

    child_id = f"arch_{int(time.time() * 1000)}_{random.randint(1000, 9999)}"
    return AgentArchitecture(
        id=child_id,
        name=f"{parent.name}_mut{parent.generation + 1}",
        config=config,
        parent_ids=[parent.id],
        generation=parent.generation + 1,
    )


def crossover(parent1: AgentArchitecture, parent2: AgentArchitecture) -> AgentArchitecture:
    """Combine two parent architectures."""
    config = {}
    for key in parent1.config:
        config[key] = random.choice([parent1.config[key], parent2.config[key]])

    child_id = f"arch_{int(time.time() * 1000)}_{random.randint(1000, 9999)}"
    return AgentArchitecture(
        id=child_id,
        name=f"cross_{parent1.generation}_{parent2.generation}",
        config=config,
        parent_ids=[parent1.id, parent2.id],
        generation=max(parent1.generation, parent2.generation) + 1,
    )


def save_architecture(arch: AgentArchitecture) -> None:
    """Save architecture to database."""
    with _lock, _get_db() as con:
        con.execute(
            """INSERT OR REPLACE INTO architectures
               (id, name, config, parent_ids, generation, fitness, eval_details, created_ts, status)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                arch.id,
                arch.name,
                json.dumps(arch.config),
                json.dumps(arch.parent_ids),
                arch.generation,
                arch.fitness,
                json.dumps(arch.eval_details),
                arch.created_ts,
                arch.status,
            ),
        )


def get_architecture(arch_id: str) -> AgentArchitecture | None:
    """Load architecture by ID."""
    with _get_db() as con:
        row = con.execute(
            "SELECT id, name, config, parent_ids, generation, fitness, eval_details, created_ts, status FROM architectures WHERE id = ?",
            (arch_id,),
        ).fetchone()

    if row:
        return AgentArchitecture(
            id=row[0],
            name=row[1],
            config=json.loads(row[2]),
            parent_ids=json.loads(row[3]),
            generation=row[4],
            fitness=row[5],
            eval_details=json.loads(row[6] or "{}"),
            created_ts=row[7],
            status=row[8],
        )
    return None


def get_top_architectures(limit: int = 10, generation: int | None = None) -> list[AgentArchitecture]:
    """Get best architectures by fitness."""
    with _get_db() as con:
        if generation is not None:
            rows = con.execute(
                "SELECT id, name, config, parent_ids, generation, fitness, eval_details, created_ts, status FROM architectures WHERE generation = ? AND fitness IS NOT NULL ORDER BY fitness DESC LIMIT ?",
                (generation, limit),
            ).fetchall()
        else:
            rows = con.execute(
                "SELECT id, name, config, parent_ids, generation, fitness, eval_details, created_ts, status FROM architectures WHERE fitness IS NOT NULL ORDER BY fitness DESC LIMIT ?",
                (limit,),
            ).fetchall()

    return [
        AgentArchitecture(
            id=r[0], name=r[1], config=json.loads(r[2]), parent_ids=json.loads(r[3]),
            generation=r[4], fitness=r[5], eval_details=json.loads(r[6] or "{}"),
            created_ts=r[7], status=r[8],
        )
        for r in rows
    ]


def get_pending_architectures(limit: int = 100) -> list[AgentArchitecture]:
    """Get architectures waiting for evaluation."""
    with _get_db() as con:
        rows = con.execute(
            "SELECT id, name, config, parent_ids, generation, fitness, eval_details, created_ts, status FROM architectures WHERE status = 'pending' ORDER BY created_ts LIMIT ?",
            (limit,),
        ).fetchall()

    return [
        AgentArchitecture(
            id=r[0], name=r[1], config=json.loads(r[2]), parent_ids=json.loads(r[3]),
            generation=r[4], fitness=r[5], eval_details=json.loads(r[6] or "{}"),
            created_ts=r[7], status=r[8],
        )
        for r in rows
    ]


def evaluate_architecture(arch: AgentArchitecture, test_suite: str = "scripts/regress.py --quick") -> dict[str, Any]:
    """Evaluate architecture by running regression suite with its config."""
    import subprocess
    import tempfile

    # Create temporary config file
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
        json.dump(arch.config, f)
        config_path = f.name

    try:
        # Set environment variables for the architecture
        env = os.environ.copy()
        env["ULTRON_ARCH_CONFIG"] = config_path
        env["ULTRON_TOOLS"] = ",".join(arch.config["tools"])
        env["ULTRON_PROMPT_STYLE"] = arch.config["prompt_style"]
        env["ULTRON_ROUTING"] = arch.config["routing"]
        env["ULTRON_VERIFICATION"] = arch.config["verification"]
        env["ULTRON_TEMPERATURE"] = str(arch.config["temperature"])
        env["ULTRON_MAX_TOKENS"] = str(arch.config["max_tokens"])

        # Run regression suite
        start = time.time()
        result = subprocess.run(
            ["python", "-m", "pytest", "scripts/regress.py", "--quick", "-v"],
            capture_output=True,
            text=True,
            timeout=300,
            env=env,
            cwd=Path(__file__).resolve().parents[3],
        )
        elapsed = time.time() - start

        # Parse results
        passed = result.returncode == 0
        output = result.stdout + result.stderr

        # Extract metrics
        import re
        tests_match = re.search(r"(\d+) passed", output)
        failed_match = re.search(r"(\d+) failed", output)
        tests_passed = int(tests_match.group(1)) if tests_match else 0
        tests_failed = int(failed_match.group(1)) if failed_match else 0
        total = tests_passed + tests_failed

        fitness = tests_passed / total if total > 0 else 0.0

        # Penalize for time
        fitness *= max(0.5, 1.0 - elapsed / 300)

        return {
            "fitness": fitness,
            "passed": tests_passed,
            "failed": tests_failed,
            "total": total,
            "elapsed_seconds": elapsed,
            "passed_bool": passed,
            "output": output[-2000:],  # Last 2000 chars
        }

    except subprocess.TimeoutExpired:
        return {"fitness": 0.0, "error": "timeout", "elapsed_seconds": 300}
    except Exception as e:
        return {"fitness": 0.0, "error": str(e)}
    finally:
        try:
            os.unlink(config_path)
        except Exception:
            pass


def run_generation(population_size: int = 20, elite_size: int = 5, generations: int = 10) -> list[AgentArchitecture]:
    """Run evolutionary architecture search."""
    # Initialize population
    population = []
    for i in range(population_size):
        arch = random_architecture(f"gen0_{i}", generation=0)
        save_architecture(arch)
        population.append(arch)

    for gen in range(generations):
        print(f"\n=== Generation {gen} ===")

        # Evaluate pending
        pending = [a for a in population if a.fitness is None]
        for arch in pending:
            print(f"  Evaluating {arch.name}...")
            arch.status = "evaluating"
            save_architecture(arch)

            result = evaluate_architecture(arch)
            arch.fitness = result.get("fitness", 0.0)
            arch.eval_details = result
            arch.status = "evaluated"
            save_architecture(arch)
            print(f"    Fitness: {arch.fitness:.3f}")

        # Sort by fitness
        population.sort(key=lambda a: a.fitness or 0, reverse=True)

        # Print top
        for i, arch in enumerate(population[:5]):
            print(f"  {i+1}. {arch.name}: {arch.fitness:.3f}")

        # Elitism: keep top
        elite = population[:elite_size]

        # Generate next generation
        new_population = elite.copy()
        while len(new_population) < population_size:
            if random.random() < 0.7 and len(elite) >= 2:
                # Crossover
                p1, p2 = random.sample(elite, 2)
                child = crossover(p1, p2)
            else:
                # Mutation
                parent = random.choice(elite)
                child = mutate_architecture(parent)

            save_architecture(child)
            new_population.append(child)

        population = new_population

    # Final evaluation of last generation
    pending = [a for a in population if a.fitness is None]
    for arch in pending:
        result = evaluate_architecture(arch)
        arch.fitness = result.get("fitness", 0.0)
        arch.eval_details = result
        arch.status = "evaluated"
        save_architecture(arch)

    population.sort(key=lambda a: a.fitness or 0, reverse=True)
    return population


def get_best_architecture() -> AgentArchitecture | None:
    """Get the highest-fitness architecture overall."""
    tops = get_top_architectures(limit=1)
    return tops[0] if tops else None


def export_architecture(arch: AgentArchitecture, path: Path) -> None:
    """Export architecture as config file."""
    path.write_text(json.dumps(arch.config, indent=2), encoding="utf-8")


if __name__ == "__main__":
    # Quick test
    arch = random_architecture("test_arch", 0)
    print("Random architecture:")
    print(json.dumps(arch.config, indent=2))

    # Test mutation
    mutated = mutate_architecture(arch)
    print("\nMutated:")
    print(json.dumps(mutated.config, indent=2))

    # Test crossover
    arch2 = random_architecture("test_arch2", 0)
    crossed = crossover(arch, arch2)
    print("\nCrossed:")
    print(json.dumps(crossed.config, indent=2))