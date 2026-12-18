"""Skill Automation — Automatic skill discovery, synthesis, and installation."""

from __future__ import annotations

import logging
import threading
import time
from typing import Any

from ultron.core.paths import get_config_dir
from ultron.server.ultron_safety import _lock, db

logger = logging.getLogger(__name__)

AUTOMATION_DB = get_config_dir() / "skill_automation.db"

_SKILL_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "discover_skills",
            "description": "Analyze recent tool usage patterns to discover potential new skills.",
            "parameters": {
                "type": "object",
                "properties": {
                    "hours_back": {"type": "integer", "description": "How far back to analyze (default 24)"},
                    "min_confidence": {"type": "number", "description": "Minimum confidence threshold (default 0.7)"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "synthesize_skill",
            "description": "Generate a new skill from a discovered pattern specification.",
            "parameters": {
                "type": "object",
                "properties": {
                    "skill_name": {"type": "string", "description": "Name for the new skill"},
                    "description": {"type": "string", "description": "What the skill should do"},
                    "trigger_phrases": {"type": "array", "items": {"type": "string"}},
                    "tool_sequence": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["skill_name", "description", "trigger_phrases", "tool_sequence"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "install_skill",
            "description": "Install a synthesized skill into the registry.",
            "parameters": {
                "type": "object",
                "properties": {
                    "skill_path": {"type": "string", "description": "Path to the synthesized skill file"},
                },
                "required": ["skill_path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_skills",
            "description": "List all installed skills and their status.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
]

_SKILL_NAMES = {t["function"]["name"] for t in _SKILL_TOOLS}

# Exports expected by ultron_brain._tools()
TOOLS = _SKILL_TOOLS
NAMES = _SKILL_NAMES


def _init_db():
    import sqlite3
    AUTOMATION_DB.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(AUTOMATION_DB) as con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS automation_log (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                action TEXT NOT NULL,
                details TEXT,
                success INTEGER,
                ts REAL NOT NULL
            )
        """)


def _log(action: str, details: str, success: bool):
    import sqlite3
    with _lock, sqlite3.connect(AUTOMATION_DB) as con:
        con.execute(
            "INSERT INTO automation_log (action, details, success, ts) VALUES (?,?,?,?)",
            (action, details, int(success), time.time()),
        )


def run(name: str, args: dict[str, Any], said: str) -> Any:
    if name == "discover_skills":
        return _discover_skills(args.get("hours_back", 24), args.get("min_confidence", 0.7))
    if name == "synthesize_skill":
        return _synthesize_skill(
            args["skill_name"],
            args["description"],
            args["trigger_phrases"],
            args["tool_sequence"],
        )
    if name == "install_skill":
        return _install_skill(args["skill_path"])
    if name == "list_skills":
        return _list_skills()
    return f"Unknown skill automation tool {name}"


def _discover_skills(hours_back: int, min_confidence: float) -> dict:
    """Discover skill patterns from recent tool usage."""
    from ultron.skills.discovery import discover_patterns
    from ultron.memory.vector_store import search_memories

    cutoff = time.time() - (hours_back * 3600)
    memories = search_memories("tool", k=200)

    # Filter by time
    recent = [m for m in memories if m.get("timestamp", 0) > cutoff]

    if not recent:
        return {"skills": [], "message": "No recent tool usage to analyze"}

    patterns = discover_patterns(hours_back=hours_back, min_frequency=2)
    filtered = [p for p in patterns if p.confidence >= min_confidence]

    _log("discover_skills", f"Found {len(filtered)} skills", True)

    return {
        "skills": [
            {
                "name": p.name,
                "description": p.description,
                "trigger_phrases": p.trigger_phrases,
                "tool_sequence": [s.get("tool", "") for s in p.sequence],
                "confidence": p.confidence,
                "frequency": p.frequency,
            }
            for p in filtered
        ],
        "analyzed_memories": len(recent),
    }


def _synthesize_skill(name: str, description: str, triggers: list[str], tools: list[str]) -> dict:
    """Synthesize a skill from specification."""
    from ultron.skills.synthesis import synthesize_skill

    spec = {
        "name": name,
        "description": description,
        "trigger_phrases": triggers,
        "tool_sequence": tools,
        "confidence": 0.8,
        "frequency": 1,
    }

    result = synthesize_skill(spec)

    if result:
        _log("synthesize_skill", f"Created {name} at {result}", True)
        return {"success": True, "skill_path": result, "message": "Skill synthesized successfully"}
    else:
        _log("synthesize_skill", f"Failed: synthesis returned None", False)
        return {"success": False, "error": "Synthesis failed"}


def _install_skill(skill_path: str) -> dict:
    """Install a skill into the registry."""
    from ultron.skills.registry import install_skill

    try:
        skill = install_skill(skill_path)
        _log("install_skill", f"Installed {skill.name} v{skill.version}", True)
        return {"success": True, "skill": skill.name, "version": skill.version}
    except Exception as e:
        _log("install_skill", f"Failed: {e}", False)
        return {"success": False, "error": str(e)}


def _list_skills() -> dict:
    """List all installed skills."""
    from ultron.skills.registry import list_skills

    skills = list_skills()
    return {
        "skills": [
            {
                "name": s.name,
                "version": s.version,
                "enabled": s.enabled,
                "description": s.description,
                "installed_at": s.installed_at,
            }
            for s in skills
        ]
    }


def get_tools() -> list[dict]:
    return _SKILL_TOOLS


# Background automation
def _automation_scheduler():
    """Periodically discover and install high-confidence skills."""
    _init_db()

    while True:
        try:
            time.sleep(7200)  # Every 2 hours

            # Discover
            result = _discover_skills(48, 0.85)
            skills = result.get("skills", [])

            for skill in skills[:3]:  # Max 3 per cycle
                # Synthesize
                synth = _synthesize_skill(
                    skill["name"],
                    skill["description"],
                    skill["trigger_phrases"],
                    skill["tool_sequence"],
                )
                if synth.get("success"):
                    _install_skill(synth["skill_path"])
                    logger.info(f"Auto-installed skill: {skill['name']}")

        except Exception as e:
            logger.warning(f"Skill automation scheduler error: {e}")


def start_automation():
    """Start the background skill automation."""
    threading.Thread(target=_automation_scheduler, name="ultron-skill-auto", daemon=True).start()
    logger.info("Skill automation started")


if __name__ == "__main__":
    # Test
    start_automation()
    time.sleep(2)
    print("Skill automation test complete")