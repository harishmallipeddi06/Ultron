"""Cross-Modal Grounding — Reference Resolution.

Resolves references across modalities:
- "Click that" (voice) → vision finds "that" on screen → desktop_click executes
- "Scroll down" → vision confirms scroll happened
- "What's that?" → vision + audio context → answer

No modality isolation — unified understanding.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx
import numpy as np

from ultron.core.paths import get_config_dir
from ultron.world_model.perception import PerceptionResult, perceive_all

LOCAL_URL = os.environ.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
GROUNDING_MODEL = os.environ.get("ULTRON_GROUNDING_MODEL", "qwen3.5:2b")

CONFIG_DIR = get_config_dir()
GROUNDING_DB = CONFIG_DIR / "grounding.db"

_lock = threading.Lock()


@dataclass
class GroundedReference:
    reference: str           # Original reference: "that", "the button", "it"
    modality: str            # "voice", "text", "gesture"
    resolved_to: dict[str, Any]  # What it refers to: {"type": "ui_element", "id": 5, "text": "Submit"}
    confidence: float        # 0-1
    context: PerceptionResult


@dataclass
class GroundingResult:
    original_command: str
    grounded_actions: list[dict[str, Any]]  # Executable tool calls
    unresolved: list[str]  # References that couldn't be grounded
    confidence: float


def _get_db() -> sqlite3.Connection:
    GROUNDING_DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(GROUNDING_DB, timeout=30)
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript("""
        CREATE TABLE IF NOT EXISTS groundings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts REAL NOT NULL,
            command TEXT NOT NULL,
            perception TEXT NOT NULL,
            grounded_actions TEXT NOT NULL,
            confidence REAL NOT NULL,
            success INTEGER
        );
        CREATE INDEX IF NOT EXISTS idx_ground_ts ON groundings(ts);
    """)
    return con


GROUNDING_SYSTEM = """You are Ultron's cross-modal grounding system. Resolve vague references into executable actions.

INPUT:
- User command (voice/text): "click that", "scroll down", "what's this?"
- Current perception: screen content, active app, UI elements detected

OUTPUT: JSON with executable tool calls
{
  "grounded_actions": [
    {"tool": "desktop_click", "args": {"id": 5, "app": "Edge"}, "confidence": 0.9}
  ],
  "unresolved": [],
  "confidence": 0.85
}

RULES:
- "that", "this", "it" → find matching UI element on screen
- "there", "here" → spatial reference on screen
- "the button", "the link" → find by text/role
- "scroll down/up" → desktop_keys with pagedown/pageup
- "go back" → alt+left in browser
- If ambiguous, return multiple candidates with confidence
- Never guess — if uncertain, mark as unresolved"""


def _detect_ui_elements(perception: PerceptionResult) -> list[dict[str, Any]]:
    """Extract UI elements from screen perception."""
    # In practice, would use desktop_elements tool or vision model with structured output
    # For now, parse from screen_text
    elements = []

    # Simple pattern matching for common UI elements
    text = perception.screen_text
    lines = text.split("\n")

    for i, line in enumerate(lines):
        line = line.strip()
        if not line:
            continue

        # Detect buttons, links, tabs, inputs
        elem_type = "text"
        if any(kw in line.lower() for kw in ["button", "click", "submit", "send", "ok", "cancel", "yes", "no"]):
            elem_type = "button"
        elif any(kw in line.lower() for kw in ["link", "http", "www.", ".com", "/"]):
            elem_type = "link"
        elif line.endswith(":") and len(line) < 30:
            elem_type = "label"
        elif "tab" in line.lower():
            elem_type = "tab"

        elements.append({
            "id": i,
            "text": line[:100],
            "type": elem_type,
            "line": i,
        })

    return elements


def _llm_ground(command: str, perception: PerceptionResult, ui_elements: list[dict]) -> GroundingResult:
    """Use LLM to ground command in perception."""
    elements_text = "\n".join(f"[{e['id']}] {e['type']}: {e['text']}" for e in ui_elements[:30])

    prompt = f"""User Command: "{command}"

Current Screen (UI Elements):
{elements_text}

Active App: {perception.active_app}

Resolve the command into executable tool calls."""

    try:
        r = httpx.post(
            f"{LOCAL_URL}/api/chat",
            json={
                "model": GROUNDING_MODEL,
                "stream": False,
                "think": False,
                "messages": [
                    {"role": "system", "content": GROUNDING_SYSTEM},
                    {"role": "user", "content": prompt},
                ],
                "options": {"temperature": 0.1, "num_ctx": 8192},
            },
            timeout=30,
        )
        r.raise_for_status()
        content = r.json().get("message", {}).get("content", "").strip()

        import re
        match = re.search(r"\{.*\}", content, re.DOTALL)
        if match:
            data = json.loads(match.group(0))
            return GroundingResult(
                original_command=command,
                grounded_actions=data.get("grounded_actions", []),
                unresolved=data.get("unresolved", []),
                confidence=data.get("confidence", 0.5),
            )
    except Exception as e:
        print(f"Grounding failed: {e}")

    return GroundingResult(command, [], [command], 0.0)


def ground_command(command: str, perception: PerceptionResult | None = None) -> GroundingResult:
    """Ground a user command in current perception."""
    if perception is None:
        perception = perceive_all()

    ui_elements = _detect_ui_elements(perception)

    # Quick pattern matching for common commands
    quick_ground = _quick_ground(command, perception, ui_elements)
    if quick_ground.grounded_actions:
        return quick_ground

    # Fall back to LLM
    return _llm_ground(command, perception, ui_elements)


def _quick_ground(command: str, perception: PerceptionResult, ui_elements: list[dict]) -> GroundingResult:
    """Fast pattern-based grounding for common commands."""
    cmd = command.lower().strip()

    # Scroll commands
    if re.search(r"scroll\s+(down|up)", cmd):
        direction = "down" if "down" in cmd else "up"
        key = "pagedown" if direction == "down" else "pageup"
        return GroundingResult(
            command,
            [{"tool": "desktop_keys", "args": {"keys": key, "app": perception.active_app or "Edge"}, "confidence": 0.95}],
            [],
            0.95,
        )

    # Tab navigation
    if "next tab" in cmd:
        return GroundingResult(command, [{"tool": "desktop_keys", "args": {"keys": "ctrl+tab", "app": perception.active_app or "Edge"}, "confidence": 0.95}], [], 0.95)
    if "previous tab" in cmd or "last tab" in cmd:
        return GroundingResult(command, [{"tool": "desktop_keys", "args": {"keys": "ctrl+shift+tab", "app": perception.active_app or "Edge"}, "confidence": 0.95}], [], 0.95)

    # Browser navigation
    if "go back" in cmd:
        return GroundingResult(command, [{"tool": "desktop_keys", "args": {"keys": "alt+left", "app": perception.active_app or "Edge"}, "confidence": 0.95}], [], 0.95)
    if "go forward" in cmd:
        return GroundingResult(command, [{"tool": "desktop_keys", "args": {"keys": "alt+right", "app": perception.active_app or "Edge"}, "confidence": 0.95}], [], 0.95)

    # Media control
    media_actions = {
        "play": "play_pause", "pause": "play_pause", "resume": "play_pause",
        "next": "next", "skip": "next", "previous": "previous", "back": "previous",
        "mute": "mute", "unmute": "mute",
        "volume up": "volume_up", "louder": "volume_up",
        "volume down": "volume_down", "quieter": "volume_down",
    }
    for phrase, action in media_actions.items():
        if phrase in cmd:
            return GroundingResult(command, [{"tool": "media_control", "args": {"action": action}, "confidence": 0.9}], [], 0.9)

    # "Click that" / "Click this" - find most prominent clickable element
    if re.search(r"\b(click|press|tap)\s+(that|this|it|there)\b", cmd):
        # Find buttons/links in UI elements
        clickable = [e for e in ui_elements if e["type"] in ("button", "link", "tab")]
        if clickable:
            # Prefer elements with action words
            actionable = [e for e in clickable if any(w in e["text"].lower() for w in ["click", "submit", "send", "ok", "yes", "go", "open", "view", "more"])]
            target = actionable[0] if actionable else clickable[0]
            return GroundingResult(
                command,
                [{"tool": "desktop_click", "args": {"id": target["id"], "app": perception.active_app or "Edge"}, "confidence": 0.8}],
                [],
                0.8,
            )

    return GroundingResult(command, [], [], 0.0)


def resolve_reference(reference: str, perception: PerceptionResult) -> GroundedReference | None:
    """Resolve a specific reference (e.g., "that button") to a UI element."""
    ui_elements = _detect_ui_elements(perception)

    ref_lower = reference.lower()

    # Direct text match
    for elem in ui_elements:
        if elem["text"].lower() in ref_lower or ref_lower in elem["text"].lower():
            return GroundedReference(
                reference=reference,
                modality="text",
                resolved_to={"type": "ui_element", **elem},
                confidence=0.9,
                context=perception,
            )

    # Type-based match
    if "button" in ref_lower:
        buttons = [e for e in ui_elements if e["type"] == "button"]
        if buttons:
            return GroundedReference(reference, "text", {"type": "ui_element", **buttons[0]}, 0.7, perception)
    if "link" in ref_lower:
        links = [e for e in ui_elements if e["type"] == "link"]
        if links:
            return GroundedReference(reference, "text", {"type": "ui_element", **links[0]}, 0.7, perception)
    if "tab" in ref_lower:
        tabs = [e for e in ui_elements if e["type"] == "tab"]
        if tabs:
            return GroundedReference(reference, "text", {"type": "ui_element", **tabs[0]}, 0.7, perception)

    return None


def execute_grounded(grounding: GroundingResult, conv_id: str = "grounding") -> list[dict[str, Any]]:
    """Execute grounded actions via Ultron brain."""
    from ultron.server.ultron_brain import _run_tool

    results = []
    for action in grounding.grounded_actions:
        tool = action.get("tool")
        args = action.get("args", {})
        try:
            result = _run_tool(conv_id, tool, args, grounding.original_command)
            results.append({"tool": tool, "args": args, "result": result, "success": True})
        except Exception as e:
            results.append({"tool": tool, "args": args, "error": str(e), "success": False})

    # Log grounding
    with _lock, _get_db() as con:
        con.execute(
            "INSERT INTO groundings (ts, command, perception, grounded_actions, confidence, success) VALUES (?, ?, ?, ?, ?, ?)",
            (
                time.time(),
                grounding.original_command,
                json.dumps({"screen": grounding.original_command[:200]}),
                json.dumps(grounding.grounded_actions),
                grounding.confidence,
                1 if all(r["success"] for r in results) else 0,
            ),
        )

    return results


def get_grounding_history(limit: int = 50) -> list[dict[str, Any]]:
    """Get recent grounding history."""
    with _get_db() as con:
        rows = con.execute(
            "SELECT ts, command, grounded_actions, confidence, success FROM groundings ORDER BY ts DESC LIMIT ?",
            (limit,),
        ).fetchall()

    return [
        {"ts": r[0], "command": r[1], "actions": json.loads(r[2]), "confidence": r[3], "success": bool(r[4])}
        for r in rows
    ]


if __name__ == "__main__":
    # Test
    perception = perceive_all("What's on screen?")
    print(f"Perception: {perception.summary}")

    commands = [
        "scroll down",
        "click that button",
        "go back",
        "next tab",
        "volume up",
        "pause",
    ]

    for cmd in commands:
        result = ground_command(cmd, perception)
        print(f"\n'{cmd}' -> {result.grounded_actions} (conf: {result.confidence:.2f})")