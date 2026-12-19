"""Prompt Evolution — Genetic Algorithm over Prompt Templates.

Evolves system prompts, tool descriptions, and response guidelines
based on user feedback, correction patterns, and task success rates.
"""

from __future__ import annotations
import json
import logging
import os
import random
import re
import sqlite3
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ultron.core.paths import get_config_dir
from ultron.memory.preference_learner import get_preferences
from ultron.memory.vector_store import search_memories

CONFIG_DIR = get_config_dir()
PROMPT_EVO_DB = CONFIG_DIR / "prompt_evolution.db"

_lock = threading.Lock()
logger = logging.getLogger(__name__)


@dataclass
class PromptTemplate:
    id: str
    name: str
    template: str           # The prompt template with {placeholders}
    category: str           # 'system', 'tool_desc', 'response_guide', 'verification'
    placeholders: list[str] # Variables that get filled in
    fitness: float | None = None
    generation: int = 0
    parent_ids: list[str] = field(default_factory=list)
    metadata: dict = field(default_factory=dict)
    created_ts: float = field(default_factory=time.time)


# Base prompt templates to evolve from
BASE_TEMPLATES = {
    "system_concise": {
        "name": "system_concise",
        "category": "system",
        "template": """You are Ultron, a concise AI assistant.
Rules:
- Answer in 1-2 sentences MAX unless user asks for detail
- No greetings, no recaps, no "let me know" offers
- Use tools when needed, never say you can't
- If acting on PC/page, use tools NOW; never claim done without tool result
- Current time: {time}
{memory}{recent_steps}{self_awareness}""",
        "placeholders": ["time", "memory", "recent_steps", "self_awareness"],
    },
    "system_balanced": {
        "name": "system_balanced",
        "category": "system",
        "template": """You are Ultron, a helpful AI assistant with tools for live data, Gmail, PC control, and memory.
Rules:
- Keep replies short: 1-3 sentences unless detail requested
- Use tools for live data (weather, search, email, screen)
- For PC/page actions: use desktop_elements first, then desktop_click by number
- Never say done without a tool doing it
- Current time: {time}
{memory}{recent_steps}{self_awareness}""",
        "placeholders": ["time", "memory", "recent_steps", "self_awareness"],
    },
    "system_detailed": {
        "name": "system_detailed",
        "category": "system",
        "template": """You are Ultron, an advanced AI assistant with comprehensive capabilities.

AVAILABLE TOOLS:
- Live data: get_weather, web_search, app_usage
- Gmail: check_email (read), draft_email (prepare, user approves send)
- PC control: open_app, open_website, system_status, close_app, desktop_elements, desktop_click, desktop_keys, desktop_type
- Memory: remember, recall, forget
- Reminders: set_reminder, list_reminders, cancel_reminder
- Calendar: calendar_events, add_calendar_event
- Screen: read_screen (local vision)
- Media: media_control, set_brightness
- Files: find_files, open_file, move_file
- Power: lock_pc, power (sleep/restart/shutdown)

BEHAVIOR GUIDELINES:
- Use tools proactively for live data
- For PC actions: desktop_elements → desktop_click by ID
- Always verify before claiming completion
- Respect user preferences: {preferences}
- Current time: {time}
{memory}{recent_steps}{self_awareness}""",
        "placeholders": ["preferences", "time", "memory", "recent_steps", "self_awareness"],
    },
    "tool_descriptions": {
        "name": "tool_descriptions",
        "category": "tool_desc",
        "template": """{tool_descriptions}

TOOL USAGE PRINCIPLES:
- Prefer check_email over web_search for email questions
- Use get_weather for weather, web_search for everything else current
- desktop_elements first for any PC/page action
- read_screen for "what's on screen" questions
- draft_email requires user approval before sending""",
        "placeholders": ["tool_descriptions"],
    },
    "response_guide": {
        "name": "response_guide",
        "category": "response_guide",
        "template": """RESPONSE STYLE: {style}
- Verbosity: {verbosity} (0=terse, 1=detailed)
- Tone: {tone} (0=casual, 1=professional)
- Technical depth: {tech_depth} (0=simple, 1=technical)

FORMATTING:
- No markdown unless asked
- No bullet lists unless enumerating >3 items
- One short paragraph preferred
- Lead with the answer, then context if needed""",
        "placeholders": ["style", "verbosity", "tone", "tech_depth"],
    },
    "verification_critic": {
        "name": "verification_critic",
        "category": "verification",
        "template": """You are Ultron's verification critic. Check if an action actually succeeded.

Given:
1. Intended action: {action}
2. Predicted outcome: {predicted}
3. Actual result: {actual}
4. Verification criteria: {criteria}

Be SKEPTICAL. Look for:
- Hallucinations (claiming success without evidence)
- Partial results (action started but not completed)
- Silent errors (tool returned error but model ignored)
- Wrong data (stale, incorrect, placeholder)

Output JSON:
{{
  "passed": true/false,
  "confidence": 0.0-1.0,
  "issues": ["specific problem"],
  "suggestions": ["how to fix"],
  "evidence": {{}}
}}""",
        "placeholders": ["action", "predicted", "actual", "criteria"],
    },
}


def _get_db() -> sqlite3.Connection:
    PROMPT_EVO_DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(PROMPT_EVO_DB, timeout=30)
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript("""
        CREATE TABLE IF NOT EXISTS prompts (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            template TEXT NOT NULL,
            category TEXT NOT NULL,
            placeholders TEXT NOT NULL,
            fitness REAL,
            generation INTEGER NOT NULL,
            parent_ids TEXT NOT NULL,
            metadata TEXT,
            created_ts REAL NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_prompt_cat ON prompts(category);
        CREATE INDEX IF NOT EXISTS idx_prompt_fit ON prompts(fitness);
        CREATE INDEX IF NOT EXISTS idx_prompt_gen ON prompts(generation);

        CREATE TABLE IF NOT EXISTS prompt_evals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            prompt_id TEXT NOT NULL,
            metric TEXT NOT NULL,      -- 'user_satisfaction', 'correction_rate', 'task_success', 'token_efficiency'
            value REAL NOT NULL,
            context TEXT,
            ts REAL NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_pe_prompt ON prompt_evals(prompt_id);
        CREATE INDEX IF NOT EXISTS idx_pe_metric ON prompt_evals(metric);
    """)
    return con


def initialize_base_templates() -> list[PromptTemplate]:
    """Create base templates in database."""
    templates = []
    for key, data in BASE_TEMPLATES.items():
        tmpl = PromptTemplate(
            id=f"base_{key}",
            name=data["name"],
            template=data["template"],
            category=data["category"],
            placeholders=data["placeholders"],
            generation=0,
            metadata={"base": True, "variant": key},
        )
        templates.append(tmpl)
        save_template(tmpl)
    return templates


def save_template(tmpl: PromptTemplate) -> None:
    """Save prompt template to database."""
    with _lock, _get_db() as con:
        con.execute(
            """INSERT OR REPLACE INTO prompts
               (id, name, template, category, placeholders, fitness, generation, parent_ids, metadata, created_ts)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                tmpl.id,
                tmpl.name,
                tmpl.template,
                tmpl.category,
                json.dumps(tmpl.placeholders),
                tmpl.fitness,
                tmpl.generation,
                json.dumps(tmpl.parent_ids),
                json.dumps(tmpl.metadata),
                tmpl.created_ts,
            ),
        )


def get_template(template_id: str) -> PromptTemplate | None:
    """Load template by ID."""
    with _get_db() as con:
        row = con.execute(
            "SELECT id, name, template, category, placeholders, fitness, generation, parent_ids, metadata, created_ts FROM prompts WHERE id = ?",
            (template_id,),
        ).fetchone()

    if row:
        return PromptTemplate(
            id=row[0], name=row[1], template=row[2], category=row[3],
            placeholders=json.loads(row[4]), fitness=row[5], generation=row[6],
            parent_ids=json.loads(row[7]), metadata=json.loads(row[8] or "{}"),
            created_ts=row[9],
        )
    return None


def get_templates_by_category(category: str, evaluated_only: bool = False) -> list[PromptTemplate]:
    """Get all templates in a category."""
    with _get_db() as con:
        if evaluated_only:
            rows = con.execute(
                "SELECT id, name, template, category, placeholders, fitness, generation, parent_ids, metadata, created_ts FROM prompts WHERE category = ? AND fitness IS NOT NULL ORDER BY fitness DESC",
                (category,),
            ).fetchall()
        else:
            rows = con.execute(
                "SELECT id, name, template, category, placeholders, fitness, generation, parent_ids, metadata, created_ts FROM prompts WHERE category = ? ORDER BY created_ts",
                (category,),
            ).fetchall()

    return [
        PromptTemplate(
            id=r[0], name=r[1], template=r[2], category=r[3],
            placeholders=json.loads(r[4]), fitness=r[5], generation=r[6],
            parent_ids=json.loads(r[7]), metadata=json.loads(r[8] or "{}"),
            created_ts=r[9],
        )
        for r in rows
    ]


def mutate_template(parent: PromptTemplate, mutation_rate: float = 0.3) -> PromptTemplate:
    """Create mutated version of a prompt template."""
    template = parent.template
    mutations = []

    # Mutation operators
    if random.random() < mutation_rate:
        # Add emphasis
        template = re.sub(r"(Rules?:)", r"\1 **IMPORTANT:**", template)
        mutations.append("added_emphasis")

    if random.random() < mutation_rate:
        # Add constraint
        constraints = [
            "\n- NEVER apologize unless user complains",
            "\n- If uncertain, say 'I'm not sure' rather than guessing",
            "\n- Prefer concrete examples over abstract explanations",
            "\n- Match user's language style (formal/casual)",
        ]
        template += random.choice(constraints)
        mutations.append("added_constraint")

    if random.random() < mutation_rate:
        # Rephrase a rule
        template = re.sub(r"Answer in \d+-\d+ sentences", "Answer in 1-2 short sentences", template)
        mutations.append("rephrased_rule")

    if random.random() < mutation_rate:
        # Add context awareness
        if "{preferences}" not in template:
            template = template.replace("{time}", "{time}\nUser style: {preferences}")
            mutations.append("added_preferences")

    child_id = f"prompt_{int(time.time() * 1000)}_{random.randint(1000, 9999)}"
    return PromptTemplate(
        id=child_id,
        name=f"{parent.name}_mut{parent.generation + 1}",
        template=template,
        category=parent.category,
        placeholders=parent.placeholders,
        generation=parent.generation + 1,
        parent_ids=[parent.id],
        metadata={"mutations": mutations, "base": False},
    )


def crossover_templates(parent1: PromptTemplate, parent2: PromptTemplate) -> PromptTemplate:
    """Combine two prompt templates."""
    # For now, take sections from each
    sections1 = parent1.template.split("\n\n")
    sections2 = parent2.template.split("\n\n")

    combined = []
    for i in range(max(len(sections1), len(sections2))):
        if i < len(sections1) and i < len(sections2):
            combined.append(random.choice([sections1[i], sections2[i]]))
        elif i < len(sections1):
            combined.append(sections1[i])
        else:
            combined.append(sections2[i])

    child_id = f"prompt_{int(time.time() * 1000)}_{random.randint(1000, 9999)}"
    return PromptTemplate(
        id=child_id,
        name=f"cross_{parent1.generation}_{parent2.generation}",
        template="\n\n".join(combined),
        category=parent1.category,
        placeholders=list(set(parent1.placeholders) | set(parent2.placeholders)),
        generation=max(parent1.generation, parent2.generation) + 1,
        parent_ids=[parent1.id, parent2.id],
        metadata={"crossover": True},
    )


def render_template(template: PromptTemplate, context: dict[str, Any]) -> str:
    """Fill template placeholders with context."""
    result = template.template
    for placeholder in template.placeholders:
        value = context.get(placeholder, f"{{{placeholder}}}")
        result = result.replace(f"{{{placeholder}}}", str(value))
    return result


def evaluate_prompt(template: PromptTemplate, test_cases: list[dict]) -> dict[str, float]:
    """Evaluate a prompt template against test cases."""
    scores = {}

    # Length penalty (shorter is better for latency)
    length = len(template.template)
    scores["token_efficiency"] = max(0.0, 1.0 - length / 10000)

    # Placeholder coverage
    scores["placeholder_coverage"] = min(1.0, len(template.placeholders) / 10)

    # Constraint richness (more specific rules = better)
    constraint_count = template.template.count("\n-")
    scores["constraint_richness"] = min(1.0, constraint_count / 20)

    # Category-specific
    if template.category == "system":
        has_tool_rule = "tool" in template.template.lower()
        has_verification = "verif" in template.template.lower() or "check" in template.template.lower()
        has_conciseness = "sentence" in template.template.lower() or "short" in template.template.lower()
        scores["rule_completeness"] = sum([has_tool_rule, has_verification, has_conciseness]) / 3

    elif template.category == "verification":
        has_json = "json" in template.template.lower()
        has_skeptical = "skept" in template.template.lower()
        has_specific = "hallucinat" in template.template.lower() or "partial" in template.template.lower()
        scores["critic_quality"] = sum([has_json, has_skeptical, has_specific]) / 3

    # Overall fitness (weighted)
    weights = {
        "token_efficiency": 0.2,
        "placeholder_coverage": 0.1,
        "constraint_richness": 0.2,
        "rule_completeness": 0.25,
        "critic_quality": 0.25,
    }
    fitness = sum(scores.get(k, 0) * w for k, w in weights.items())
    scores["overall"] = fitness

    return scores


def evaluate_on_conversation_history(template: PromptTemplate, limit: int = 100) -> dict[str, float]:
    """Evaluate prompt against real conversation history from vector store."""
    try:
        from ultron.memory.vector_store import search_memories
        from ultron.memory.preference_learner import get_preferences

        # Get recent conversations
        memories = search_memories("", k=limit)  # Empty query gets recent
        if not memories:
            return {"error": "No conversation history"}

        # Get user preferences for context
        prefs = get_preferences()

        scores = {}

        # Approval rate proxy: ratio of actions that weren't denied/corrected
        approvals = 0
        corrections = 0
        total_actions = 0

        for mem in memories:
            meta = mem.get("metadata", {})
            if meta.get("type") == "action":
                total_actions += 1
                result = str(meta.get("result", "")).lower()
                if "denied" in result or "cancelled" in result:
                    corrections += 1
                elif "error" not in result and "failed" not in result:
                    approvals += 1

        if total_actions > 0:
            scores["approval_rate"] = approvals / total_actions
            scores["correction_rate"] = corrections / total_actions
        else:
            scores["approval_rate"] = 0.5
            scores["correction_rate"] = 0.0

        # Task completion proxy: memories marked as completed
        completed = sum(1 for m in memories if m.get("metadata", {}).get("status") == "completed")
        scores["task_completion"] = completed / len(memories) if memories else 0.0

        # Token efficiency from preference learner
        scores["token_efficiency"] = prefs.get("brevity", 0.5)

        # User satisfaction proxy: weighted combination
        scores["user_satisfaction"] = (
            0.4 * scores.get("approval_rate", 0.5) +
            0.3 * (1 - scores.get("correction_rate", 0)) +
            0.2 * scores.get("task_completion", 0.5) +
            0.1 * scores.get("token_efficiency", 0.5)
        )

        # Overall fitness
        scores["overall"] = (
            0.5 * scores["user_satisfaction"] +
            0.2 * scores.get("rule_completeness", 0) +
            0.2 * scores.get("critic_quality", 0) +
            0.1 * scores.get("constraint_richness", 0)
        )

        return scores

    except Exception as e:
        logger.warning(f"Conversation history evaluation failed: {e}")
        return {"overall": 0.0, "error": str(e)}


def deploy_champion_prompt(category: str, min_fitness_delta: float = 0.05) -> bool:
    """Deploy champion prompt if fitness improvement exceeds threshold."""
    try:
        best = get_best_prompt(category)
        if not best or best.fitness is None:
            return False

        # Get current deployed prompt (base template)
        current = get_templates_by_category(category, evaluated_only=True)
        current = [t for t in current if t.metadata.get("base", False)]
        current_fitness = current[0].fitness if current else 0.0

        if best.fitness - current_fitness >= min_fitness_delta:
            # Mark as deployed
            best.metadata["deployed"] = True
            best.metadata["deployed_ts"] = time.time()
            best.metadata["replaced_fitness"] = current_fitness
            save_template(best)

            logger.info(f"Deployed champion prompt for {category}: {best.name} (fitness: {best.fitness:.3f} vs {current_fitness:.3f})")
            return True

        return False

    except Exception as e:
        logger.warning(f"Champion deployment failed: {e}")
        return False


def get_deployed_prompt(category: str) -> PromptTemplate | None:
    """Get currently deployed prompt for a category."""
    templates = get_templates_by_category(category, evaluated_only=True)
    for t in templates:
        if t.metadata.get("deployed", False):
            return t
    # Fallback to base
    for t in templates:
        if t.metadata.get("base", False):
            return t
    return templates[0] if templates else None


def record_evaluation(prompt_id: str, metric: str, value: float, context: dict | None = None) -> None:
    """Record an evaluation metric for a prompt."""
    with _lock, _get_db() as con:
        con.execute(
            "INSERT INTO prompt_evals (prompt_id, metric, value, context, ts) VALUES (?, ?, ?, ?, ?)",
            (prompt_id, metric, value, json.dumps(context or {}), time.time()),
        )


def get_prompt_fitness(prompt_id: str) -> float | None:
    """Get aggregate fitness for a prompt."""
    with _get_db() as con:
        rows = con.execute(
            "SELECT metric, AVG(value) FROM prompt_evals WHERE prompt_id = ? GROUP BY metric",
            (prompt_id,),
        ).fetchall()

    if not rows:
        return None

    metrics = {r[0]: r[1] for r in rows}
    # Weighted combination
    weights = {
        "user_satisfaction": 0.4,
        "correction_rate": -0.3,  # Negative weight
        "task_success": 0.2,
        "token_efficiency": 0.1,
    }
    fitness = sum(metrics.get(k, 0) * w for k, w in weights.items())
    return fitness


def evolve_prompts(category: str, generations: int = 10, population: int = 20) -> list[PromptTemplate]:
    """Run evolutionary prompt optimization for a category."""
    # Initialize with base templates if needed
    existing = get_templates_by_category(category)
    if not existing:
        existing = [t for t in initialize_base_templates() if t.category == category]

    # Evaluate existing
    for tmpl in existing:
        if tmpl.fitness is None:
            scores = evaluate_prompt(tmpl, [])
            tmpl.fitness = scores.get("overall", 0.0)
            save_template(tmpl)

    for gen in range(generations):
        print(f"\nPrompt Evolution - {category} - Generation {gen}")

        # Sort by fitness
        existing.sort(key=lambda t: t.fitness or 0, reverse=True)

        # Elitism
        elite = existing[:5]

        # Print top
        for i, tmpl in enumerate(elite[:3]):
            print(f"  {i+1}. {tmpl.name}: {tmpl.fitness:.3f}")

        # Generate next generation
        new_pop = elite.copy()
        while len(new_pop) < population:
            if random.random() < 0.6 and len(elite) >= 2:
                p1, p2 = random.sample(elite, 2)
                child = crossover_templates(p1, p2)
            else:
                parent = random.choice(elite)
                child = mutate_template(parent)

            # Evaluate
            scores = evaluate_prompt(child, [])
            child.fitness = scores.get("overall", 0.0)
            save_template(child)
            new_pop.append(child)

        existing = new_pop

    existing.sort(key=lambda t: t.fitness or 0, reverse=True)
    return existing


def get_best_prompt(category: str) -> PromptTemplate | None:
    """Get highest-fitness prompt for a category."""
    templates = get_templates_by_category(category, evaluated_only=True)
    return templates[0] if templates else None


if __name__ == "__main__":
    # Test
    templates = initialize_base_templates()
    print(f"Initialized {len(templates)} base templates")

    for tmpl in templates:
        scores = evaluate_prompt(tmpl, [])
        print(f"\n{tmpl.name}: {scores}")

    # Test mutation
    system_templates = get_templates_by_category("system")
    if system_templates:
        mutated = mutate_template(system_templates[0])
        print(f"\nMutated template preview:")
        print(mutated.template[:300])