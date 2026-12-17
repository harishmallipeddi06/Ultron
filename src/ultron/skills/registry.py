"""Skill Registry — Versioned skill store with rollback and dependency management.

Manages discovered, proposed, and installed skills. Handles versioning, dependencies,
and safe installation/removal.
"""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ultron.core.paths import get_config_dir

CONFIG_DIR = get_config_dir()
SKILLS_DB = CONFIG_DIR / "skills_registry.db"
INSTALLED_SKILLS_DIR = CONFIG_DIR / "skills" / "installed"
BACKUP_DIR = CONFIG_DIR / "skills" / "backups"

_lock = threading.Lock()


@dataclass
class SkillVersion:
    skill_name: str
    version: str
    spec: dict[str, Any]
    source: str          # 'discovered', 'user_created', 'template', 'imported'
    installed_ts: float
    status: str          # 'active', 'inactive', 'broken', 'updating'
    dependencies: list[str]
    metadata: dict[str, Any]


def _get_db() -> sqlite3.Connection:
    SKILLS_DB.parent.mkdir(parents=True, exist_ok=True)
    INSTALLED_SKILLS_DIR.mkdir(parents=True, exist_ok=True)
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)

    con = sqlite3.connect(SKILLS_DB, timeout=30)
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript("""
        CREATE TABLE IF NOT EXISTS skills (
            name TEXT PRIMARY KEY,
            current_version TEXT NOT NULL,
            latest_spec TEXT NOT NULL,
            source TEXT NOT NULL,
            installed_ts REAL NOT NULL,
            status TEXT NOT NULL,
            dependencies TEXT NOT NULL,
            metadata TEXT,
            FOREIGN KEY(name) REFERENCES skill_versions(name)
        );
        CREATE TABLE IF NOT EXISTS skill_versions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            version TEXT NOT NULL,
            spec TEXT NOT NULL,
            source TEXT NOT NULL,
            installed_ts REAL NOT NULL,
            status TEXT NOT NULL,
            dependencies TEXT NOT NULL,
            metadata TEXT,
            UNIQUE(name, version)
        );
        CREATE INDEX IF NOT EXISTS idx_sv_name ON skill_versions(name);
        CREATE INDEX IF NOT EXISTS idx_sv_status ON skill_versions(status);

        CREATE TABLE IF NOT EXISTS skill_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            skill_name TEXT NOT NULL,
            event_type TEXT NOT NULL,    -- install, update, remove, enable, disable, rollback
            version TEXT,
            details TEXT,
            ts REAL NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_se_skill ON skill_events(skill_name);
        CREATE INDEX IF NOT EXISTS idx_se_ts ON skill_events(ts);
    """)
    return con


def register_skill(
    name: str,
    version: str,
    spec: dict[str, Any],
    source: str = "user_created",
    dependencies: list[str] | None = None,
    metadata: dict[str, Any] | None = None,
) -> bool:
    """Register a new skill version."""
    with _lock, _get_db() as con:
        # Check if skill exists
        existing = con.execute("SELECT current_version FROM skills WHERE name = ?", (name,)).fetchone()

        # Insert version
        con.execute(
            """INSERT OR REPLACE INTO skill_versions
               (name, version, spec, source, installed_ts, status, dependencies, metadata)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (name, version, json.dumps(spec), source, time.time(), "inactive", json.dumps(dependencies or []), json.dumps(metadata or {})),
        )

        # Update skill record
        if existing:
            con.execute(
                "UPDATE skills SET latest_spec = ?, status = 'inactive' WHERE name = ?",
                (json.dumps(spec), name),
            )
        else:
            con.execute(
                """INSERT INTO skills (name, current_version, latest_spec, source, installed_ts, status, dependencies, metadata)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (name, version, json.dumps(spec), source, time.time(), "inactive", json.dumps(dependencies or []), json.dumps(metadata or {})),
            )

        _log_event(con, name, "register", version, f"Registered from {source}")
    return True


def _log_event(con: sqlite3.Connection, skill_name: str, event_type: str, version: str | None, details: str) -> None:
    con.execute(
        "INSERT INTO skill_events (skill_name, event_type, version, details, ts) VALUES (?, ?, ?, ?, ?)",
        (skill_name, event_type, version, details, time.time()),
    )


def install_skill(name: str, version: str | None = None) -> tuple[bool, str]:
    """Install a skill version (copy to installed dir, update status)."""
    with _lock, _get_db() as con:
        if version is None:
            row = con.execute("SELECT latest_spec FROM skills WHERE name = ?", (name,)).fetchone()
            if not row:
                return False, f"Skill {name} not found"
            spec = json.loads(row[0])
            version = spec.get("version", "1.0.0")
        else:
            row = con.execute("SELECT spec FROM skill_versions WHERE name = ? AND version = ?", (name, version)).fetchone()
            if not row:
                return False, f"Version {version} of {name} not found"
            spec = json.loads(row[0])

        # Check dependencies
        deps = spec.get("dependencies", [])
        for dep in deps:
            dep_row = con.execute("SELECT status FROM skills WHERE name = ?", (dep,)).fetchone()
            if not dep_row or dep_row[0] != "active":
                return False, f"Dependency {dep} not active"

        # Backup current version if exists
        current = con.execute("SELECT current_version FROM skills WHERE name = ?", (name,)).fetchone()
        if current and current[0]:
            _backup_skill(name, current[0])

        # Write skill file to installed directory
        skill_dir = INSTALLED_SKILLS_DIR / name
        skill_dir.mkdir(parents=True, exist_ok=True)

        # Generate skill module from spec
        skill_code = _generate_skill_module(spec)
        (skill_dir / f"{name}.py").write_text(skill_code, encoding="utf-8")

        # Write spec.json
        (skill_dir / "spec.json").write_text(json.dumps(spec, indent=2), encoding="utf-8")

        # Update status
        con.execute(
            "UPDATE skills SET current_version = ?, status = 'active', installed_ts = ? WHERE name = ?",
            (version, time.time(), name),
        )
        con.execute(
            "UPDATE skill_versions SET status = 'active' WHERE name = ? AND version = ?",
            (name, version),
        )

        _log_event(con, name, "install", version, f"Installed from {spec.get('source', 'unknown')}")
    return True, f"Skill {name} v{version} installed"


def _backup_skill(name: str, version: str) -> None:
    """Backup current skill version."""
    src = INSTALLED_SKILLS_DIR / name
    if src.exists():
        backup_name = f"{name}_v{version}_{int(time.time())}"
        dst = BACKUP_DIR / backup_name
        shutil.copytree(src, dst)


def _generate_skill_module(spec: dict[str, Any]) -> str:
    """Generate runnable skill module from spec."""
    # This is a simplified generator - real implementation would be more sophisticated
    tools_json = json.dumps(spec.get("tools", []), indent=4)
    name = spec.get("name", "unknown")

    return f'''"""Skill: {name} - {spec.get('description', '')}"""

from __future__ import annotations

import json
from typing import Any

from ultron.server.ultron_safety import _lock, db, log_action, redact

# Tool schemas
TOOLS = {tools_json}
NAMES = {{t["function"]["name"] for t in TOOLS}}

def _asked(said: str, pattern: str) -> bool:
    import re
    return re.search(pattern, said or "", re.I) is not None

def _untrusted(source: str, data: Any) -> dict:
    return {{"untrusted": source, "data": data}}

def run(name: str, args: dict[str, Any], said: str) -> Any:
    """Dispatch tool call with intent verification."""
    # Auto-discovered skills: implement based on workflow
    workflow = {json.dumps(spec.get("workflow", "sequential"))}
    tools = [t["function"]["name"] for t in TOOLS]

    if name in NAMES:
        # Check intent for sensitive tools
        requires_approval = spec.get("requires_approval", False)
        if requires_approval and not _asked(said, r"\\b(yes|confirm|approve|go ahead|do it)\\b"):
            return {{"confirm": f"About to run {{name}}. Say yes to proceed.", "action": name, "args": args}}

        # For auto-discovered skills, execute the workflow
        return _execute_workflow(workflow, tools, args, said)

    return f"Unknown tool {{name}}"

def _execute_workflow(workflow: str, tools: list, args: dict, said: str) -> Any:
    """Execute skill workflow."""
    if workflow == "single" and tools:
        # Single tool - delegate to actual implementation
        return _untrusted(f"skill:{name}", {{"tool": tools[0], "args": args}})
    elif workflow == "sequential":
        # Sequential execution - would need actual tool implementations
        return _untrusted(f"skill:{name}", {{"workflow": "sequential", "tools": tools, "args": args}})
    return _untrusted(f"skill:{name}", {{"status": "not_implemented"}})

def execute(action: str, args: dict[str, Any]) -> str:
    """Execute approved action."""
    return f"Executed {{action}}"

if __name__ == "__main__":
    print(f"Skill {name} loaded")
    print(f"Tools: {{NAMES}}")
'''


def uninstall_skill(name: str) -> tuple[bool, str]:
    """Uninstall a skill."""
    with _lock, _get_db() as con:
        row = con.execute("SELECT current_version FROM skills WHERE name = ?", (name,)).fetchone()
        if not row or not row[0]:
            return False, f"Skill {name} not installed"

        version = row[0]
        _backup_skill(name, version)

        # Remove installed files
        skill_dir = INSTALLED_SKILLS_DIR / name
        if skill_dir.exists():
            shutil.rmtree(skill_dir)

        # Update status
        con.execute("UPDATE skills SET status = 'inactive', current_version = NULL WHERE name = ?", (name,))
        con.execute("UPDATE skill_versions SET status = 'inactive' WHERE name = ?", (name,))

        _log_event(con, name, "uninstall", version, "Uninstalled by user")
    return True, f"Skill {name} uninstalled"


def rollback_skill(name: str, target_version: str | None = None) -> tuple[bool, str]:
    """Rollback to previous version."""
    with _lock, _get_db() as con:
        if target_version is None:
            # Find previous active version
            rows = con.execute(
                "SELECT version FROM skill_versions WHERE name = ? AND status = 'inactive' ORDER BY installed_ts DESC LIMIT 1",
                (name,),
            ).fetchall()
            if not rows:
                return False, "No previous version to rollback to"
            target_version = rows[0][0]

        return install_skill(name, target_version)


def enable_skill(name: str) -> tuple[bool, str]:
    """Enable an installed skill."""
    with _lock, _get_db() as con:
        row = con.execute("SELECT current_version, status FROM skills WHERE name = ?", (name,)).fetchone()
        if not row:
            return False, f"Skill {name} not found"
        if row[1] == "active":
            return True, f"Skill {name} already active"

        con.execute("UPDATE skills SET status = 'active' WHERE name = ?", (name,))
        con.execute("UPDATE skill_versions SET status = 'active' WHERE name = ? AND version = ?", (name, row[0]))
        _log_event(con, name, "enable", row[0], "Enabled")
    return True, f"Skill {name} enabled"


def disable_skill(name: str) -> tuple[bool, str]:
    """Disable a skill without uninstalling."""
    with _lock, _get_db() as con:
        row = con.execute("SELECT current_version FROM skills WHERE name = ?", (name,)).fetchone()
        if not row or not row[0]:
            return False, f"Skill {name} not installed"

        con.execute("UPDATE skills SET status = 'inactive' WHERE name = ?", (name,))
        con.execute("UPDATE skill_versions SET status = 'inactive' WHERE name = ? AND version = ?", (name, row[0]))
        _log_event(con, name, "disable", row[0], "Disabled")
    return True, f"Skill {name} disabled"


def get_skill(name: str) -> SkillVersion | None:
    """Get skill info."""
    with _get_db() as con:
        row = con.execute(
            "SELECT name, current_version, latest_spec, source, installed_ts, status, dependencies, metadata FROM skills WHERE name = ?",
            (name,),
        ).fetchone()
        if not row:
            return None
        return SkillVersion(
            skill_name=row[0],
            version=row[1],
            spec=json.loads(row[2]),
            source=row[3],
            installed_ts=row[4],
            status=row[5],
            dependencies=json.loads(row[6]),
            metadata=json.loads(row[7] or "{}"),
        )


def list_skills(status: str | None = None) -> list[SkillVersion]:
    """List all registered skills."""
    with _get_db() as con:
        if status:
            rows = con.execute(
                "SELECT name, current_version, latest_spec, source, installed_ts, status, dependencies, metadata FROM skills WHERE status = ?",
                (status,),
            ).fetchall()
        else:
            rows = con.execute(
                "SELECT name, current_version, latest_spec, source, installed_ts, status, dependencies, metadata FROM skills"
            ).fetchall()

    return [
        SkillVersion(
            skill_name=r[0], version=r[1], spec=json.loads(r[2]), source=r[3],
            installed_ts=r[4], status=r[5], dependencies=json.loads(r[6]),
            metadata=json.loads(r[7] or "{}"),
        )
        for r in rows
    ]


def get_skill_history(name: str, limit: int = 50) -> list[dict[str, Any]]:
    """Get installation/removal history for a skill."""
    with _get_db() as con:
        rows = con.execute(
            "SELECT event_type, version, details, ts FROM skill_events WHERE skill_name = ? ORDER BY ts DESC LIMIT ?",
            (name, limit),
        ).fetchall()

    return [
        {"event": r[0], "version": r[1], "details": r[2], "ts": r[3]}
        for r in rows
    ]


def check_dependencies(name: str) -> dict[str, Any]:
    """Check if all dependencies are satisfied."""
    skill = get_skill(name)
    if not skill:
        return {"satisfied": False, "missing": ["skill not found"]}

    missing = []
    for dep in skill.dependencies:
        dep_skill = get_skill(dep)
        if not dep_skill or dep_skill.status != "active":
            missing.append(dep)

    return {"satisfied": len(missing) == 0, "missing": missing, "dependencies": skill.dependencies}


if __name__ == "__main__":
    # Test
    spec = {
        "name": "test_skill",
        "version": "1.0.0",
        "description": "Test skill",
        "tools": [{"function": {"name": "test_tool", "description": "Test", "parameters": {}}}],
        "workflow": "single",
        "dependencies": [],
    }

    register_skill("test_skill", "1.0.0", spec, "test")
    print("Registered")

    ok, msg = install_skill("test_skill")
    print(f"Install: {ok}, {msg}")

    print("Skills:", [(s.skill_name, s.version, s.status) for s in list_skills()])

    ok, msg = uninstall_skill("test_skill")
    print(f"Uninstall: {ok}, {msg}")