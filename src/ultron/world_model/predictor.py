"""Predictive World Model — State Transition Prediction.

Given current state + action → predicts next state.
Used for: planning verification, anomaly detection, "did that click work?"
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
import numpy as np

from ultron.core.paths import get_config_dir
from ultron.world_model.perception import PerceptionResult

LOCAL_URL = os.environ.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
PREDICTOR_MODEL = os.environ.get("ULTRON_PREDICTOR_MODEL", "qwen3.5:2b")

CONFIG_DIR = get_config_dir()
PREDICTOR_DB = CONFIG_DIR / "world_model.db"

_lock = threading.Lock()


@dataclass
class StateTransition:
    state_before: PerceptionResult
    action: dict[str, Any]        # {"tool": "desktop_click", "args": {"id": 5, "app": "Edge"}}
    state_after: PerceptionResult | None
    predicted_after: PerceptionResult | None
    success: bool
    ts: float


def _get_db() -> sqlite3.Connection:
    PREDICTOR_DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(PREDICTOR_DB, timeout=30)
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript("""
        CREATE TABLE IF NOT EXISTS transitions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts REAL NOT NULL,
            state_before TEXT NOT NULL,
            action TEXT NOT NULL,
            state_after TEXT,
            predicted_after TEXT,
            success INTEGER NOT NULL,
            reward REAL
        );
        CREATE INDEX IF NOT EXISTS idx_trans_ts ON transitions(ts);
        CREATE INDEX IF NOT EXISTS idx_trans_action ON transitions(action);

        CREATE TABLE IF NOT EXISTS action_effects (
            action_pattern TEXT PRIMARY KEY,
            typical_changes TEXT,       -- JSON: what typically changes
            success_rate REAL,
            avg_latency_ms REAL,
            n_observations INTEGER,
            updated_ts REAL
        );
    """)
    return con


PREDICTOR_SYSTEM = """You are Ultron's world model. Predict the next state after an action.

Given:
1. Current state (screen, audio, active app, system)
2. Action to perform (tool + args)

Predict:
- What will change on screen
- What the new active app/window will be
- Any system metric changes
- Whether the action will succeed
- Potential failure modes

Output JSON:
{
  "predicted_screen": "description of screen after action",
  "predicted_active_app": "app name",
  "predicted_system_changes": {"cpu": 0, "ram": 0},
  "success_probability": 0.0-1.0,
  "failure_modes": ["mode1", "mode2"],
  "verification_hints": ["how to verify success"]
}"""


def _llm_predict(state: PerceptionResult, action: dict[str, Any]) -> PerceptionResult | None:
    """Use LLM to predict next state."""
    prompt = f"""Current State:
Screen: {state.screen_text[:500]}
Active App: {state.active_app}
System: CPU={state.system_state.get('cpu_percent', '?')}% RAM={state.system_state.get('ram_percent', '?')}%

Action: {json.dumps(action)}

Predict the resulting state."""

    try:
        r = httpx.post(
            f"{LOCAL_URL}/api/chat",
            json={
                "model": PREDICTOR_MODEL,
                "stream": False,
                "think": False,
                "messages": [
                    {"role": "system", "content": PREDICTOR_SYSTEM},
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
            pred = json.loads(match.group(0))
            return PerceptionResult(
                summary=pred.get("predicted_screen", "")[:200],
                screen_text=pred.get("predicted_screen", ""),
                audio_text="",
                active_app=pred.get("predicted_active_app", state.active_app),
                system_state={**state.system_state, **pred.get("predicted_system_changes", {})},
                anomalies=[],
            )
    except Exception as e:
        print(f"Prediction failed: {e}")

    # Fallback: simple heuristic prediction
    tool = action.get("tool", "")
    if tool == "desktop_click":
        return PerceptionResult(
            summary=f"Clicked element in {state.active_app}",
            screen_text=f"[Predicted] Click action in {state.active_app}",
            audio_text="",
            active_app=state.active_app,
            system_state=state.system_state,
            anomalies=[],
        )
    elif tool == "desktop_type":
        return PerceptionResult(
            summary=f"Typed text in {state.active_app}",
            screen_text=f"[Predicted] Text entered in {state.active_app}",
            audio_text="",
            active_app=state.active_app,
            system_state=state.system_state,
            anomalies=[],
        )
    elif tool == "open_app":
        app = action.get("args", {}).get("name", "app")
        return PerceptionResult(
            summary=f"Opened {app}",
            screen_text=f"[Predicted] {app} window opened",
            audio_text="",
            active_app=app,
            system_state=state.system_state,
            anomalies=[],
        )
    return None


def predict_next_state(state: PerceptionResult, action: dict[str, Any]) -> PerceptionResult | None:
    """Predict state after action."""
    # Try learned model first
    learned = _get_learned_prediction(action)
    if learned:
        return learned

    # Fall back to LLM
    return _llm_predict(state, action)


def _get_learned_prediction(action: dict[str, Any]) -> PerceptionResult | None:
    """Get prediction from learned action effects."""
    action_pattern = f"{action.get('tool', '')}:{json.dumps(action.get('args', {}), sort_keys=True)[:100]}"

    with _get_db() as con:
        row = con.execute(
            "SELECT typical_changes, success_rate FROM action_effects WHERE action_pattern = ?",
            (action_pattern,),
        ).fetchone()

    if row and row[1] > 0.7:  # Only use if reasonably reliable
        changes = json.loads(row[0] or "{}")
        return PerceptionResult(
            summary=changes.get("screen", "Predicted from experience"),
            screen_text=changes.get("screen", ""),
            audio_text="",
            active_app=changes.get("active_app", ""),
            system_state=changes.get("system", {}),
            anomalies=[],
        )
    return None


def record_transition(
    state_before: PerceptionResult,
    action: dict[str, Any],
    state_after: PerceptionResult | None,
    success: bool,
    reward: float | None = None,
) -> None:
    """Record observed transition for learning."""
    predicted = predict_next_state(state_before, action)

    with _lock, _get_db() as con:
        con.execute(
            """INSERT INTO transitions (ts, state_before, action, state_after, predicted_after, success, reward)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                time.time(),
                json.dumps({"screen": state_before.screen_text, "app": state_before.active_app, "system": state_before.system_state}),
                json.dumps(action),
                json.dumps({"screen": state_after.screen_text, "app": state_after.active_app, "system": state_after.system_state}) if state_after else None,
                json.dumps({"screen": predicted.screen_text, "app": predicted.active_app, "system": predicted.system_state}) if predicted else None,
                1 if success else 0,
                reward,
            ),
        )

    # Update learned action effects
    _update_action_effects(action, state_before, state_after, success)


def _update_action_effects(action: dict, before: PerceptionResult, after: PerceptionResult | None, success: bool) -> None:
    """Learn typical effects of an action."""
    action_pattern = f"{action.get('tool', '')}:{json.dumps(action.get('args', {}), sort_keys=True)[:100]}"

    changes = {}
    if after:
        changes = {
            "screen": after.screen_text[:500],
            "active_app": after.active_app,
            "system": {k: after.system_state.get(k) for k in ["cpu_percent", "ram_percent"] if k in after.system_state},
        }

    with _lock, _get_db() as con:
        row = con.execute(
            "SELECT typical_changes, success_rate, n_observations FROM action_effects WHERE action_pattern = ?",
            (action_pattern,),
        ).fetchone()

        if row:
            old_changes = json.loads(row[0] or "{}")
            old_rate = row[1]
            n = row[2]

            # Exponential moving average for success rate
            new_rate = 0.9 * old_rate + 0.1 * (1 if success else 0)
            n += 1

            # Merge changes (keep most recent)
            merged_changes = {**old_changes, **changes}

            con.execute(
                "UPDATE action_effects SET typical_changes = ?, success_rate = ?, n_observations = ?, updated_ts = ? WHERE action_pattern = ?",
                (json.dumps(merged_changes), new_rate, n, time.time(), action_pattern),
            )
        else:
            con.execute(
                "INSERT INTO action_effects (action_pattern, typical_changes, success_rate, n_observations, updated_ts) VALUES (?, ?, ?, ?, ?)",
                (action_pattern, json.dumps(changes), 1.0 if success else 0.0, 1, time.time()),
            )


def verify_prediction(predicted: PerceptionResult, actual: PerceptionResult) -> dict[str, Any]:
    """Compare prediction with reality."""
    issues = []
    score = 1.0

    # Screen similarity (simple text overlap)
    if predicted.screen_text and actual.screen_text:
        pred_words = set(predicted.screen_text.lower().split())
        act_words = set(actual.screen_text.lower().split())
        if pred_words and act_words:
            overlap = len(pred_words & act_words) / len(pred_words | act_words)
            score *= overlap
            if overlap < 0.3:
                issues.append(f"Screen prediction mismatch (overlap: {overlap:.0%})")

    # App prediction
    if predicted.active_app and actual.active_app:
        if predicted.active_app != actual.active_app:
            issues.append(f"App mismatch: predicted {predicted.active_app}, got {actual.active_app}")
            score *= 0.5

    # System metrics
    for key in ["cpu_percent", "ram_percent"]:
        pred_val = predicted.system_state.get(key)
        act_val = actual.system_state.get(key)
        if pred_val is not None and act_val is not None:
            diff = abs(pred_val - act_val)
            if diff > 20:
                issues.append(f"{key} prediction off by {diff}%")
                score *= 0.8

    return {
        "accuracy": score,
        "issues": issues,
        "matched": len(issues) == 0,
    }


def get_action_reliability(action_pattern: str) -> dict[str, Any]:
    """Get learned reliability stats for an action."""
    with _get_db() as con:
        row = con.execute(
            "SELECT success_rate, avg_latency_ms, n_observations FROM action_effects WHERE action_pattern = ?",
            (action_pattern,),
        ).fetchone()

        if row:
            return {
                "success_rate": row[0],
                "avg_latency_ms": row[1],
                "observations": row[2],
            }

        # Fall back to transition history
        trans = con.execute(
            "SELECT success, ts FROM transitions WHERE action LIKE ? ORDER BY ts DESC LIMIT 100",
            (f"%{action_pattern}%",),
        ).fetchall()

        if trans:
            successes = sum(1 for t in trans if t[0])
            return {
                "success_rate": successes / len(trans),
                "avg_latency_ms": None,
                "observations": len(trans),
            }

    return {"success_rate": None, "avg_latency_ms": None, "observations": 0}


def simulate_plan(initial_state: PerceptionResult, actions: list[dict]) -> list[PerceptionResult]:
    """Simulate a sequence of actions (for planning)."""
    states = [initial_state]
    current = initial_state

    for action in actions:
        predicted = predict_next_state(current, action)
        if predicted:
            states.append(predicted)
            current = predicted
        else:
            states.append(None)
            break

    return states


if __name__ == "__main__":
    # Test
    from ultron.world_model.perception import PerceptionResult

    state = PerceptionResult(
        summary="On desktop, Edge open with GitHub",
        screen_text="GitHub page showing pull request #42",
        audio_text="",
        active_app="Edge",
        system_state={"cpu_percent": 15, "ram_percent": 45},
        anomalies=[],
    )

    action = {"tool": "desktop_click", "args": {"id": 5, "app": "Edge"}}

    predicted = predict_next_state(state, action)
    print(f"Predicted: {predicted.screen_text[:100] if predicted else 'None'}")

    # Simulate outcome
    actual = PerceptionResult(
        summary="Clicked 'Files changed' tab",
        screen_text="GitHub PR #42 - Files changed tab showing 3 files",
        audio_text="",
        active_app="Edge",
        system_state={"cpu_percent": 18, "ram_percent": 45},
        anomalies=[],
    )

    verification = verify_prediction(predicted, actual)
    print(f"Verification: {verification}")

    # Record for learning
    record_transition(state, action, actual, True)
    print("Recorded transition")