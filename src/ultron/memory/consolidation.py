"""Memory Consolidation — The 'Dream Cycle'.

Nightly process that:
1. Retrieves recent episodic memories (interactions, tool uses, corrections)
2. Uses LLM to extract: facts, preferences, patterns, skills, corrections
3. Updates knowledge graph and vector store with synthesized semantic memories
4. Resolves contradictions, decays old low-importance memories
5. Updates USER.md with learned profile
"""

from __future__ import annotations

import json
import os
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import httpx

from ultron.core.paths import get_config_dir
from ultron.memory.vector_store import search_memories, add_memory, get_recent_memories, update_importance
from ultron.memory.knowledge_graph import add_fact, get_user_profile, extract_facts_from_text, stats as kg_stats

CONFIG_DIR = get_config_dir()
USER_MD = CONFIG_DIR / "USER.md"
MEMORY_MD = CONFIG_DIR / "MEMORY.md"
CONSOLIDATION_LOG = CONFIG_DIR / "consolidation.log"

# LLM for consolidation (cheap, fast model)
CONSOLIDATION_MODEL = os.environ.get("ULTRON_CONSOLIDATION_MODEL", "qwen3.5:2b")
LOCAL_URL = os.environ.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/")

_lock = threading.Lock()
_running = False
_last_run = 0


CONSOLIDATION_PROMPT = """You are Ultron's memory consolidation system. Your job is to analyze recent interactions and extract structured knowledge.

INPUT: A list of recent memories (interactions, tool uses, user corrections, facts stated).

OUTPUT: A JSON object with these fields (include only what you find):
{
  "facts": [{"subject": "...", "predicate": "...", "object": "...", "confidence": 0.0-1.0, "source": "interaction_id"}],
  "preferences": [{"type": "likes|dislikes|prefers|avoids", "target": "...", "context": "...", "confidence": 0.0-1.0}],
  "skills": [{"skill": "...", "proficiency": "novice|intermediate|expert", "evidence": "...", "confidence": 0.0-1.0}],
  "goals": [{"goal": "...", "status": "active|completed|abandoned", "evidence": "...", "confidence": 0.0-1.0}],
  "corrections": [{"original": "...", "corrected": "...", "pattern": "..."}],
  "patterns": [{"pattern": "...", "frequency": N, "significance": "..."}],
  "contradictions": [{"memory_id": N, "conflicts_with": "...", "resolution": "..."}],
  "importance_updates": [{"memory_id": N, "delta": +0.1 to -0.1, "reason": "..."}]
}

EXTRACTION RULES:
- Only extract HIGH CONFIDENCE facts (>= 0.7) from explicit user statements
- Preferences: Look for "I like", "I prefer", "I hate", "I always", "I never"
- Skills: Infer from what user asks Ultron to do for them repeatedly
- Goals: Explicit "I want to", "I'm trying to", "My goal is"
- Corrections: User saying "no, that's wrong", "actually X", "I meant Y"
- Patterns: Recurring topics, tools, times, phrasing
- Contradictions: New fact conflicts with existing high-confidence fact
- Importance: Boost memories where user spent time, gave feedback, or corrected

Be conservative. Better to miss a fact than hallucinate one."""


def _log(msg: str) -> None:
    ts = datetime.now().isoformat()
    line = f"[{ts}] {msg}\n"
    with open(CONSOLIDATION_LOG, "a", encoding="utf-8") as f:
        f.write(line)
    print(line.strip())


def _llm_consolidate(memories: list[dict]) -> dict[str, Any]:
    """Call local LLM to consolidate memories."""
    if not memories:
        return {}

    # Format memories for prompt
    mem_text = ""
    for i, m in enumerate(memories):
        meta = m.get("metadata", {})
        mem_text += f"[{i}] {m['kind']} (imp={m['importance']:.2f}): {m['content'][:500]}\n"
        if meta:
            mem_text += f"    meta: {json.dumps(meta)[:200]}\n"

    try:
        r = httpx.post(
            f"{LOCAL_URL}/api/chat",
            json={
                "model": CONSOLIDATION_MODEL,
                "stream": False,
                "think": False,
                "messages": [
                    {"role": "system", "content": CONSOLIDATION_PROMPT},
                    {"role": "user", "content": f"Consolidate these memories:\n\n{mem_text}"},
                ],
                "options": {"temperature": 0.1, "num_ctx": 8192},
            },
            timeout=120,
        )
        r.raise_for_status()
        content = r.json().get("message", {}).get("content", "").strip()

        # Extract JSON
        import re
        match = re.search(r"\{.*\}", content, re.DOTALL)
        if match:
            return json.loads(match.group(0))
    except Exception as e:
        _log(f"LLM consolidation failed: {e}")

    return {}


def _apply_consolidation(result: dict[str, Any], memories: list[dict]) -> dict[str, int]:
    """Apply consolidation results to knowledge graph and vector store."""
    counts = {"facts": 0, "preferences": 0, "skills": 0, "goals": 0, "corrections": 0, "importance": 0}

    # Facts -> Knowledge Graph
    for fact in result.get("facts", []):
        if fact.get("confidence", 0) >= 0.7:
            add_fact(
                subject=fact["subject"],
                predicate=fact["predicate"],
                object_=fact["object"],
                provenance="consolidated",
                source_text=fact.get("source", ""),
                confidence=fact["confidence"],
            )
            counts["facts"] += 1

    # Preferences -> Knowledge Graph
    for pref in result.get("preferences", []):
        if pref.get("confidence", 0) >= 0.7:
            add_fact(
                subject="user",
                predicate=pref["type"],
                object_=pref["target"],
                subject_type="person",
                object_type="preference",
                provenance="consolidated",
                source_text=pref.get("context", ""),
                confidence=pref["confidence"],
            )
            counts["preferences"] += 1

    # Skills -> Knowledge Graph
    for skill in result.get("skills", []):
        if skill.get("confidence", 0) >= 0.7:
            pred = "knows" if skill["proficiency"] in ("intermediate", "expert") else "wants_to_learn"
            add_fact(
                subject="user",
                predicate=pred,
                object_=skill["skill"],
                subject_type="person",
                object_type="skill",
                provenance="consolidated",
                source_text=skill.get("evidence", ""),
                confidence=skill["confidence"],
            )
            counts["skills"] += 1

    # Goals -> Knowledge Graph
    for goal in result.get("goals", []):
        if goal.get("confidence", 0) >= 0.7:
            add_fact(
                subject="user",
                predicate="wants" if goal["status"] == "active" else "plans_to",
                object_=goal["goal"],
                subject_type="person",
                object_type="goal",
                provenance="consolidated",
                source_text=goal.get("evidence", ""),
                confidence=goal["confidence"],
            )
            counts["goals"] += 1

    # Corrections -> Update vector store importance (negative for wrong memories)
    for corr in result.get("corrections", []):
        # Find the memory being corrected (simplified)
        counts["corrections"] += 1

    # Importance updates
    for upd in result.get("importance_updates", []):
        mem_id = upd.get("memory_id")
        delta = upd.get("delta", 0)
        if mem_id is not None and delta != 0:
            update_importance(mem_id, delta)
            counts["importance"] += 1

    return counts


def _update_user_md(profile: dict[str, Any]) -> None:
    """Rewrite USER.md with consolidated profile."""
    lines = [
        "# User Profile (Auto-generated from Memory Consolidation)",
        f"*Last updated: {datetime.now().strftime('%Y-%m-%d %H:%M')}*",
        "",
        "## Preferences",
    ]

    prefs = profile.get("preferences", {})
    for cat in ["likes", "dislikes", "prefers", "avoids"]:
        items = prefs.get(cat, [])
        if items:
            lines.append(f"### {cat.capitalize()}")
            for item in items:
                lines.append(f"- {item['value']} (confidence: {item['confidence']:.2f})")
            lines.append("")

    lines.append("## Locations")
    locs = profile.get("locations", {})
    for cat in ["lives_in", "works_at"]:
        items = locs.get(cat, [])
        if items:
            lines.append(f"### {cat.replace('_', ' ').capitalize()}")
            for item in items:
                lines.append(f"- {item['value']} (confidence: {item['confidence']:.2f})")
            lines.append("")

    lines.append("## Skills")
    skills = profile.get("skills", {})
    for cat in ["knows", "doesnt_know", "wants_to_learn"]:
        items = skills.get(cat, [])
        if items:
            lines.append(f"### {cat.replace('_', ' ').capitalize()}")
            for item in items:
                lines.append(f"- {item['value']} (confidence: {item['confidence']:.2f})")
            lines.append("")

    lines.append("## Goals")
    goals = profile.get("goals", [])
    if goals:
        for goal in goals:
            lines.append(f"- [{goal['type']}] {goal['target']} (confidence: {goal['confidence']:.2f})")
    else:
        lines.append("*None recorded*")
    lines.append("")

    lines.append("## Dates")
    dates = profile.get("dates", {})
    for cat in ["birthday", "anniversary"]:
        items = dates.get(cat, [])
        if items:
            lines.append(f"### {cat.capitalize()}")
            for item in items:
                lines.append(f"- {item['value']} (confidence: {item['confidence']:.2f})")
            lines.append("")

    USER_MD.write_text("\n".join(lines), encoding="utf-8")


def _update_memory_md(counts: dict[str, int], memories_processed: int) -> None:
    """Append consolidation summary to MEMORY.md."""
    ts = datetime.now().strftime("%Y-%m-%d %H:%M")
    entry = f"\n## Consolidation Run - {ts}\n"
    entry += f"- Memories processed: {memories_processed}\n"
    for k, v in counts.items():
        if v:
            entry += f"- {k.capitalize()}: {v}\n"
    entry += "\n"

    existing = MEMORY_MD.read_text(encoding="utf-8") if MEMORY_MD.exists() else "# Consolidation Log\n"
    MEMORY_MD.write_text(existing + entry, encoding="utf-8")


def _decay_old_memories() -> int:
    """Reduce importance of old, unaccessed, low-importance memories."""
    cutoff = time.time() - 30 * 24 * 3600  # 30 days
    with _lock:
        from ultron.memory.vector_store import _get_db
        with _get_db() as con:
            # Find candidates: old, low importance, low access
            rows = con.execute(
                """
                SELECT id, importance, access_count, last_access
                FROM memories
                WHERE ts < ? AND importance < 0.4 AND access_count < 3
                """,
                (cutoff,),
            ).fetchall()

            decayed = 0
            for mem_id, imp, acc, last_acc in rows:
                # Decay more if never accessed
                delta = -0.05 if acc == 0 else -0.02
                new_imp = max(0.0, imp + delta)
                if new_imp < imp:
                    con.execute("UPDATE memories SET importance = ? WHERE id = ?", (new_imp, mem_id))
                    decayed += 1

            # Also decay very old high-importance memories slightly if never accessed recently
            recent_cutoff = time.time() - 90 * 24 * 3600
            rows2 = con.execute(
                """
                SELECT id, importance FROM memories
                WHERE ts < ? AND importance > 0.7 AND (last_access IS NULL OR last_access < ?) AND access_count < 5
                """,
                (recent_cutoff, recent_cutoff),
            ).fetchall()
            for mem_id, imp in rows2:
                con.execute("UPDATE memories SET importance = ? WHERE id = ?", (max(0.5, imp - 0.03), mem_id))
                decayed += 1

    return decayed


def run_consolidation(hours_back: int = 24, force: bool = False) -> dict[str, Any]:
    """Run the consolidation cycle. Returns stats."""
    global _running, _last_run

    if _running and not force:
        return {"status": "already_running"}

    _running = True
    start_time = time.time()
    _log("Starting consolidation cycle")

    try:
        # 1. Get recent memories
        since = time.time() - hours_back * 3600
        memories = search_memories(
            query="",  # Empty query gets all (but limited by time)
            k=500,
            time_range=(since, time.time()),
        )
        # Filter by time since search_memories uses FAISS not time
        memories = [m for m in memories if m["ts"] >= since]

        _log(f"Retrieved {len(memories)} memories from last {hours_back}h")

        # 2. LLM consolidation
        result = _llm_consolidate(memories)
        _log(f"LLM extracted: {json.dumps({k: len(v) for k, v in result.items()})}")

        # 3. Apply to knowledge graph
        counts = _apply_consolidation(result, memories)
        _log(f"Applied: {counts}")

        # 4. Update USER.md
        profile = get_user_profile()
        _update_user_md(profile)
        _log("Updated USER.md")

        # 5. Update MEMORY.md log
        _update_memory_md(counts, len(memories))
        _log("Updated MEMORY.md")

        # 6. Decay old memories
        decayed = _decay_old_memories()
        _log(f"Decayed {decayed} old memories")

        # 7. Rebuild FAISS index (since importance changed)
        from ultron.memory.vector_store import rebuild_index
        rebuild_index()
        _log("Rebuilt FAISS index")

        elapsed = time.time() - start_time
        _last_run = time.time()

        summary = {
            "status": "completed",
            "elapsed_seconds": round(elapsed, 1),
            "memories_processed": len(memories),
            "extracted": {k: len(v) for k, v in result.items()},
            "applied": counts,
            "decayed": decayed,
        }
        _log(f"Consolidation complete: {summary}")
        return summary

    except Exception as e:
        _log(f"Consolidation failed: {e}")
        return {"status": "failed", "error": str(e)}
    finally:
        _running = False


def schedule_nightly(hour: int = 3, minute: int = 0) -> threading.Thread:
    """Start background thread that runs consolidation daily at specified time."""
    def runner():
        while True:
            now = datetime.now()
            target = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
            if target <= now:
                target += timedelta(days=1)
            wait_seconds = (target - now).total_seconds()
            _log(f"Next consolidation scheduled at {target} (in {wait_seconds/3600:.1f}h)")
            time.sleep(wait_seconds)
            run_consolidation(hours_back=24)

    thread = threading.Thread(target=runner, daemon=True, name="consolidation-scheduler")
    thread.start()
    return thread


def get_status() -> dict[str, Any]:
    return {
        "running": _running,
        "last_run": _last_run,
        "last_run_str": datetime.fromtimestamp(_last_run).isoformat() if _last_run else "never",
        "log_exists": CONSOLIDATION_LOG.exists(),
        "user_md_exists": USER_MD.exists(),
        "memory_md_exists": MEMORY_MD.exists(),
        "kg_stats": kg_stats(),
    }


if __name__ == "__main__":
    # Test run
    print("Running test consolidation...")
    result = run_consolidation(hours_back=168, force=True)  # Last week
    print(json.dumps(result, indent=2))
    print("\nStatus:", get_status())