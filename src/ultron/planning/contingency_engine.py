"""Contingency Engine — Pre-computed Fallback Branches.

For every action, predicts failure modes and pre-computes fallbacks.
Reduces latency on errors, enables true autonomy.
"""

from __future__ import annotations

import json
import logging
import os
import threading
import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

from ultron.core.paths import get_config_dir
from ultron.memory.vector_store import search_memories

CONFIG_DIR = get_config_dir()
CONTINGENCY_DB = CONFIG_DIR / "contingencies.db"

LOCAL_URL = os.environ.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
PLANNER_MODEL = os.environ.get("ULTRON_PLANNER_MODEL", "qwen3.5:2b")

_lock = threading.Lock()
logger = logging.getLogger(__name__)


@dataclass
class FailureMode:
    id: str
    action_pattern: str  # e.g., "tool:web_search", "action:send_email"
    failure_type: str    # timeout, error, verification_failed, denied, partial
    condition: str       # Human-readable: "network timeout", "user said no", "tool returned error"
    probability: float   # 0-1 estimated likelihood
    severity: str        # low, medium, high, critical


@dataclass
class ContingencyPlan:
    failure_mode_id: str
    fallback_action: str  # What to do instead
    fallback_args: dict[str, Any]
    verification: str     # How to know fallback worked
    max_retries: int = 1
    escalate_to: str | None = None  # Higher horizon or human


def _get_db() -> Any:
    import sqlite3
    CONTINGENCY_DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(CONTINGENCY_DB, timeout=30)
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript("""
        CREATE TABLE IF NOT EXISTS failure_modes (
            id TEXT PRIMARY KEY,
            action_pattern TEXT NOT NULL,
            failure_type TEXT NOT NULL,
            condition TEXT NOT NULL,
            probability REAL NOT NULL,
            severity TEXT NOT NULL,
            observed_count INTEGER DEFAULT 0,
            last_seen REAL,
            created_ts REAL NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_fm_action ON failure_modes(action_pattern);

        CREATE TABLE IF NOT EXISTS contingency_plans (
            failure_mode_id TEXT PRIMARY KEY,
            fallback_action TEXT NOT NULL,
            fallback_args TEXT NOT NULL,
            verification TEXT NOT NULL,
            max_retries INTEGER DEFAULT 1,
            escalate_to TEXT,
            success_count INTEGER DEFAULT 0,
            failure_count INTEGER DEFAULT 0,
            FOREIGN KEY(failure_mode_id) REFERENCES failure_modes(id)
        );

        CREATE TABLE IF NOT EXISTS execution_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            action_pattern TEXT NOT NULL,
            failure_mode_id TEXT,
            outcome TEXT NOT NULL,  -- success, failed, fallback_used, escalated
            latency_ms INTEGER,
            ts REAL NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_exec_action ON execution_history(action_pattern);
        CREATE INDEX IF NOT EXISTS idx_exec_ts ON execution_history(ts);
    """)
    return con


def _llm_predict_failures(action_pattern: str, context: dict[str, Any]) -> list[FailureMode]:
    """Use LLM to predict failure modes for an action."""
    prompt = f"""Predict likely failure modes for this action:

Action: {action_pattern}
Context: {json.dumps(context)}

Output JSON array of failure modes:
[{{"failure_type": "timeout|error|verification_failed|denied|partial", "condition": "description", "probability": 0.0-1.0, "severity": "low|medium|high|critical"}}]

Consider: network issues, API limits, user preferences, tool bugs, permission denials, partial results.
Be realistic - focus on failures that actually happen in practice."""

    try:
        r = httpx.post(
            f"{LOCAL_URL}/api/chat",
            json={
                "model": PLANNER_MODEL,
                "stream": False,
                "think": False,
                "messages": [{"role": "user", "content": prompt}],
                "options": {"temperature": 0.3, "num_ctx": 4096},
            },
            timeout=30,
        )
        r.raise_for_status()
        content = r.json().get("message", {}).get("content", "").strip()

        import re
        match = re.search(r"\[.*\]", content, re.DOTALL)
        if match:
            data = json.loads(match.group(0))
            return [
                FailureMode(
                    id=f"{action_pattern}:{d['failure_type']}:{i}",
                    action_pattern=action_pattern,
                    failure_type=d["failure_type"],
                    condition=d["condition"],
                    probability=d["probability"],
                    severity=d["severity"],
                )
                for i, d in enumerate(data)
            ]
    except Exception:
        pass
    return []


def _llm_generate_contingency(failure_mode: FailureMode, context: dict[str, Any]) -> ContingencyPlan | None:
    """Generate fallback plan for a failure mode."""
    prompt = f"""Generate a contingency plan for this failure:

Failure: {failure_mode.condition} ({failure_mode.failure_type})
Action: {failure_mode.action_pattern}
Context: {json.dumps(context)}
Severity: {failure_mode.severity}

Output JSON:
{{"fallback_action": "tool_name or 'ask_user' or 'escalate'", "fallback_args": {{}}, "verification": "how to verify", "max_retries": 1, "escalate_to": "horizon_1|human|none"}}

Options for fallback_action:
- Another tool that achieves similar goal
- 'ask_user' with specific question
- 'escalate' to higher horizon planner
- 'retry_with_different_params'
- 'defer' to later
- 'skip' if non-critical"""

    try:
        r = httpx.post(
            f"{LOCAL_URL}/api/chat",
            json={
                "model": PLANNER_MODEL,
                "stream": False,
                "think": False,
                "messages": [{"role": "user", "content": prompt}],
                "options": {"temperature": 0.2, "num_ctx": 4096},
            },
            timeout=30,
        )
        r.raise_for_status()
        content = r.json().get("message", {}).get("content", "").strip()

        import re
        match = re.search(r"\{.*\}", content, re.DOTALL)
        if match:
            data = json.loads(match.group(0))
            return ContingencyPlan(
                failure_mode_id=failure_mode.id,
                fallback_action=data.get("fallback_action", "ask_user"),
                fallback_args=data.get("fallback_args", {}),
                verification=data.get("verification", ""),
                max_retries=data.get("max_retries", 1),
                escalate_to=data.get("escalate_to"),
            )
    except Exception:
        pass
    return None


def ensure_contingencies(action_pattern: str, context: dict[str, Any] | None = None) -> list[ContingencyPlan]:
    """Ensure contingency plans exist for an action pattern. Generate if missing."""
    context = context or {}
    plans = []

    with _lock, _get_db() as con:
        # Get existing failure modes
        fm_rows = con.execute(
            "SELECT id, action_pattern, failure_type, condition, probability, severity FROM failure_modes WHERE action_pattern = ?",
            (action_pattern,),
        ).fetchall()

        existing_fm = {r[0]: FailureMode(id=r[0], action_pattern=r[1], failure_type=r[2], condition=r[3], probability=r[4], severity=r[5]) for r in fm_rows}

        # Get existing contingencies
        cp_rows = con.execute(
            "SELECT failure_mode_id, fallback_action, fallback_args, verification, max_retries, escalate_to FROM contingency_plans"
        ).fetchall()
        existing_cp = {r[0]: ContingencyPlan(failure_mode_id=r[0], fallback_action=r[1], fallback_args=json.loads(r[2]), verification=r[3], max_retries=r[4], escalate_to=r[5]) for r in cp_rows}

    # Predict failures if not enough exist
    if len(existing_fm) < 3:
        predicted = _llm_predict_failures(action_pattern, context)
        for fm in predicted:
            if fm.id not in existing_fm:
                with _lock, _get_db() as con:
                    con.execute(
                        "INSERT OR IGNORE INTO failure_modes (id, action_pattern, failure_type, condition, probability, severity, created_ts) VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (fm.id, fm.action_pattern, fm.failure_type, fm.condition, fm.probability, fm.severity, time.time()),
                    )
                existing_fm[fm.id] = fm

    # Generate contingencies for failure modes without them
    for fm in existing_fm.values():
        if fm.id not in existing_cp:
            cp = _llm_generate_contingency(fm, context)
            if cp:
                with _lock, _get_db() as con:
                    con.execute(
                        "INSERT INTO contingency_plans (failure_mode_id, fallback_action, fallback_args, verification, max_retries, escalate_to) VALUES (?, ?, ?, ?, ?, ?)",
                        (cp.failure_mode_id, cp.fallback_action, json.dumps(cp.fallback_args), cp.verification, cp.max_retries, cp.escalate_to),
                    )
                existing_cp[fm.id] = cp
                plans.append(cp)
        else:
            plans.append(existing_cp[fm.id])

    return plans


def get_contingency(action_pattern: str, failure_type: str, condition: str) -> ContingencyPlan | None:
    """Find matching contingency plan for a specific failure."""
    with _get_db() as con:
        # Find matching failure mode
        fm_row = con.execute(
            "SELECT id FROM failure_modes WHERE action_pattern = ? AND failure_type = ? AND condition LIKE ?",
            (action_pattern, failure_type, f"%{condition}%"),
        ).fetchone()

        if not fm_row:
            return None

        cp_row = con.execute(
            "SELECT fallback_action, fallback_args, verification, max_retries, escalate_to FROM contingency_plans WHERE failure_mode_id = ?",
            (fm_row[0],),
        ).fetchone()

        if cp_row:
            return ContingencyPlan(
                failure_mode_id=fm_row[0],
                fallback_action=cp_row[0],
                fallback_args=json.loads(cp_row[1]),
                verification=cp_row[2],
                max_retries=cp_row[3],
                escalate_to=cp_row[4],
            )
    return None


def record_execution(action_pattern: str, failure_mode_id: str | None, outcome: str, latency_ms: int) -> None:
    """Record execution outcome for learning."""
    with _lock, _get_db() as con:
        con.execute(
            "INSERT INTO execution_history (action_pattern, failure_mode_id, outcome, latency_ms, ts) VALUES (?, ?, ?, ?, ?)",
            (action_pattern, failure_mode_id, outcome, latency_ms, time.time()),
        )

        # Update failure mode stats
        if failure_mode_id:
            con.execute(
                "UPDATE failure_modes SET observed_count = observed_count + 1, last_seen = ? WHERE id = ?",
                (time.time(), failure_mode_id),
            )

        # Update contingency stats
        if failure_mode_id and outcome in ("fallback_used", "fallback_success", "fallback_failed"):
            if outcome == "fallback_success":
                con.execute("UPDATE contingency_plans SET success_count = success_count + 1 WHERE failure_mode_id = ?", (failure_mode_id,))
            elif outcome == "fallback_failed":
                con.execute("UPDATE contingency_plans SET failure_count = failure_count + 1 WHERE failure_mode_id = ?", (failure_mode_id,))


def get_failure_stats(action_pattern: str) -> dict[str, Any]:
    """Get failure statistics for an action pattern."""
    with _get_db() as con:
        fm_rows = con.execute(
            "SELECT failure_type, condition, probability, severity, observed_count FROM failure_modes WHERE action_pattern = ?",
            (action_pattern,),
        ).fetchall()

        exec_rows = con.execute(
            "SELECT outcome, COUNT(*) FROM execution_history WHERE action_pattern = ? GROUP BY outcome",
            (action_pattern,),
        ).fetchall()

        cp_rows = con.execute(
            """SELECT fm.failure_type, fm.condition, cp.success_count, cp.failure_count
               FROM contingency_plans cp
               JOIN failure_modes fm ON cp.failure_mode_id = fm.id
               WHERE fm.action_pattern = ?""",
            (action_pattern,),
        ).fetchall()

    return {
        "predicted_failures": [
            {"type": r[0], "condition": r[1], "probability": r[2], "severity": r[3], "observed": r[4]}
            for r in fm_rows
        ],
        "execution_outcomes": dict(exec_rows),
        "contingency_performance": [
            {"failure_type": r[0], "condition": r[1], "successes": r[2], "failures": r[3]}
            for r in cp_rows
        ],
    }


def learn_from_history() -> int:
    """Analyze execution history to discover new failure modes and improve contingencies."""
    with _get_db() as con:
        # Find action patterns with failures but no predicted failure mode
        rows = con.execute(
            """
            SELECT eh.action_pattern, eh.outcome, COUNT(*) as cnt
            FROM execution_history eh
            LEFT JOIN failure_modes fm ON fm.action_pattern = eh.action_pattern
            WHERE eh.outcome IN ('failed', 'fallback_used') AND fm.id IS NULL
            GROUP BY eh.action_pattern, eh.outcome
            HAVING cnt >= 3
            """
        ).fetchall()

        learned = 0
        for action_pattern, outcome, cnt in rows:
            # Create failure mode from observed pattern
            fm_id = f"{action_pattern}:observed_{outcome}:{int(time.time())}"
            con.execute(
                "INSERT OR IGNORE INTO failure_modes (id, action_pattern, failure_type, condition, probability, severity, created_ts) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (fm_id, action_pattern, outcome, f"Observed {cnt} times in history", min(0.9, cnt / 10), "medium", time.time()),
            )
            learned += 1

    return learned


def mine_verifier_failures() -> int:
    """Analyze verifier failures to auto-generate contingencies."""
    try:
        from ultron.memory.vector_store import search_memories

        # Search for verifier failure memories
        failures = search_memories("verification failed", k=200)

        learned = 0
        for mem in failures:
            meta = mem.get("metadata", {})
            if meta.get("type") != "verification":
                continue

            action = meta.get("action", "")
            issues = meta.get("issues", [])

            if not action or not issues:
                continue

            # Create failure mode for each issue
            for i, issue in enumerate(issues):
                fm_id = f"{action}:verifier_{i}:{int(time.time())}"

                with _lock, _get_db() as con:
                    # Check if already exists
                    existing = con.execute(
                        "SELECT id FROM failure_modes WHERE id = ?", (fm_id,)
                    ).fetchone()
                    if existing:
                        continue

                    con.execute(
                        "INSERT INTO failure_modes (id, action_pattern, failure_type, condition, probability, severity, created_ts) VALUES (?, ?, ?, ?, ?, ?, ?)",
                        (fm_id, action, "verification_failed", issue, 0.7, "high", time.time()),
                    )

                # Generate contingency for this failure mode
                context = {"action": action, "issue": issue, "source": "verifier"}
                ensure_contingencies(action, context)
                learned += 1

        return learned

    except Exception as e:
        logger.warning(f"Verifier failure mining error: {e}")
        return 0


def auto_discover_failure_modes(min_occurrences: int = 3) -> int:
    """Discover new failure modes from execution history patterns."""
    with _get_db() as con:
        # Find common error patterns in execution history
        rows = con.execute(
            """
            SELECT eh.action_pattern,
                   GROUP_CONCAT(eh.outcome) as outcomes,
                   COUNT(*) as cnt
            FROM execution_history eh
            WHERE eh.outcome IN ('failed', 'timeout', 'error', 'denied')
            GROUP BY eh.action_pattern
            HAVING cnt >= ?
            """,
            (min_occurrences,),
        ).fetchall()

        learned = 0
        for action_pattern, outcomes, cnt in rows:
            outcome_list = outcomes.split(",")

            # Cluster by failure type
            from collections import Counter
            outcome_counts = Counter(outcome_list)

            for failure_type, type_count in outcome_counts.items():
                if type_count >= min_occurrences:
                    fm_id = f"{action_pattern}:{failure_type}:{int(time.time())}"

                    # Check if exists
                    existing = con.execute(
                        "SELECT id FROM failure_modes WHERE action_pattern = ? AND failure_type = ?",
                        (action_pattern, failure_type),
                    ).fetchone()

                    if not existing:
                        severity = "critical" if type_count > 10 else "high" if type_count > 5 else "medium"
                        con.execute(
                            "INSERT INTO failure_modes (id, action_pattern, failure_type, condition, probability, severity, observed_count, last_seen, created_ts) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                            (fm_id, action_pattern, failure_type,
                             f"Auto-discovered: {type_count} occurrences",
                             min(0.95, type_count / 20), severity, type_count, time.time(), time.time()),
                        )

                        # Generate contingency
                        ensure_contingencies(action_pattern, {"source": "auto_discovery", "failure_type": failure_type})
                        learned += 1

        return learned


def get_coverage_stats() -> dict[str, Any]:
    """Get contingency coverage statistics."""
    with _get_db() as con:
        total_actions = con.execute(
            "SELECT COUNT(DISTINCT action_pattern) FROM execution_history"
        ).fetchone()[0]

        covered_actions = con.execute(
            "SELECT COUNT(DISTINCT fm.action_pattern) FROM failure_modes fm JOIN contingency_plans cp ON fm.id = cp.failure_mode_id"
        ).fetchone()[0]

        total_failure_modes = con.execute("SELECT COUNT(*) FROM failure_modes").fetchone()[0]
        total_contingencies = con.execute("SELECT COUNT(*) FROM contingency_plans").fetchone()[0]

        # Failed actions without contingencies
        uncovered = con.execute(
            """
            SELECT DISTINCT eh.action_pattern
            FROM execution_history eh
            LEFT JOIN failure_modes fm ON fm.action_pattern = eh.action_pattern
            LEFT JOIN contingency_plans cp ON cp.failure_mode_id = fm.id
            WHERE eh.outcome IN ('failed', 'timeout', 'error', 'denied') AND cp.failure_mode_id IS NULL
            """
        ).fetchall()

    return {
        "total_action_patterns": total_actions,
        "covered_action_patterns": covered_actions,
        "coverage_pct": (covered_actions / total_actions * 100) if total_actions > 0 else 0,
        "total_failure_modes": total_failure_modes,
        "total_contingencies": total_contingencies,
        "uncovered_failures": [r[0] for r in uncovered],
    }


if __name__ == "__main__":
    # Test
    plans = ensure_contingencies("tool:web_search", {"query": "current bitcoin price"})
    print(f"Generated {len(plans)} contingency plans for web_search")
    for p in plans:
        print(f"  {p.fallback_action}: {p.fallback_args} (verify: {p.verification})")

    # Simulate execution
    record_execution("tool:web_search", None, "success", 1200)
    record_execution("tool:web_search", "tool:web_search:timeout:0", "fallback_used", 5000)

    print("\nStats:", get_failure_stats("tool:web_search"))