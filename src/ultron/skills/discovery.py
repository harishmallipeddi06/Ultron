"""Skill Discovery — Pattern Mining from History.

Detects recurring patterns in user requests and Ultron's actions.
Proposes new skills: "I noticed you often ask me to X. Shall I make this a one-command skill?"
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import threading
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ultron.core.paths import get_config_dir
from ultron.memory.vector_store import search_memories, get_recent_memories

CONFIG_DIR = get_config_dir()
SKILLS_DB = CONFIG_DIR / "skills.db"

_lock = threading.Lock()


@dataclass
class SkillPattern:
    pattern: str              # Human-readable pattern description
    trigger_phrases: list[str]  # Phrases that trigger this pattern
    action_sequence: list[dict]  # Sequence of tool calls
    frequency: int            # How many times observed
    avg_duration: float       # Average time to complete
    success_rate: float       # 0-1
    last_seen: float
    confidence: float         # 0-1, how confident we are this is a real pattern
    proposed_skill_name: str  # Suggested name for the skill


def _get_db() -> sqlite3.Connection:
    SKILLS_DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(SKILLS_DB, timeout=30)
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript("""
        CREATE TABLE IF NOT EXISTS skill_patterns (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pattern TEXT NOT NULL,
            trigger_phrases TEXT NOT NULL,      -- JSON array
            action_sequence TEXT NOT NULL,      -- JSON array of tool calls
            frequency INTEGER DEFAULT 1,
            avg_duration REAL DEFAULT 0,
            success_rate REAL DEFAULT 1.0,
            last_seen REAL NOT NULL,
            confidence REAL DEFAULT 0.5,
            proposed_skill_name TEXT,
            status TEXT DEFAULT 'discovered',   -- discovered, proposed, accepted, rejected, implemented
            created_ts REAL NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_sp_status ON skill_patterns(status);
        CREATE INDEX IF NOT EXISTS idx_sp_freq ON skill_patterns(frequency);

        CREATE TABLE IF NOT EXISTS skill_proposals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            pattern_id INTEGER NOT NULL,
            skill_name TEXT NOT NULL,
            skill_spec TEXT NOT NULL,           -- JSON: full skill specification
            user_feedback TEXT,                 -- accepted, rejected, modified
            proposed_ts REAL NOT NULL,
            decided_ts REAL,
            FOREIGN KEY(pattern_id) REFERENCES skill_patterns(id)
        );
    """)
    return con


def _extract_tool_sequence(memories: list[dict]) -> list[dict]:
    """Extract tool call sequences from memories."""
    sequences = []
    current_seq = []

    for mem in memories:
        meta = mem.get("metadata", {})
        tools = meta.get("tools_used", [])
        if tools:
            current_seq.extend([{"tool": t, "ts": mem["ts"]} for t in tools])
        elif current_seq:
            # End of sequence
            if len(current_seq) >= 2:  # At least 2 tool calls
                sequences.append(current_seq)
            current_seq = []

    if current_seq and len(current_seq) >= 2:
        sequences.append(current_seq)

    return sequences


def _cluster_sequences(sequences: list[list[dict]], min_cluster_size: int = 3) -> list[list[list[dict]]]:
    """Cluster similar tool sequences together."""
    # Simple clustering by tool name sequence
    seq_signatures = {}
    for seq in sequences:
        sig = "->".join(s["tool"] for s in seq)
        if sig not in seq_signatures:
            seq_signatures[sig] = []
        seq_signatures[sig].append(seq)

    # Filter by frequency
    clusters = [seqs for seqs in seq_signatures.values() if len(seqs) >= min_cluster_size]
    clusters.sort(key=len, reverse=True)
    return clusters


def _extract_trigger_phrases(memories: list[dict], sequence: list[dict]) -> list[str]:
    """Find user phrases that preceded this tool sequence."""
    phrases = []
    seq_start = sequence[0]["ts"] if sequence else 0

    for mem in memories:
        if mem["kind"] == "interaction" and mem["ts"] < seq_start:
            # Look for user message before this sequence
            content = mem["content"]
            # Extract first sentence or up to 100 chars
            phrase = content[:100].split(".")[0].strip()
            if phrase and len(phrase) > 10:
                phrases.append(phrase)

    # Return most common phrases
    counter = Counter(phrases)
    return [p for p, _ in counter.most_common(5)]


def discover_patterns(hours_back: int = 168, min_frequency: int = 3) -> list[SkillPattern]:
    """Discover recurring patterns from recent memories."""
    since = time.time() - hours_back * 3600
    memories = get_recent_memories(limit=500)
    memories = [m for m in memories if m["ts"] >= since]

    # Extract tool sequences
    sequences = _extract_tool_sequence(memories)
    if not sequences:
        return []

    # Cluster similar sequences
    clusters = _cluster_sequences(sequences, min_cluster_size=min_frequency)

    patterns = []
    for cluster in clusters:
        # Analyze cluster
        freq = len(cluster)
        avg_duration = sum(s[-1]["ts"] - s[0]["ts"] for s in cluster) / freq

        # Check success rate from action log
        from ultron.server.ultron_safety import recent_actions
        actions = recent_actions(200)
        # Simplified: assume success if no error in recent actions for these tools
        tools_in_seq = set(s["tool"] for s in cluster[0])
        relevant_actions = [a for a in actions if a["tool"] in tools_in_seq]
        success_rate = 1.0
        if relevant_actions:
            errors = sum(1 for a in relevant_actions if "error" in a["result"].lower() or "failed" in a["result"].lower())
            success_rate = 1.0 - (errors / len(relevant_actions))

        # Generate pattern description
        tool_names = [s["tool"] for s in cluster[0]]
        pattern_desc = f"User asks for X → {', '.join(tool_names)}"

        # Get trigger phrases
        triggers = _extract_trigger_phrases(memories, cluster[0])

        # Propose skill name
        skill_name = "_".join(t.split("_")[-1] for t in tool_names[:3]).lower()
        skill_name = re.sub(r"[^a-z0-9_]", "", skill_name)[:40]

        pattern = SkillPattern(
            pattern=pattern_desc,
            trigger_phrases=triggers,
            action_sequence=cluster[0],
            frequency=freq,
            avg_duration=avg_duration,
            success_rate=success_rate,
            last_seen=max(s[-1]["ts"] for s in cluster),
            confidence=min(0.9, 0.5 + freq * 0.1),
            proposed_skill_name=skill_name,
        )
        patterns.append(pattern)

    return patterns


def save_patterns(patterns: list[SkillPattern]) -> int:
    """Save discovered patterns to database."""
    saved = 0
    with _lock, _get_db() as con:
        for p in patterns:
            # Check if similar pattern exists
            existing = con.execute(
                "SELECT id, frequency FROM skill_patterns WHERE proposed_skill_name = ?",
                (p.proposed_skill_name,),
            ).fetchone()

            if existing:
                # Update frequency and last_seen
                con.execute(
                    "UPDATE skill_patterns SET frequency = frequency + ?, last_seen = ?, confidence = ? WHERE id = ?",
                    (p.frequency, p.last_seen, p.confidence, existing[0]),
                )
            else:
                con.execute(
                    """INSERT INTO skill_patterns
                       (pattern, trigger_phrases, action_sequence, frequency, avg_duration, success_rate, last_seen, confidence, proposed_skill_name, created_ts)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        p.pattern,
                        json.dumps(p.trigger_phrases),
                        json.dumps(p.action_sequence),
                        p.frequency,
                        p.avg_duration,
                        p.success_rate,
                        p.last_seen,
                        p.confidence,
                        p.proposed_skill_name,
                        time.time(),
                    ),
                )
                saved += 1
    return saved


def get_pending_proposals(min_confidence: float = 0.7, min_frequency: int = 3) -> list[SkillPattern]:
    """Get patterns ready to be proposed as skills."""
    with _get_db() as con:
        rows = con.execute(
            """SELECT id, pattern, trigger_phrases, action_sequence, frequency, avg_duration, success_rate, last_seen, confidence, proposed_skill_name, status
               FROM skill_patterns
               WHERE status = 'discovered' AND confidence >= ? AND frequency >= ?
               ORDER BY confidence DESC, frequency DESC""",
            (min_confidence, min_frequency),
        ).fetchall()

    patterns = []
    for row in rows:
        patterns.append(SkillPattern(
            pattern=row[1],
            trigger_phrases=json.loads(row[2]),
            action_sequence=json.loads(row[3]),
            frequency=row[4],
            avg_duration=row[5],
            success_rate=row[6],
            last_seen=row[7],
            confidence=row[8],
            proposed_skill_name=row[9],
        ))
    return patterns


def propose_skill(pattern: SkillPattern, skill_spec: dict[str, Any]) -> int:
    """Create a skill proposal for user approval."""
    with _lock, _get_db() as con:
        # Update pattern status
        con.execute("UPDATE skill_patterns SET status = 'proposed' WHERE proposed_skill_name = ?", (pattern.proposed_skill_name,))

        # Create proposal
        cur = con.execute(
            "INSERT INTO skill_proposals (pattern_id, skill_name, skill_spec, proposed_ts) VALUES (?, ?, ?, ?)",
            (0, pattern.proposed_skill_name, json.dumps(skill_spec), time.time()),
        )
        # Get the pattern_id
        pattern_row = con.execute("SELECT id FROM skill_patterns WHERE proposed_skill_name = ?", (pattern.proposed_skill_name,)).fetchone()
        if pattern_row:
            con.execute("UPDATE skill_proposals SET pattern_id = ? WHERE id = ?", (pattern_row[0], cur.lastrowid))
        return cur.lastrowid


def generate_skill_spec(pattern: SkillPattern) -> dict[str, Any]:
    """Generate a skill specification from a discovered pattern."""
    tools = [s["tool"] for s in pattern.action_sequence]

    # Determine skill type
    if any("email" in t for t in tools):
        category = "communication"
    elif any("browser" in t or "desktop" in t for t in tools):
        category = "automation"
    elif any("search" in t or "weather" in t for t in tools):
        category = "information"
    else:
        category = "utility"

    spec = {
        "name": pattern.proposed_skill_name,
        "description": f"Automates: {pattern.pattern}",
        "category": category,
        "trigger_phrases": pattern.trigger_phrases,
        "tools": tools,
        "parameters": {},  # Would be inferred from action_sequence args
        "workflow": "sequential",  # or parallel, conditional
        "estimated_time_seconds": pattern.avg_duration,
        "requires_approval": any(t in ["send_email", "draft_email", "power", "move_file"] for t in tools),
        "version": "1.0.0",
        "auto_discovered": True,
        "discovered_from_pattern": pattern.pattern,
        "confidence": pattern.confidence,
    }

    return spec


def run_discovery_cycle(hours_back: int = 168) -> dict[str, Any]:
    """Run a full discovery cycle."""
    patterns = discover_patterns(hours_back)
    saved = save_patterns(patterns)
    proposals = get_pending_proposals()

    return {
        "patterns_found": len(patterns),
        "new_patterns_saved": saved,
        "pending_proposals": len(proposals),
        "top_patterns": [
            {
                "name": p.proposed_skill_name,
                "frequency": p.frequency,
                "confidence": p.confidence,
                "triggers": p.trigger_phrases[:3],
            }
            for p in patterns[:5]
        ],
    }


if __name__ == "__main__":
    result = run_discovery_cycle(hours_back=168)
    print(json.dumps(result, indent=2))