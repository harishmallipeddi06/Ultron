"""Model Routing Optimizer — Learns optimal model selection per task type.

Uses multi-armed bandit / contextual bandit to route requests to best models
based on latency, success rate, and user satisfaction.
"""

from __future__ import annotations

import json
import logging
import random
import sqlite3
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ultron.core.paths import get_config_dir

CONFIG_DIR = get_config_dir()
ROUTING_DB = CONFIG_DIR / "model_routing.db"

_lock = threading.Lock()
logger = logging.getLogger(__name__)


@dataclass
class ModelStats:
    model: str
    task_type: str
    calls: int = 0
    successes: int = 0
    failures: int = 0
    total_latency_ms: float = 0.0
    total_tokens: int = 0
    user_ratings: list[int] = field(default_factory=list)  # 1-5 scale
    last_updated: float = field(default_factory=time.time)

    @property
    def success_rate(self) -> float:
        return self.successes / self.calls if self.calls > 0 else 0.0

    @property
    def avg_latency_ms(self) -> float:
        return self.total_latency_ms / self.calls if self.calls > 0 else 0.0

    @property
    def avg_rating(self) -> float:
        return sum(self.user_ratings) / len(self.user_ratings) if self.user_ratings else 3.0

    @property
    def score(self) -> float:
        """Combined score for bandit selection (higher = better)."""
        # Weighted: 40% success, 30% speed (inverse), 30% rating
        speed_score = max(0, 1.0 - self.avg_latency_ms / 10000)  # Normalize to ~10s max
        rating_score = self.avg_rating / 5.0
        return 0.4 * self.success_rate + 0.3 * speed_score + 0.3 * rating_score


# Task type classification
TASK_TYPES = [
    "weather",
    "web_search",
    "email_read",
    "email_write",
    "pc_control",
    "screen_reading",
    "memory_recall",
    "calendar",
    "reminder",
    "file_ops",
    "media_control",
    "system_status",
    "general_chat",
    "coding",
    "analysis",
    "creative",
    "planning",
]


def _get_db() -> sqlite3.Connection:
    ROUTING_DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(ROUTING_DB, timeout=30)
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript("""
        CREATE TABLE IF NOT EXISTS model_stats (
            model TEXT NOT NULL,
            task_type TEXT NOT NULL,
            calls INTEGER DEFAULT 0,
            successes INTEGER DEFAULT 0,
            failures INTEGER DEFAULT 0,
            total_latency_ms REAL DEFAULT 0,
            total_tokens INTEGER DEFAULT 0,
            user_ratings TEXT DEFAULT '[]',
            last_updated REAL NOT NULL,
            PRIMARY KEY (model, task_type)
        );
        CREATE INDEX IF NOT EXISTS idx_routing_task ON model_stats(task_type);
    """)
    return con


def record_model_call(
    model: str,
    task_type: str,
    latency_ms: float,
    success: bool,
    tokens: int = 0,
    user_rating: int | None = None,
) -> None:
    """Record a model call outcome for learning."""
    if task_type not in TASK_TYPES:
        task_type = "general_chat"

    with _lock, _get_db() as con:
        # Get existing
        row = con.execute(
            "SELECT calls, successes, failures, total_latency_ms, total_tokens, user_ratings FROM model_stats WHERE model = ? AND task_type = ?",
            (model, task_type),
        ).fetchone()

        if row:
            calls, successes, failures, total_latency, total_tokens, ratings_json = row
            ratings = json.loads(ratings_json or "[]")
            calls += 1
            if success:
                successes += 1
            else:
                failures += 1
            total_latency += latency_ms
            total_tokens += tokens
            if user_rating is not None:
                ratings.append(user_rating)
                # Keep last 100 ratings
                ratings = ratings[-100:]
        else:
            calls = 1
            successes = 1 if success else 0
            failures = 0 if success else 1
            total_latency = latency_ms
            total_tokens = tokens
            ratings = [user_rating] if user_rating is not None else []

        con.execute(
            """INSERT OR REPLACE INTO model_stats
               (model, task_type, calls, successes, failures, total_latency_ms, total_tokens, user_ratings, last_updated)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (model, task_type, calls, successes, failures, total_latency, total_tokens, json.dumps(ratings), time.time()),
        )


def get_model_stats(model: str, task_type: str) -> ModelStats | None:
    """Get stats for a model/task combination."""
    with _get_db() as con:
        row = con.execute(
            "SELECT model, task_type, calls, successes, failures, total_latency_ms, total_tokens, user_ratings FROM model_stats WHERE model = ? AND task_type = ?",
            (model, task_type),
        ).fetchone()

    if row:
        return ModelStats(
            model=row[0],
            task_type=row[1],
            calls=row[2],
            successes=row[3],
            failures=row[4],
            total_latency_ms=row[5],
            total_tokens=row[6],
            user_ratings=json.loads(row[7] or "[]"),
        )
    return None


def get_best_model_for_task(task_type: str, available_models: list[str] | None = None) -> str | None:
    """Get the best model for a task type using bandit selection (UCB)."""
    if available_models is None:
        available_models = ["ultron-free", "qwen3.5:2b", "nemotron", "gpt-4o", "claude-3.5-sonnet"]

    if task_type not in TASK_TYPES:
        task_type = "general_chat"

    # Get stats for all available models
    model_scores = []
    for model in available_models:
        stats = get_model_stats(model, task_type)
        if stats and stats.calls >= 5:  # Minimum exploration threshold
            # UCB1: score + exploration bonus
            exploration = (2 * time.time() / stats.last_updated) ** 0.5 if stats.last_updated > 0 else 1.0
            ucb_score = stats.score + 0.1 * exploration
            model_scores.append((model, ucb_score, stats))
        elif stats:
            # Not enough data, slight preference for exploration
            model_scores.append((model, 0.5, stats))
        else:
            # No data, neutral score
            model_scores.append((model, 0.5, None))

    if not model_scores:
        return available_models[0] if available_models else None

    # Sort by score (descending)
    model_scores.sort(key=lambda x: x[1], reverse=True)

    # Epsilon-greedy: 90% best, 10% random exploration
    if random.random() < 0.1:
        return random.choice(available_models)

    return model_scores[0][0]


def get_routing_policy(task_type: str) -> dict[str, Any]:
    """Get full routing policy for a task type."""
    models = ["ultron-free", "qwen3.5:2b", "nemotron", "gpt-4o", "claude-3.5-sonnet"]
    policy = {}

    for model in models:
        stats = get_model_stats(model, task_type)
        if stats:
            policy[model] = {
                "score": stats.score,
                "success_rate": stats.success_rate,
                "avg_latency_ms": stats.avg_latency_ms,
                "avg_rating": stats.avg_rating,
                "calls": stats.calls,
            }

    # Sort by score
    sorted_models = sorted(policy.items(), key=lambda x: x[1]["score"], reverse=True)
    return {
        "task_type": task_type,
        "ranked_models": [m for m, _ in sorted_models],
        "details": dict(sorted_models),
        "recommended": sorted_models[0][0] if sorted_models else "ultron-free",
    }


def classify_task_type(user_input: str, tools_called: list[str] | None = None) -> str:
    """Classify user request into task type."""
    text = user_input.lower()

    # Tool-based classification
    if tools_called:
        if any(t in tools_called for t in ["get_weather"]):
            return "weather"
        if any(t in tools_called for t in ["web_search"]):
            return "web_search"
        if any(t in tools_called for t in ["check_email"]):
            return "email_read"
        if any(t in tools_called for t in ["draft_email"]):
            return "email_write"
        if any(t in tools_called for t in ["desktop_click", "desktop_keys", "desktop_type", "open_app", "open_website"]):
            return "pc_control"
        if any(t in tools_called for t in ["read_screen"]):
            return "screen_reading"
        if any(t in tools_called for t in ["recall", "remember"]):
            return "memory_recall"
        if any(t in tools_called for t in ["calendar_events", "add_calendar_event"]):
            return "calendar"
        if any(t in tools_called for t in ["set_reminder", "list_reminders", "cancel_reminder"]):
            return "reminder"
        if any(t in tools_called for t in ["find_files", "open_file", "move_file"]):
            return "file_ops"
        if any(t in tools_called for t in ["media_control", "set_brightness"]):
            return "media_control"
        if any(t in tools_called for t in ["system_status"]):
            return "system_status"

    # Keyword-based classification
    if any(w in text for w in ["weather", "temperature", "forecast", "rain", "sunny"]):
        return "weather"
    if any(w in text for w in ["search", "look up", "find", "google", "who is", "what is", "how to"]):
        return "web_search"
    if any(w in text for w in ["email", "mail", "inbox", "message"]):
        return "email_read" if "read" in text or "check" in text else "email_write"
    if any(w in text for w in ["click", "type", "press", "open app", "launch", "desktop", "screen"]):
        return "pc_control"
    if any(w in text for w in ["what's on screen", "read screen", "see on screen"]):
        return "screen_reading"
    if any(w in text for w in ["remember", "recall", "memory", "forgot"]):
        return "memory_recall"
    if any(w in text for w in ["calendar", "schedule", "meeting", "appointment"]):
        return "calendar"
    if any(w in text for w in ["remind", "reminder", "alarm"]):
        return "reminder"
    if any(w in text for w in ["file", "folder", "document", "save", "open file"]):
        return "file_ops"
    if any(w in text for w in ["play", "pause", "volume", "brightness", "music", "video"]):
        return "media_control"
    if any(w in text for w in ["system", "cpu", "memory", "battery", "status"]):
        return "system_status"
    if any(w in text for w in ["code", "program", "function", "debug", "script", "python", "javascript"]):
        return "coding"
    if any(w in text for w in ["analyze", "compare", "research", "investigate", "study"]):
        return "analysis"
    if any(w in text for w in ["write", "create", "make", "story", "poem", "creative", "brainstorm"]):
        return "creative"
    if any(w in text for w in ["plan", "organize", "schedule", "strategy", "roadmap", "steps"]):
        return "planning"

    return "general_chat"


def get_routing_decision(user_input: str, tools_called: list[str] | None = None) -> dict[str, Any]:
    """Get complete routing decision for a request."""
    task_type = classify_task_type(user_input, tools_called)
    policy = get_routing_policy(task_type)

    return {
        "task_type": task_type,
        "recommended_model": policy["recommended"],
        "ranked_models": policy["ranked_models"],
        "policy_details": policy["details"],
    }


# Integration with brain
def apply_routing_to_brain_request(request: dict[str, Any]) -> dict[str, Any]:
    """Modify request to use optimized model routing."""
    messages = request.get("messages", [])
    user_input = ""
    for msg in reversed(messages):
        if msg.get("role") == "user":
            user_input = msg.get("content", "")
            break

    tools_called = request.get("tools_called", [])
    decision = get_routing_decision(user_input, tools_called)

    # Add routing info to request
    request["routing_decision"] = decision

    # If using omni route, we can influence model selection
    if "model" in request and request["model"] == "ultron-free":
        request["model"] = decision["recommended_model"]

    return request


if __name__ == "__main__":
    # Test
    print("Testing model routing...")

    # Simulate some calls
    record_model_call("ultron-free", "weather", 500, True, 100)
    record_model_call("ultron-free", "weather", 600, True, 120)
    record_model_call("nemotron", "weather", 2000, True, 200)
    record_model_call("nemotron", "weather", 2100, False, 180)

    decision = get_routing_decision("What's the weather like today?")
    print(f"Routing decision: {json.dumps(decision, indent=2)}")

    policy = get_routing_policy("weather")
    print(f"Weather policy: {json.dumps(policy, indent=2)}")