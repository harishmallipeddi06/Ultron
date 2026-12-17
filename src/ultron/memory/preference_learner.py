"""Preference Learner — Inverse Reinforcement Learning from User Feedback.

Learns user preferences from:
- Explicit approvals/denials (proactive agent, email drafts, PC actions)
- Corrections ("no, that's wrong", "actually X")
- Dwell time (how long user reads a response)
- Implicit signals (repeated requests, ignored suggestions)
- Tool selection patterns

Outputs: Preference vectors for action ranking, tone calibration, tool priors.
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

from ultron.core.paths import get_config_dir

DB_PATH = get_config_dir() / "preferences.db"
_lock = threading.Lock()

# Preference categories
CATEGORIES = {
    "verbosity": {"concise": 0, "detailed": 1},           # 0=concise, 1=detailed
    "proactivity": {"passive": 0, "proactive": 1},        # 0=wait for ask, 1=anticipate
    "technical_depth": {"simple": 0, "technical": 1},     # 0=layman, 1=technical
    "confirmation": {"minimal": 0, "thorough": 1},        # 0=auto-approve trivial, 1=ask everything
    "tool_usage": {"minimal": 0, "liberal": 1},           # 0=only when asked, 1=proactive tool use
    "tone": {"casual": 0, "professional": 1},             # 0=friendly, 1=formal
    "interruption": {"never": 0, "ok_for_important": 1},  # 0=never interrupt, 1=OK for high-priority
    "privacy": {"cloud_ok": 0, "local_only": 1},          # 0=use cloud, 1=prefer local
}


def _get_db() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH, timeout=30)
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript("""
        CREATE TABLE IF NOT EXISTS feedback (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts REAL NOT NULL,
            category TEXT NOT NULL,       -- one of CATEGORIES keys
            signal TEXT NOT NULL,         -- 'approval' | 'denial' | 'correction' | 'dwell' | 'repeat' | 'ignore'
            value REAL NOT NULL,          -- -1 to +1 (negative=prefer less, positive=prefer more)
            context TEXT,                 -- JSON: what triggered this
            confidence REAL DEFAULT 1.0   -- weight of this signal
        );
        CREATE INDEX IF NOT EXISTS idx_feedback_category ON feedback(category);
        CREATE INDEX IF NOT EXISTS idx_feedback_ts ON feedback(ts);

        CREATE TABLE IF NOT EXISTS preferences (
            category TEXT PRIMARY KEY,
            value REAL NOT NULL,          -- current learned value 0-1
            certainty REAL NOT NULL,      -- 0-1, how confident we are
            n_observations INTEGER DEFAULT 0,
            updated_ts REAL NOT NULL
        );

        CREATE TABLE IF NOT EXISTS tool_preferences (
            tool_name TEXT PRIMARY KEY,
            affinity REAL NOT NULL,       -- -1 to +1, user likes/dislikes this tool
            n_uses INTEGER DEFAULT 0,
            n_approvals INTEGER DEFAULT 0,
            n_denials INTEGER DEFAULT 0,
            updated_ts REAL NOT NULL
        );

        CREATE TABLE IF NOT EXISTS action_patterns (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pattern TEXT NOT NULL,        -- e.g. "email_delete:marketing"
            approval_rate REAL NOT NULL,  -- 0-1
            n_trials INTEGER NOT NULL,
            last_seen REAL NOT NULL
        );
    """)
    return con


# Default preferences (can be overridden by USER.md)
DEFAULTS = {
    "verbosity": 0.3,          # Slightly concise
    "proactivity": 0.4,        # Moderately proactive
    "technical_depth": 0.5,    # Balanced
    "confirmation": 0.6,       # Ask for confirmation on medium+ actions
    "tool_usage": 0.5,         # Balanced
    "tone": 0.3,               # Casual-friendly
    "interruption": 0.2,       # Rarely interrupt
    "privacy": 0.7,            # Prefer local
}


def _load_user_md_defaults() -> dict[str, float]:
    """Parse USER.md for explicit preferences."""
    path = get_config_dir() / "USER.md"
    if not path.exists():
        return {}

    text = path.read_text(encoding="utf-8")
    prefs = {}

    # Simple parsing for "Preference: value" lines
    import re
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("- ") and ":" in line:
            # Could be in a preferences section
            pass
    return prefs


def get_preferences() -> dict[str, float]:
    """Get current learned preferences (0-1 for each category)."""
    with _get_db() as con:
        rows = con.execute("SELECT category, value, certainty FROM preferences").fetchall()

    result = DEFAULTS.copy()
    for cat, val, cert in rows:
        if cert > 0.3:  # Only override if somewhat certain
            result[cat] = val
    return result


def get_preference(category: str) -> float:
    """Get single preference value."""
    return get_preferences().get(category, DEFAULTS.get(category, 0.5))


def get_tool_affinity(tool_name: str) -> float:
    """Get learned affinity for a tool (-1 to +1)."""
    with _get_db() as con:
        row = con.execute("SELECT affinity FROM tool_preferences WHERE tool_name = ?", (tool_name,)).fetchone()
    return row[0] if row else 0.0


def record_feedback(
    category: str,
    signal: str,
    value: float,
    context: dict[str, Any] | None = None,
    confidence: float = 1.0,
) -> None:
    """Record a feedback signal for preference learning.

    Signals:
      - approval: user said yes/approved action
      - denial: user said no/cancelled
      - correction: user corrected output
      - dwell: time spent reading (positive=longer)
      - repeat: user asked for same thing again
      - ignore: user ignored suggestion/notification
    """
    if category not in CATEGORIES:
        return

    with _lock, _get_db() as con:
        con.execute(
            """
            INSERT INTO feedback (ts, category, signal, value, context, confidence)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (time.time(), category, signal, max(-1.0, min(1.0, value)), json.dumps(context or {}), confidence),
        )
        _update_preference_from_feedback(con, category)


def _update_preference_from_feedback(con: sqlite3.Connection, category: str) -> None:
    """Bayesian update of preference from feedback history."""
    # Get recent feedback for this category (last 100 or 30 days)
    cutoff = time.time() - 30 * 24 * 3600
    rows = con.execute(
        """
        SELECT signal, value, confidence FROM feedback
        WHERE category = ? AND ts > ?
        ORDER BY ts DESC LIMIT 100
        """,
        (category, cutoff),
    ).fetchall()

    if not rows:
        return

    # Weight signals: approval/denial > correction > dwell > repeat > ignore
    signal_weights = {
        "approval": 1.0,
        "denial": 1.0,
        "correction": 0.8,
        "dwell": 0.3,
        "repeat": 0.5,
        "ignore": 0.4,
    }

    # Bayesian update with Beta prior (alpha=beta=2 -> prior mean 0.5)
    alpha, beta = 2.0, 2.0
    for signal, value, conf in rows:
        weight = signal_weights.get(signal, 0.5) * conf
        # Map value [-1,1] to [0,1] for beta update
        mapped = (value + 1) / 2
        alpha += weight * mapped
        beta += weight * (1 - mapped)

    mean = alpha / (alpha + beta)
    certainty = min(1.0, (alpha + beta - 4) / 50)  # Max certainty at ~50 effective observations

    con.execute(
        """
        INSERT OR REPLACE INTO preferences (category, value, certainty, n_observations, updated_ts)
        VALUES (?, ?, ?, ?, ?)
        """,
        (category, mean, certainty, int(alpha + beta - 4), time.time()),
    )


def record_tool_feedback(tool_name: str, signal: str) -> None:
    """Record approval/denial/use of a tool."""
    with _lock, _get_db() as con:
        row = con.execute(
            "SELECT affinity, n_uses, n_approvals, n_denials FROM tool_preferences WHERE tool_name = ?",
            (tool_name,),
        ).fetchone()

        if row:
            affinity, n_uses, n_approvals, n_denials = row
            n_uses += 1
            if signal == "approval":
                n_approvals += 1
            elif signal == "denial":
                n_denials += 1
        else:
            affinity, n_uses, n_approvals, n_denials = 0.0, 1, 1 if signal == "approval" else 0, 1 if signal == "denial" else 0

        # Wilson score interval for approval rate
        if n_uses > 0:
            p = n_approvals / n_uses
            # Map to [-1, 1] with 0 at 0.5
            affinity = 2 * p - 1

        con.execute(
            """
            INSERT OR REPLACE INTO tool_preferences (tool_name, affinity, n_uses, n_approvals, n_denials, updated_ts)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (tool_name, affinity, n_uses, n_approvals, n_denials, time.time()),
        )


def record_action_pattern(pattern: str, approved: bool) -> None:
    """Track approval rates for action patterns (e.g., 'email_delete:marketing')."""
    with _lock, _get_db() as con:
        row = con.execute(
            "SELECT approval_rate, n_trials FROM action_patterns WHERE pattern = ?",
            (pattern,),
        ).fetchone()

        if row:
            rate, trials = row
            trials += 1
            rate = (rate * (trials - 1) + (1 if approved else 0)) / trials
        else:
            rate = 1.0 if approved else 0.0
            trials = 1

        con.execute(
            """
            INSERT OR REPLACE INTO action_patterns (pattern, approval_rate, n_trials, last_seen)
            VALUES (?, ?, ?, ?)
            """,
            (pattern, rate, trials, time.time()),
        )


def get_action_approval_rate(pattern: str) -> float | None:
    """Get learned approval rate for a pattern."""
    with _get_db() as con:
        row = con.execute(
            "SELECT approval_rate, n_trials FROM action_patterns WHERE pattern = ? AND n_trials >= 3",
            (pattern,),
        ).fetchone()
    if row:
        return row[0]
    return None


def should_auto_approve(pattern: str, tier: str) -> bool:
    """Decide if an action should be auto-approved based on learned patterns."""
    if tier == "trivial":
        return True

    rate = get_action_approval_rate(pattern)
    if rate is None:
        return False

    # Thresholds by tier
    thresholds = {"low": 0.8, "medium": 0.9, "high": 0.95}
    return rate >= thresholds.get(tier, 0.9)


def get_tool_priority(tools: list[str]) -> list[str]:
    """Reorder tools by learned user affinity (highest first)."""
    affinities = [(t, get_tool_affinity(t)) for t in tools]
    affinities.sort(key=lambda x: x[1], reverse=True)
    return [t for t, _ in affinities]


def adapt_response_style(text: str, prefs: dict[str, float] | None = None) -> str:
    """Adjust response style based on learned preferences."""
    if prefs is None:
        prefs = get_preferences()

    # This is a placeholder - real implementation would use LLM rewriting
    # For now, return guidance for the model
    guidance = []
    if prefs.get("verbosity", 0.5) < 0.3:
        guidance.append("Be extremely concise: 1-2 sentences max.")
    elif prefs.get("verbosity", 0.5) > 0.7:
        guidance.append("Provide detailed explanations with context.")

    if prefs.get("tone", 0.5) < 0.3:
        guidance.append("Use casual, friendly tone.")
    elif prefs.get("tone", 0.5) > 0.7:
        guidance.append("Use professional, formal tone.")

    if prefs.get("technical_depth", 0.5) < 0.3:
        guidance.append("Avoid technical jargon; explain simply.")
    elif prefs.get("technical_depth", 0.5) > 0.7:
        guidance.append("Include technical details, commands, code.")

    return " ".join(guidance) if guidance else ""


def stats() -> dict[str, Any]:
    with _get_db() as con:
        prefs = dict(con.execute("SELECT category, value, certainty, n_observations FROM preferences").fetchall())
        tools = dict(con.execute("SELECT tool_name, affinity, n_uses FROM tool_preferences").fetchall())
        patterns = con.execute("SELECT pattern, approval_rate, n_trials FROM action_patterns WHERE n_trials >= 3").fetchall()

    return {
        "preferences": {k: {"value": v[0], "certainty": v[1], "observations": v[2]} for k, v in prefs.items()},
        "tool_affinities": tools,
        "action_patterns": [{"pattern": p[0], "approval_rate": p[1], "trials": p[2]} for p in patterns],
    }


def reset_learning() -> None:
    """Reset all learned preferences (for testing or user request)."""
    with _lock, _get_db() as con:
        con.execute("DELETE FROM feedback")
        con.execute("DELETE FROM preferences")
        con.execute("DELETE FROM tool_preferences")
        con.execute("DELETE FROM action_patterns")


if __name__ == "__main__":
    # Self-test
    print("Defaults:", DEFAULTS)

    # Simulate user feedback
    record_feedback("verbosity", "correction", -0.5, {"user_said": "be more concise"})
    record_feedback("verbosity", "approval", 0.8, {"user_said": "perfect, thanks"})
    record_feedback("proactivity", "denial", -0.7, {"user_said": "don't do that automatically"})
    record_feedback("tool_usage", "approval", 0.6, {"tool": "web_search"})

    record_tool_feedback("web_search", "approval")
    record_tool_feedback("web_search", "approval")
    record_tool_feedback("send_email", "denial")

    record_action_pattern("email_delete:marketing", True)
    record_action_pattern("email_delete:marketing", True)
    record_action_pattern("email_delete:marketing", False)
    record_action_pattern("email_archive:newsletter", True)
    record_action_pattern("email_archive:newsletter", True)

    print("\nLearned preferences:", get_preferences())
    print("\nTool affinities:", {k: v for k, v in stats()["tool_affinities"].items()})
    print("\nAction patterns:", stats()["action_patterns"])
    print("\nAuto-approve email_delete:marketing (low)?", should_auto_approve("email_delete:marketing", "low"))
    print("Auto-approve email_delete:marketing (medium)?", should_auto_approve("email_delete:marketing", "medium"))