"""Knowledge Graph — Structured fact storage for reasoning and synthesis.

Stores facts as (subject, predicate, object) triples with provenance.
Enables: "What does user like?", "What are user's skills?", "Connections between facts"
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

from ultron.core.paths import get_config_dir

DB_PATH = get_config_dir() / "memory_kg.db"
_lock = threading.Lock()

# Common predicates for user modeling
PREDICATES = {
    "likes", "dislikes", "prefers", "avoids",
    "knows", "doesnt_know", "wants_to_learn",
    "lives_in", "works_at", "studies_at",
    "has_skill", "uses_tool", "uses_app",
    "has_allergy", "takes_medication", "has_condition",
    "birthday", "anniversary", "important_date",
    "contact_of", "related_to", "colleague_of",
    "owns", "wants", "plans_to",
    "believes", "doubts", "disagrees_with",
    "corrected", "emphasized", "repeated",
}

# Entity types
ENTITY_TYPES = {"person", "place", "organization", "skill", "tool", "app", "date", "preference", "fact", "goal"}


def _get_db() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH, timeout=30)
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript("""
        CREATE TABLE IF NOT EXISTS entities (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            type TEXT NOT NULL,           -- person, place, skill, preference, fact, goal, etc.
            canonical_name TEXT,          -- normalized form for deduplication
            metadata TEXT,                -- JSON
            created_ts REAL NOT NULL,
            updated_ts REAL NOT NULL,
            confidence REAL DEFAULT 1.0   -- 0-1
        );
        CREATE UNIQUE INDEX IF NOT EXISTS idx_entities_canonical ON entities(canonical_name, type);
        CREATE INDEX IF NOT EXISTS idx_entities_type ON entities(type);

        CREATE TABLE IF NOT EXISTS triples (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            subject_id INTEGER NOT NULL,
            predicate TEXT NOT NULL,
            object_id INTEGER NOT NULL,
            provenance TEXT,              -- 'user_stated' | 'inferred' | 'extracted' | 'corrected'
            source_text TEXT,             -- original text this came from
            confidence REAL DEFAULT 1.0,
            created_ts REAL NOT NULL,
            updated_ts REAL NOT NULL,
            expires_ts REAL,              -- optional TTL for temporal facts
            FOREIGN KEY(subject_id) REFERENCES entities(id),
            FOREIGN KEY(object_id) REFERENCES entities(id)
        );
        CREATE INDEX IF NOT EXISTS idx_triples_subject ON triples(subject_id);
        CREATE INDEX IF NOT EXISTS idx_triples_predicate ON triples(predicate);
        CREATE INDEX IF NOT EXISTS idx_triples_object ON triples(object_id);
        CREATE INDEX IF NOT EXISTS idx_triples_provenance ON triples(provenance);

        CREATE TABLE IF NOT EXISTS observations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            entity_id INTEGER NOT NULL,
            observation TEXT NOT NULL,    -- free-text observation about entity
            source TEXT,                  -- where this came from
            ts REAL NOT NULL,
            FOREIGN KEY(entity_id) REFERENCES entities(id)
        );
        CREATE INDEX IF NOT EXISTS idx_observations_entity ON observations(entity_id);
    """)
    return con


def _canonicalize(name: str, etype: str) -> str:
    """Normalize entity name for deduplication."""
    name = name.strip().lower()
    # Remove common prefixes
    name = re.sub(r"^(the|a|an|my|your|our)\s+", "", name)
    # Collapse whitespace
    name = re.sub(r"\s+", " ", name)
    return f"{etype}:{name}"


def _get_or_create_entity(name: str, etype: str, metadata: dict | None = None, confidence: float = 1.0) -> int:
    canon = _canonicalize(name, etype)
    with _lock, _get_db() as con:
        row = con.execute("SELECT id FROM entities WHERE canonical_name = ? AND type = ?", (canon, etype)).fetchone()
        if row:
            con.execute(
                "UPDATE entities SET confidence = MAX(confidence, ?), updated_ts = ?, metadata = ? WHERE id = ?",
                (confidence, time.time(), json.dumps(metadata or {}), row[0]),
            )
            return row[0]
        cur = con.execute(
            "INSERT INTO entities (name, type, canonical_name, metadata, created_ts, updated_ts, confidence) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (name.strip(), etype, canon, json.dumps(metadata or {}), time.time(), time.time(), confidence),
        )
        return cur.lastrowid


def add_fact(
    subject: str,
    predicate: str,
    object_: str,
    subject_type: str = "fact",
    object_type: str = "fact",
    provenance: str = "user_stated",
    source_text: str = "",
    confidence: float = 1.0,
    expires_ts: float | None = None,
) -> int | None:
    """Add a triple to the knowledge graph."""
    if predicate not in PREDICATES:
        # Allow custom predicates but log
        pass

    subj_id = _get_or_create_entity(subject, subject_type, confidence=confidence)
    obj_id = _get_or_create_entity(object_, object_type, confidence=confidence)

    with _lock, _get_db() as con:
        # Check for duplicate
        existing = con.execute(
            "SELECT id, confidence FROM triples WHERE subject_id = ? AND predicate = ? AND object_id = ?",
            (subj_id, predicate, obj_id),
        ).fetchone()
        if existing:
            # Update confidence if higher
            if confidence > existing[1]:
                con.execute(
                    "UPDATE triples SET confidence = ?, updated_ts = ?, provenance = ? WHERE id = ?",
                    (confidence, time.time(), provenance, existing[0]),
                )
            return existing[0]

        cur = con.execute(
            """
            INSERT INTO triples (subject_id, predicate, object_id, provenance, source_text, confidence, created_ts, updated_ts, expires_ts)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (subj_id, predicate, obj_id, provenance, source_text, confidence, time.time(), time.time(), expires_ts),
        )
        return cur.lastrowid


def query_triples(
    subject: str | None = None,
    predicate: str | None = None,
    object_: str | None = None,
    subject_type: str | None = None,
    object_type: str | None = None,
    min_confidence: float = 0.0,
    limit: int = 100,
) -> list[dict[str, Any]]:
    """Query triples with flexible patterns."""
    conditions = ["t.confidence >= ?"]
    params = [min_confidence]

    if subject:
        conditions.append("e1.canonical_name LIKE ?")
        params.append(f"%{_canonicalize(subject, subject_type or 'fact').split(':', 1)[1]}%")
    if predicate:
        conditions.append("t.predicate = ?")
        params.append(predicate)
    if object_:
        conditions.append("e2.canonical_name LIKE ?")
        params.append(f"%{_canonicalize(object_, object_type or 'fact').split(':', 1)[1]}%")
    if subject_type:
        conditions.append("e1.type = ?")
        params.append(subject_type)
    if object_type:
        conditions.append("e2.type = ?")
        params.append(object_type)

    # Exclude expired
    conditions.append("(t.expires_ts IS NULL OR t.expires_ts > ?)")
    params.append(time.time())

    where = " AND ".join(conditions)
    params.append(limit)

    sql = f"""
        SELECT t.id, e1.name, e1.type, t.predicate, e2.name, e2.type, t.provenance, t.source_text, t.confidence, t.created_ts
        FROM triples t
        JOIN entities e1 ON t.subject_id = e1.id
        JOIN entities e2 ON t.object_id = e2.id
        WHERE {where}
        ORDER BY t.confidence DESC, t.created_ts DESC
        LIMIT ?
    """

    with _get_db() as con:
        rows = con.execute(sql, params).fetchall()

    return [
        {
            "id": r[0],
            "subject": r[1],
            "subject_type": r[2],
            "predicate": r[3],
            "object": r[4],
            "object_type": r[5],
            "provenance": r[6],
            "source_text": r[7],
            "confidence": r[8],
            "created_ts": r[9],
        }
        for r in rows
    ]


def get_entity_facts(entity_name: str, entity_type: str | None = None, limit: int = 50) -> dict[str, list[dict]]:
    """Get all facts about an entity (both as subject and object)."""
    canon = _canonicalize(entity_name, entity_type or "fact").split(":", 1)[1]

    with _get_db() as con:
        # As subject
        subj_rows = con.execute(
            """
            SELECT t.predicate, e2.name, e2.type, t.confidence, t.provenance, t.source_text
            FROM triples t
            JOIN entities e1 ON t.subject_id = e1.id
            JOIN entities e2 ON t.object_id = e2.id
            WHERE e1.canonical_name LIKE ? AND (t.expires_ts IS NULL OR t.expires_ts > ?)
            ORDER BY t.confidence DESC LIMIT ?
            """,
            (f"%{canon}%", time.time(), limit),
        ).fetchall()

        # As object
        obj_rows = con.execute(
            """
            SELECT e1.name, e1.type, t.predicate, t.confidence, t.provenance, t.source_text
            FROM triples t
            JOIN entities e1 ON t.subject_id = e1.id
            JOIN entities e2 ON t.object_id = e2.id
            WHERE e2.canonical_name LIKE ? AND (t.expires_ts IS NULL OR t.expires_ts > ?)
            ORDER BY t.confidence DESC LIMIT ?
            """,
            (f"%{canon}%", time.time(), limit),
        ).fetchall()

    return {
        "as_subject": [
            {"predicate": r[0], "object": r[1], "object_type": r[2], "confidence": r[3], "provenance": r[4], "source": r[5]}
            for r in subj_rows
        ],
        "as_object": [
            {"subject": r[0], "subject_type": r[1], "predicate": r[2], "confidence": r[3], "provenance": r[4], "source": r[5]}
            for r in obj_rows
        ],
    }


def extract_facts_from_text(text: str, source: str = "conversation") -> list[dict]:
    """Simple pattern-based fact extraction from text. Returns list of extracted facts."""
    facts = []

    # Pattern: "I like X", "I don't like X", "I prefer X", "I hate X"
    like_patterns = [
        (r"\b(i|i'm|i am)\s+(like|love|enjoy|prefer)\s+([^.!?]+)", "likes"),
        (r"\b(i|i'm|i am)\s+(don'?t|do not)\s+(like|love|enjoy|prefer)\s+([^.!?]+)", "dislikes"),
        (r"\b(i|i'm|i am)\s+(hate|dislike|avoid|can'?t stand)\s+([^.!?]+)", "dislikes"),
        (r"\b(i|i'm|i am)\s+prefer\s+([^.!?]+)\s+over\s+([^.!?]+)", "prefers"),
    ]

    for pattern, pred in like_patterns:
        for match in re.finditer(pattern, text, re.I):
            groups = match.groups()
            if pred == "prefers" and len(groups) >= 3:
                facts.append({
                    "subject": "user",
                    "predicate": "prefers",
                    "object": groups[2].strip(),
                    "object_type": "preference",
                    "provenance": "extracted",
                    "source_text": match.group(0),
                    "confidence": 0.8,
                })
            elif len(groups) >= 3:
                facts.append({
                    "subject": "user",
                    "predicate": pred,
                    "object": groups[-1].strip(),
                    "object_type": "preference",
                    "provenance": "extracted",
                    "source_text": match.group(0),
                    "confidence": 0.8,
                })

    # Pattern: "I live in X", "I work at X", "My birthday is X"
    location_patterns = [
        (r"\b(i|i'm|i am)\s+(live|stay)\s+in\s+([^.!?]+)", "lives_in", "place"),
        (r"\b(i|i'm|i am)\s+work\s+(at|for)\s+([^.!?]+)", "works_at", "organization"),
        (r"\bmy\s+birthday\s+(is|on)\s+([^.!?]+)", "birthday", "date"),
    ]

    for pattern, pred, otype in location_patterns:
        for match in re.finditer(pattern, text, re.I):
            groups = match.groups()
            facts.append({
                "subject": "user",
                "predicate": pred,
                "object": groups[-1].strip(),
                "object_type": otype,
                "provenance": "extracted",
                "source_text": match.group(0),
                "confidence": 0.9,
            })

    # Pattern: "I know X", "I don't know X", "I want to learn X"
    skill_patterns = [
        (r"\b(i|i'm|i am)\s+(know|understand)\s+([^.!?]+)", "knows", "skill"),
        (r"\b(i|i'm|i am)\s+don'?t\s+know\s+([^.!?]+)", "doesnt_know", "skill"),
        (r"\b(i|i'm|i am)\s+want\s+to\s+(learn|study)\s+([^.!?]+)", "wants_to_learn", "skill"),
    ]

    for pattern, pred, otype in skill_patterns:
        for match in re.finditer(pattern, text, re.I):
            groups = match.groups()
            facts.append({
                "subject": "user",
                "predicate": pred,
                "object": groups[-1].strip(),
                "object_type": otype,
                "provenance": "extracted",
                "source_text": match.group(0),
                "confidence": 0.85,
            })

    return facts


def ingest_conversation(user_text: str, ultron_text: str, conversation_id: str = "") -> int:
    """Extract and store facts from a conversation turn."""
    facts = extract_facts_from_text(user_text)
    count = 0
    for fact in facts:
        fact["metadata"] = {"conversation_id": conversation_id, "source": "conversation"}
        if add_fact(**fact):
            count += 1
    return count


def get_user_profile() -> dict[str, Any]:
    """Assemble a structured user profile from the knowledge graph."""
    facts = get_entity_facts("user", "person", limit=200)

    profile = {
        "preferences": {"likes": [], "dislikes": [], "prefers": []},
        "locations": {"lives_in": [], "works_at": []},
        "skills": {"knows": [], "doesnt_know": [], "wants_to_learn": []},
        "dates": {"birthday": [], "anniversary": []},
        "contacts": [],
        "beliefs": [],
        "goals": [],
    }

    for fact in facts["as_subject"]:
        pred = fact["predicate"]
        obj = fact["object"]
        conf = fact["confidence"]

        if pred in ("likes", "dislikes", "prefers"):
            profile["preferences"][pred].append({"value": obj, "confidence": conf})
        elif pred in ("lives_in", "works_at"):
            profile["locations"][pred].append({"value": obj, "confidence": conf})
        elif pred in ("knows", "doesnt_know", "wants_to_learn"):
            profile["skills"][pred].append({"value": obj, "confidence": conf})
        elif pred in ("birthday", "anniversary", "important_date"):
            profile["dates"][pred].append({"value": obj, "confidence": conf})
        elif pred in ("contact_of", "related_to", "colleague_of"):
            profile["contacts"].append({"relation": pred, "person": obj, "confidence": conf})
        elif pred in ("believes", "doubts", "disagrees_with"):
            profile["beliefs"].append({"stance": pred, "topic": obj, "confidence": conf})
        elif pred in ("wants", "plans_to", "owns"):
            profile["goals"].append({"type": pred, "target": obj, "confidence": conf})

    return profile


def stats() -> dict[str, Any]:
    with _get_db() as con:
        entities = con.execute("SELECT COUNT(*) FROM entities").fetchone()[0]
        triples = con.execute("COUNT(*) FROM triples").fetchone()[0] if False else 0
        triples = con.execute("SELECT COUNT(*) FROM triples").fetchone()[0]
        by_type = dict(con.execute("SELECT type, COUNT(*) FROM entities GROUP BY type").fetchall())
        by_pred = dict(con.execute("SELECT predicate, COUNT(*) FROM triples GROUP BY predicate").fetchall())
    return {
        "entities": entities,
        "triples": triples,
        "entity_types": by_type,
        "predicates": by_pred,
    }


if __name__ == "__main__":
    # Self-test
    add_fact("user", "likes", "coffee", "person", "preference", confidence=0.9)
    add_fact("user", "dislikes", "spam emails", "person", "preference", confidence=0.95)
    add_fact("user", "lives_in", "Hyderabad", "person", "place", confidence=0.9)
    add_fact("user", "knows", "Python", "person", "skill", confidence=0.8)
    add_fact("user", "wants_to_learn", "Rust", "person", "skill", confidence=0.85)

    print("User profile:", json.dumps(get_user_profile(), indent=2))
    print("\nAll triples:", json.dumps(query_triples(subject="user"), indent=2))
    print("\nStats:", stats())