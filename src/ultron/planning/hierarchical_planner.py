"""Hierarchical Planner — Multi-Horizon Strategic Planning.

Horizon 0 (Immediate): Tool-use loop (seconds) — current Ultron brain
Horizon 1 (Session): Goal decomposition → subgoal queue (minutes-hours)
Horizon 2 (Day/Week): Proactive synthesis + calendar/email (hours-days)
Horizon 3 (Month+): Skill acquisition, architecture evolution (weeks-months)

Each horizon has its own planner, but they share state and constrain each other.
"""

from __future__ import annotations

import json
import os
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import httpx

from ultron.core.paths import get_config_dir
from ultron.memory.vector_store import search_memories, add_memory
from ultron.memory.knowledge_graph import get_user_profile, query_triples
from ultron.memory.preference_learner import get_preferences

CONFIG_DIR = get_config_dir()
PLAN_STORE = CONFIG_DIR / "plans.db"

LOCAL_URL = os.environ.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
PLANNER_MODEL = os.environ.get("ULTRON_PLANNER_MODEL", "qwen3.5:2b")

_lock = threading.Lock()


@dataclass
class Subgoal:
    id: str
    description: str
    horizon: int  # 0, 1, 2, 3
    parent_id: str | None
    status: str = "pending"  # pending, in_progress, completed, failed, blocked
    created_ts: float = field(default_factory=time.time)
    started_ts: float | None = None
    completed_ts: float | None = None
    result: str | None = None
    verification: str | None = None  # How to verify completion
    contingency: str | None = None  # Fallback if this fails
    priority: int = 0  # Higher = more urgent
    metadata: dict = field(default_factory=dict)


@dataclass
class Plan:
    id: str
    goal: str
    horizon: int
    subgoals: list[Subgoal] = field(default_factory=list)
    status: str = "active"  # active, completed, abandoned
    created_ts: float = field(default_factory=time.time)
    updated_ts: float = field(default_factory=time.time)
    metadata: dict = field(default_factory=dict)


def _get_db() -> Any:
    import sqlite3
    PLAN_STORE.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(PLAN_STORE, timeout=30)
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript("""
        CREATE TABLE IF NOT EXISTS plans (
            id TEXT PRIMARY KEY,
            goal TEXT NOT NULL,
            horizon INTEGER NOT NULL,
            status TEXT NOT NULL,
            created_ts REAL NOT NULL,
            updated_ts REAL NOT NULL,
            metadata TEXT
        );
        CREATE TABLE IF NOT EXISTS subgoals (
            id TEXT PRIMARY KEY,
            plan_id TEXT NOT NULL,
            description TEXT NOT NULL,
            horizon INTEGER NOT NULL,
            parent_id TEXT,
            status TEXT NOT NULL,
            created_ts REAL NOT NULL,
            started_ts REAL,
            completed_ts REAL,
            result TEXT,
            verification TEXT,
            contingency TEXT,
            priority INTEGER DEFAULT 0,
            metadata TEXT,
            FOREIGN KEY(plan_id) REFERENCES plans(id)
        );
        CREATE INDEX IF NOT EXISTS idx_subgoals_plan ON subgoals(plan_id);
        CREATE INDEX IF NOT EXISTS idx_subgoals_status ON subgoals(status);
        CREATE INDEX IF NOT EXISTS idx_subgoals_horizon ON subgoals(horizon);
    """)
    return con


def _llm_plan(prompt: str, system: str = "") -> dict[str, Any] | None:
    """Call LLM for planning."""
    try:
        r = httpx.post(
            f"{LOCAL_URL}/api/chat",
            json={
                "model": PLANNER_MODEL,
                "stream": False,
                "think": False,
                "messages": [
                    {"role": "system", "content": system} if system else None,
                    {"role": "user", "content": prompt},
                ],
                "options": {"temperature": 0.2, "num_ctx": 8192},
            },
            timeout=60,
        )
        r.raise_for_status()
        content = r.json().get("message", {}).get("content", "").strip()

        import re
        match = re.search(r"\{.*\}", content, re.DOTALL)
        if match:
            return json.loads(match.group(0))
    except Exception as e:
        print(f"Planner LLM failed: {e}")
    return None


HORIZON_0_SYSTEM = """You are Ultron's immediate executor (Horizon 0).
Given a subgoal, break it into 1-3 atomic tool calls that can be executed NOW.
Output JSON: {"steps": [{"tool": "tool_name", "args": {...}, "verification": "how to check it worked"}], "contingency": "fallback if any step fails"}"""

HORIZON_1_SYSTEM = """You are Ultron's session planner (Horizon 1).
Given a goal for this session (hours), decompose into 3-8 subgoals.
Each subgoal: description, verification (how to know it's done), contingency (fallback), priority (0-10).
Consider: user preferences, current context, available tools, time constraints.
Output JSON: {"subgoals": [{"description": "...", "verification": "...", "contingency": "...", "priority": 5, "estimated_minutes": 15}], "total_estimated_minutes": 60}"""

HORIZON_2_SYSTEM = """You are Ultron's daily/weekly strategist (Horizon 2).
Given user's calendar, email patterns, goals, and preferences, propose 3-5 high-level objectives for today/this week.
Each objective: description, why it matters, success criteria, time window, dependencies.
Output JSON: {"objectives": [{"description": "...", "rationale": "...", "success_criteria": "...", "time_window": "morning|afternoon|evening|any", "dependencies": []}]}"""

HORIZON_3_SYSTEM = """You are Ultron's long-term architect (Horizon 3).
Given user's recurring patterns, stated goals, skill gaps, and system capabilities, propose 2-4 strategic initiatives for this month/quarter.
Each initiative: description, impact, required skills/tools, milestones, success metrics.
Output JSON: {"initiatives": [{"description": "...", "impact": "high|medium|low", "required_skills": [], "milestones": [], "metrics": []}]}"""


def create_plan(goal: str, horizon: int, parent_plan_id: str | None = None, metadata: dict | None = None) -> Plan:
    """Create a new plan at specified horizon."""
    plan_id = str(uuid.uuid4())[:8]
    plan = Plan(id=plan_id, goal=goal, horizon=horizon, metadata=metadata or {})

    with _lock, _get_db() as con:
        con.execute(
            "INSERT INTO plans (id, goal, horizon, status, created_ts, updated_ts, metadata) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (plan.id, plan.goal, plan.horizon, plan.status, plan.created_ts, plan.updated_ts, json.dumps(plan.metadata)),
        )

    # Decompose into subgoals
    _decompose_plan(plan, parent_plan_id)

    return plan


def _decompose_plan(plan: Plan, parent_plan_id: str | None) -> None:
    """Use LLM to break plan into subgoals."""
    # Get context: user profile, preferences, recent memories
    profile = get_user_profile()
    prefs = get_preferences()
    recent_memories = search_memories(plan.goal, k=10)

    context = {
        "user_profile": profile,
        "preferences": prefs,
        "recent_context": [m["content"][:200] for m in recent_memories],
        "parent_plan": parent_plan_id,
    }

    if plan.horizon == 0:
        system = HORIZON_0_SYSTEM
        prompt = f"Goal: {plan.goal}\nContext: {json.dumps(context)}"
    elif plan.horizon == 1:
        system = HORIZON_1_SYSTEM
        prompt = f"Session Goal: {plan.goal}\nContext: {json.dumps(context)}"
    elif plan.horizon == 2:
        system = HORIZON_2_SYSTEM
        prompt = f"Daily/Weekly Planning\nContext: {json.dumps(context)}"
    elif plan.horizon == 3:
        system = HORIZON_3_SYSTEM
        prompt = f"Strategic Planning\nContext: {json.dumps(context)}"
    else:
        return

    result = _llm_plan(prompt, system)
    if not result:
        return

    subgoals_data = result.get("subgoals") or result.get("objectives") or result.get("initiatives") or result.get("steps") or []

    with _lock, _get_db() as con:
        for i, sg_data in enumerate(subgoals_data):
            sg = Subgoal(
                id=str(uuid.uuid4())[:8],
                description=sg_data.get("description", ""),
                horizon=plan.horizon,
                parent_id=parent_plan_id,
                verification=sg_data.get("verification") or sg_data.get("success_criteria") or "",
                contingency=sg_data.get("contingency") or "",
                priority=sg_data.get("priority", 5),
                metadata={"plan_id": plan.id, "order": i, "estimated_minutes": sg_data.get("estimated_minutes", 0)},
            )
            con.execute(
                """INSERT INTO subgoals (id, plan_id, description, horizon, parent_id, status, created_ts, verification, contingency, priority, metadata)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (sg.id, plan.id, sg.description, sg.horizon, sg.parent_id, sg.status, sg.created_ts,
                 sg.verification, sg.contingency, sg.priority, json.dumps(sg.metadata)),
            )
            plan.subgoals.append(sg)


def get_next_action(horizon: int = 0) -> Subgoal | None:
    """Get the highest-priority pending subgoal for a horizon."""
    with _get_db() as con:
        row = con.execute(
            """
            SELECT id, plan_id, description, horizon, parent_id, status, created_ts, started_ts, completed_ts,
                   result, verification, contingency, priority, metadata
            FROM subgoals
            WHERE horizon = ? AND status = 'pending'
            ORDER BY priority DESC, created_ts ASC
            LIMIT 1
            """,
            (horizon,),
        ).fetchone()

    if not row:
        return None

    return Subgoal(
        id=row[0],
        description=row[2],
        horizon=row[3],
        parent_id=row[4],
        status=row[5],
        created_ts=row[6],
        started_ts=row[7],
        completed_ts=row[8],
        result=row[9],
        verification=row[10],
        contingency=row[11],
        priority=row[12],
        metadata=json.loads(row[13] or "{}"),
    )


def start_subgoal(subgoal_id: str) -> bool:
    """Mark subgoal as in progress."""
    with _lock, _get_db() as con:
        cur = con.execute(
            "UPDATE subgoals SET status = 'in_progress', started_ts = ? WHERE id = ? AND status = 'pending'",
            (time.time(), subgoal_id),
        )
        return cur.rowcount > 0


def complete_subgoal(subgoal_id: str, result: str, verification_result: str | None = None) -> bool:
    """Mark subgoal as completed with result."""
    with _lock, _get_db() as con:
        cur = con.execute(
            "UPDATE subgoals SET status = 'completed', completed_ts = ?, result = ?, verification = COALESCE(?, verification) WHERE id = ?",
            (time.time(), result, verification_result, subgoal_id),
        )
        if cur.rowcount > 0:
            # Check if parent plan is complete
            _check_plan_completion(subgoal_id, con)
        return cur.rowcount > 0


def fail_subgoal(subgoal_id: str, error: str) -> bool:
    """Mark subgoal as failed."""
    with _lock, _get_db() as con:
        cur = con.execute(
            "UPDATE subgoals SET status = 'failed', completed_ts = ?, result = ? WHERE id = ?",
            (time.time(), f"FAILED: {error}", subgoal_id),
        )
        return cur.rowcount > 0


def _check_plan_completion(subgoal_id: str, con: Any) -> None:
    """Check if all subgoals in a plan are done."""
    plan_id_row = con.execute("SELECT plan_id FROM subgoals WHERE id = ?", (subgoal_id,)).fetchone()
    if not plan_id_row:
        return
    plan_id = plan_id_row[0]

    pending = con.execute("SELECT COUNT(*) FROM subgoals WHERE plan_id = ? AND status IN ('pending', 'in_progress')", (plan_id,)).fetchone()[0]
    if pending == 0:
        con.execute("UPDATE plans SET status = 'completed', updated_ts = ? WHERE id = ?", (time.time(), plan_id))
        # Store plan completion as memory
        plan_row = con.execute("SELECT goal, horizon FROM plans WHERE id = ?", (plan_id,)).fetchone()
        if plan_row:
            add_memory("fact", f"Completed plan: {plan_row[0]} (horizon {plan_row[1]})", {"plan_id": plan_id}, 0.7)


def get_active_plans(horizon: int | None = None) -> list[Plan]:
    """Get all active plans."""
    with _get_db() as con:
        if horizon is not None:
            rows = con.execute("SELECT id, goal, horizon, status, created_ts, updated_ts, metadata FROM plans WHERE status = 'active' AND horizon = ? ORDER BY created_ts DESC", (horizon,)).fetchall()
        else:
            rows = con.execute("SELECT id, goal, horizon, status, created_ts, updated_ts, metadata FROM plans WHERE status = 'active' ORDER BY created_ts DESC").fetchall()

    plans = []
    for row in rows:
        plan = Plan(id=row[0], goal=row[1], horizon=row[2], status=row[3], created_ts=row[4], updated_ts=row[5], metadata=json.loads(row[6] or "{}"))
        # Load subgoals
        sg_rows = con.execute("SELECT id, description, horizon, parent_id, status, created_ts, started_ts, completed_ts, result, verification, contingency, priority, metadata FROM subgoals WHERE plan_id = ? ORDER BY created_ts", (plan.id,)).fetchall()
        plan.subgoals = [
            Subgoal(id=r[0], description=r[1], horizon=r[2], parent_id=r[3], status=r[4], created_ts=r[5], started_ts=r[6], completed_ts=r[7], result=r[8], verification=r[9], contingency=r[10], priority=r[11], metadata=json.loads(r[12] or "{}"))
            for r in sg_rows
        ]
        plans.append(plan)
    return plans


def replan(plan_id: str, reason: str) -> Plan | None:
    """Replan from a failed/blocked subgoal."""
    with _get_db() as con:
        plan_row = con.execute("SELECT goal, horizon, metadata FROM plans WHERE id = ?", (plan_id,)).fetchone()
        if not plan_row:
            return None
        goal, horizon, metadata = plan_row
        metadata = json.loads(metadata or "{}")
        metadata["replan_reason"] = reason
        metadata["replan_count"] = metadata.get("replan_count", 0) + 1

        # Mark old plan as abandoned
        con.execute("UPDATE plans SET status = 'abandoned', updated_ts = ? WHERE id = ?", (time.time(), plan_id))
        con.execute("UPDATE subgoals SET status = 'abandoned' WHERE plan_id = ? AND status IN ('pending', 'in_progress')", (plan_id,))

    # Create new plan with same goal
    return create_plan(goal, horizon, metadata=metadata)


def get_plan_summary(plan_id: str) -> dict[str, Any] | None:
    """Get human-readable plan summary."""
    with _get_db() as con:
        plan_row = con.execute("SELECT id, goal, horizon, status, created_ts, updated_ts FROM plans WHERE id = ?", (plan_id,)).fetchone()
        if not plan_row:
            return None
        sg_rows = con.execute("SELECT description, status, result, verification FROM subgoals WHERE plan_id = ? ORDER BY created_ts", (plan_id,)).fetchall()

    return {
        "plan_id": plan_row[0],
        "goal": plan_row[1],
        "horizon": plan_row[2],
        "status": plan_row[3],
        "created": datetime.fromtimestamp(plan_row[4]).isoformat(),
        "updated": datetime.fromtimestamp(plan_row[5]).isoformat(),
        "subgoals": [
            {"description": r[0], "status": r[1], "result": r[2], "verified": bool(r[3])}
            for r in sg_rows
        ],
    }


def execute_horizon_0_step(subgoal: Subgoal) -> dict[str, Any]:
    """Execute a single Horizon 0 step (tool call)."""
    # This integrates with ultron_brain's tool execution
    from ultron.server.ultron_brain import _run_tool, _tools

    # Use LLM to pick tool and args
    system = HORIZON_0_SYSTEM
    prompt = f"Subgoal: {subgoal.description}\nAvailable tools: {[t['function']['name'] for t in _tools()]}"
    result = _llm_plan(prompt, system)

    if not result or "steps" not in result:
        return {"success": False, "error": "Planning failed"}

    outcomes = []
    for step in result["steps"]:
        tool_name = step.get("tool")
        args = step.get("args", {})
        verification = step.get("verification", "")

        try:
            tool_result = _run_tool("planner", tool_name, args, subgoal.description)
            outcomes.append({"tool": tool_name, "args": args, "result": tool_result, "verified": verification})

            # Check verification
            if verification and verification.lower() not in tool_result.lower():
                # Verification failed - try contingency
                contingency = result.get("contingency")
                if contingency:
                    return {"success": False, "error": f"Verification failed: {verification}", "contingency": contingency}
        except Exception as e:
            contingency = result.get("contingency")
            return {"success": False, "error": str(e), "contingency": contingency}

    return {"success": True, "steps": outcomes}


def execute_subgoal(subgoal: Subgoal, conv: str = "planner") -> dict[str, Any]:
    """
    Execute a single subgoal by delegating to Horizon 0 executor.
    This is the main entry point for the brain to execute planned subgoals.
    """
    # Mark subgoal as in progress
    start_subgoal(subgoal.id)

    # For H0, execute directly. For H1+, decompose to H0 steps first.
    if subgoal.horizon == 0:
        result = execute_horizon_0_step(subgoal)
    else:
        # For higher horizons, we need to break down further
        # Create a temporary H0 plan for this subgoal
        from ultron.server.ultron_brain import _tools
        system = HORIZON_0_SYSTEM
        prompt = f"Subgoal: {subgoal.description}\nAvailable tools: {[t['function']['name'] for t in _tools()]}"
        result = _llm_plan(prompt, system)

        if not result or "steps" not in result:
            fail_subgoal(subgoal.id, "Failed to decompose subgoal")
            return {"success": False, "error": "Decomposition failed"}

        outcomes = []
        for step in result["steps"]:
            tool_name = step.get("tool")
            args = step.get("args", {})
            verification = step.get("verification", "")

            try:
                tool_result = _run_tool(conv, tool_name, args, subgoal.description)
                outcomes.append({"tool": tool_name, "args": args, "result": tool_result, "verified": verification})

                if verification and verification.lower() not in tool_result.lower():
                    contingency = result.get("contingency")
                    if contingency:
                        fail_subgoal(subgoal.id, f"Verification failed: {verification}")
                        return {"success": False, "error": f"Verification failed: {verification}", "contingency": contingency}
            except Exception as e:
                contingency = result.get("contingency")
                fail_subgoal(subgoal.id, str(e))
                return {"success": False, "error": str(e), "contingency": contingency}

        result = {"success": True, "steps": outcomes}

    # Update subgoal status based on result
    if result.get("success"):
        complete_subgoal(subgoal.id, json.dumps(result.get("steps", [])), "Executed successfully")
    else:
        error = result.get("error", "Unknown error")
        fail_subgoal(subgoal.id, error)
        result["subgoal_id"] = subgoal.id

    return result


def _execute_plan(plan: Plan, conv: str = "planner") -> dict[str, Any]:
    """
    Execute all subgoals in a plan sequentially.
    Returns overall result with details.
    """
    results = []
    for subgoal in plan.subgoals:
        if subgoal.status in ("completed", "failed", "abandoned"):
            continue

        result = execute_subgoal(subgoal, conv)
        results.append({
            "subgoal_id": subgoal.id,
            "description": subgoal.description,
            "result": result
        })

        if not result.get("success"):
            # Plan failed - return partial results
            return {
                "success": False,
                "plan_id": plan.id,
                "completed": len([r for r in results if r["result"].get("success")]),
                "failed_at": subgoal.description,
                "results": results
            }

    # All subgoals completed
    return {
        "success": True,
        "plan_id": plan.id,
        "completed": len(results),
        "results": results
    }


if __name__ == "__main__":
    # Test
    plan = create_plan("Set up morning briefing with weather, calendar, and email summary", horizon=1)
    print(f"Created plan: {plan.id} - {plan.goal}")
    print(f"Subgoals: {len(plan.subgoals)}")
    for sg in plan.subgoals:
        print(f"  [{sg.priority}] {sg.description}")

    # Get next action
    next_sg = get_next_action(horizon=1)
    print(f"\nNext action: {next_sg.description if next_sg else 'None'}")

    print("\nActive plans:", [p.goal for p in get_active_plans()])