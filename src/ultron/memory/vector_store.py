"""Vector Memory Store — Semantic memory with embeddings for retrieval.

Replaces raw JSONL history with queryable semantic memory.
Uses SQLite + FAISS (or sqlite-vec) for local-first, no-cloud embeddings.
"""

from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

import numpy as np

from ultron.core.paths import get_config_dir

# Embedding model: local, fast, good quality
EMBED_MODEL = os.environ.get("ULTRON_EMBED_MODEL", "nomic-embed-text")
LOCAL_URL = os.environ.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
EMBED_DIM = 768  # nomic-embed-text dimension

DB_PATH = get_config_dir() / "memory_vec.db"
INDEX_PATH = get_config_dir() / "memory_faiss.index"

_lock = threading.Lock()
_index = None  # lazy-loaded FAISS index
_dim = EMBED_DIM


def _get_db() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH, timeout=30)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA synchronous=NORMAL")
    con.executescript("""
        CREATE TABLE IF NOT EXISTS memories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts REAL NOT NULL,
            kind TEXT NOT NULL,           -- 'interaction' | 'fact' | 'preference' | 'skill' | 'correction'
            content TEXT NOT NULL,        -- original text
            embedding BLOB,               -- serialized float32 array
            metadata TEXT,                -- JSON: {source, conversation_id, tools_used, outcome, ...}
            importance REAL DEFAULT 0.5,  -- 0-1, boosted by user feedback
            access_count INTEGER DEFAULT 0,
            last_access REAL
        );
        CREATE INDEX IF NOT EXISTS idx_memories_ts ON memories(ts);
        CREATE INDEX IF NOT EXISTS idx_memories_kind ON memories(kind);
        CREATE INDEX IF NOT EXISTS idx_memories_importance ON memories(importance);
    """)
    return con


def _load_index() -> Any:
    global _index
    if _index is not None:
        return _index
    try:
        import faiss
        if INDEX_PATH.exists():
            _index = faiss.read_index(str(INDEX_PATH))
        else:
            _index = faiss.IndexFlatIP(_dim)  # inner product = cosine on normalized
    except Exception:
        _index = None
    return _index


def _save_index() -> None:
    if _index is not None:
        try:
            import faiss
            faiss.write_index(_index, str(INDEX_PATH))
        except Exception:
            pass


def _embed(text: str) -> np.ndarray | None:
    """Get embedding from local Ollama. Returns normalized float32 vector."""
    try:
        import httpx
        r = httpx.post(
            f"{LOCAL_URL}/api/embeddings",
            json={"model": EMBED_MODEL, "prompt": text},
            timeout=30,
        )
        r.raise_for_status()
        vec = np.array(r.json()["embedding"], dtype=np.float32)
        # Normalize for cosine similarity via inner product
        norm = np.linalg.norm(vec)
        if norm > 0:
            vec = vec / norm
        return vec
    except Exception:
        return None


def _embed_batch(texts: list[str]) -> list[np.ndarray | None]:
    """Batch embed for efficiency."""
    try:
        import httpx
        r = httpx.post(
            f"{LOCAL_URL}/api/embed",
            json={"model": EMBED_MODEL, "input": texts},
            timeout=60,
        )
        r.raise_for_status()
        data = r.json()
        vecs = []
        for emb in data.get("embeddings", []):
            vec = np.array(emb, dtype=np.float32)
            norm = np.linalg.norm(vec)
            if norm > 0:
                vec = vec / norm
            vecs.append(vec)
        return vecs
    except Exception:
        return [None] * len(texts)


def add_memory(
    kind: str,
    content: str,
    metadata: dict[str, Any] | None = None,
    importance: float = 0.5,
) -> int | None:
    """Store a memory with embedding. Returns memory ID."""
    vec = _embed(content)
    if vec is None:
        return None

    with _lock, _get_db() as con:
        cur = con.execute(
            """
            INSERT INTO memories (ts, kind, content, embedding, metadata, importance)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                time.time(),
                kind,
                content,
                vec.tobytes(),
                json.dumps(metadata or {}),
                max(0.0, min(1.0, importance)),
            ),
        )
        mem_id = cur.lastrowid

    # Update FAISS index
    idx = _load_index()
    if idx is not None:
        with _lock:
            idx.add(vec.reshape(1, -1))
            _save_index()

    return mem_id


def search_memories(
    query: str,
    k: int = 10,
    kind: str | None = None,
    min_importance: float = 0.0,
    time_range: tuple[float, float] | None = None,
) -> list[dict[str, Any]]:
    """Semantic search over memories. Returns list of memory dicts with scores."""
    vec = _embed(query)
    if vec is None:
        return []

    idx = _load_index()
    if idx is None or idx.ntotal == 0:
        return []

    # Search FAISS
    k = min(k, idx.ntotal)
    scores, indices = idx.search(vec.reshape(1, -1), k)

    # Fetch full records from SQLite
    with _get_db() as con:
        placeholders = ",".join("?" for _ in indices[0])
        sql = f"SELECT id, ts, kind, content, metadata, importance, access_count FROM memories WHERE id IN ({placeholders})"
        rows = con.execute(sql, [int(i) for i in indices[0]]).fetchall()

    # Map FAISS results to rows (FAISS returns internal indices, not our IDs)
    # We need a mapping from FAISS index -> memory ID
    id_map = _get_id_map()
    results = []
    for score, faiss_idx in zip(scores[0], indices[0]):
        if faiss_idx == -1:
            continue
        mem_id = id_map.get(faiss_idx)
        if mem_id is None:
            continue
        row = next((r for r in rows if r[0] == mem_id), None)
        if row is None:
            continue
        _, ts, kind_, content, metadata_json, importance, access_count = row
        if kind and kind_ != kind:
            continue
        if importance < min_importance:
            continue
        if time_range and not (time_range[0] <= ts <= time_range[1]):
            continue
        results.append({
            "id": mem_id,
            "ts": ts,
            "kind": kind_,
            "content": content,
            "metadata": json.loads(metadata_json or "{}"),
            "importance": importance,
            "score": float(score),
            "access_count": access_count,
        })

    # Update access stats
    if results:
        ids = [r["id"] for r in results]
        with _lock, _get_db() as con:
            con.executemany(
                "UPDATE memories SET access_count = access_count + 1, last_access = ? WHERE id = ?",
                [(time.time(), i) for i in ids],
            )

    return results


def _get_id_map() -> dict[int, int]:
    """FAISS internal index -> memory ID mapping. Rebuild if needed."""
    # For simplicity, we store the mapping in a separate table
    with _get_db() as con:
        rows = con.execute("SELECT id, rowid FROM memories ORDER BY rowid").fetchall()
    # rowid is 1-based insertion order, matches FAISS index if we never delete
    return {i: row[0] for i, row in enumerate(rows)}


def get_recent_memories(limit: int = 50, kind: str | None = None) -> list[dict[str, Any]]:
    """Get most recent memories (for context window)."""
    with _get_db() as con:
        if kind:
            rows = con.execute(
                "SELECT id, ts, kind, content, metadata, importance FROM memories WHERE kind = ? ORDER BY ts DESC LIMIT ?",
                (kind, limit),
            ).fetchall()
        else:
            rows = con.execute(
                "SELECT id, ts, kind, content, metadata, importance FROM memories ORDER BY ts DESC LIMIT ?",
                (limit,),
            ).fetchall()
    return [
        {
            "id": r[0],
            "ts": r[1],
            "kind": r[2],
            "content": r[3],
            "metadata": json.loads(r[4] or "{}"),
            "importance": r[5],
        }
        for r in rows
    ]


def update_importance(mem_id: int, delta: float) -> None:
    """Adjust importance based on user feedback (positive/negative)."""
    with _lock, _get_db() as con:
        con.execute(
            "UPDATE memories SET importance = MAX(0, MIN(1, importance + ?)) WHERE id = ?",
            (delta, mem_id),
        )


def delete_memory(mem_id: int) -> bool:
    """Delete a memory. Note: FAISS index not updated (rebuild on restart)."""
    with _lock, _get_db() as con:
        cur = con.execute("DELETE FROM memories WHERE id = ?", (mem_id,))
        return cur.rowcount > 0


def rebuild_index() -> int:
    """Rebuild FAISS index from SQLite. Call on startup or after deletions."""
    global _index
    try:
        import faiss
    except Exception:
        return 0

    with _get_db() as con:
        rows = con.execute(
            "SELECT id, embedding FROM memories WHERE embedding IS NOT NULL ORDER BY rowid"
        ).fetchall()

    if not rows:
        _index = faiss.IndexFlatIP(_dim)
        _save_index()
        return 0

    vecs = np.frombuffer(b"".join(r[1] for r in rows), dtype=np.float32).reshape(-1, _dim)
    _index = faiss.IndexFlatIP(_dim)
    _index.add(vecs)
    _save_index()
    return _index.ntotal


def stats() -> dict[str, Any]:
    with _get_db() as con:
        total = con.execute("SELECT COUNT(*) FROM memories").fetchone()[0]
        by_kind = dict(con.execute("SELECT kind, COUNT(*) FROM memories GROUP BY kind").fetchall())
        avg_imp = con.execute("SELECT AVG(importance) FROM memories").fetchone()[0] or 0
    idx = _load_index()
    return {
        "total_memories": total,
        "by_kind": by_kind,
        "avg_importance": round(avg_imp, 3),
        "faiss_count": idx.ntotal if idx else 0,
    }


# Auto-rebuild index on module load
rebuild_index()


if __name__ == "__main__":
    # Quick self-test
    add_memory("fact", "User lives in Hyderabad, India", {"source": "user"}, 0.9)
    add_memory("interaction", "User asked for weather in Hyderabad", {"tools": ["get_weather"]}, 0.5)
    add_memory("preference", "User prefers concise answers", {"source": "correction"}, 0.8)

    results = search_memories("where does user live", k=5)
    print(f"Found {len(results)} memories:")
    for r in results:
        print(f"  [{r['kind']}] {r['content']} (score={r['score']:.3f})")

    print("\nStats:", stats())