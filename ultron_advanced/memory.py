"""
Unified Memory System — Episodic + Semantic + Working Memory
=============================================================
Ultron remembers EVERYTHING with human-like memory architecture:
- Episodic: Specific experiences, conversations, events (time-indexed)
- Semantic: Facts, concepts, knowledge (graph-structured)
- Working: Active context for current task (limited capacity)
- Procedural: Skills, workflows, how-to knowledge
- Meta: Beliefs about own knowledge, confidence calibration

With automatic consolidation, forgetting curves, and retrieval strategies.
"""

import asyncio
import json
import time
import hashlib
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Dict, List, Optional, Set, Tuple
from pathlib import Path
import sqlite3
import threading
from collections import deque
import numpy as np


class MemoryType(Enum):
    EPISODIC = "episodic"       # Personal experiences
    SEMANTIC = "semantic"       # Facts, knowledge
    WORKING = "working"         # Active context
    PROCEDURAL = "procedural"   # Skills, workflows
    META = "meta"               # Self-knowledge


@dataclass
class MemoryNode:
    id: str
    type: MemoryType
    content: str
    embedding: Optional[List[float]] = None
    metadata: Dict = field(default_factory=dict)
    created_at: float = field(default_factory=time.time)
    accessed_at: float = field(default_factory=time.time)
    access_count: int = 0
    strength: float = 1.0  # 0-1, decays over time
    connections: List[str] = field(default_factory=list)  # Related memory IDs
    tags: Set[str] = field(default_factory=set)
    source: str = "interaction"  # interaction, inference, external, reflection

    def to_dict(self) -> Dict:
        return {
            "id": self.id,
            "type": self.type.value,
            "content": self.content,
            "embedding": self.embedding,
            "metadata": self.metadata,
            "created_at": self.created_at,
            "accessed_at": self.accessed_at,
            "access_count": self.access_count,
            "strength": self.strength,
            "connections": self.connections,
            "tags": list(self.tags),
            "source": self.source,
        }

    @classmethod
    def from_dict(cls, data: Dict) -> "MemoryNode":
        node = cls(
            id=data["id"],
            type=MemoryType(data["type"]),
            content=data["content"],
            embedding=data.get("embedding"),
            metadata=data.get("metadata", {}),
            created_at=data.get("created_at", time.time()),
            accessed_at=data.get("accessed_at", time.time()),
            access_count=data.get("access_count", 0),
            strength=data.get("strength", 1.0),
            connections=data.get("connections", []),
            tags=set(data.get("tags", [])),
            source=data.get("source", "interaction"),
        )
        return node


class UnifiedMemorySystem:
    """
    Human-inspired memory system with multiple stores and intelligent retrieval.
    """

    def __init__(
        self,
        embedding_model=None,
        db_path: str = None,
        config: Dict = None,
    ):
        self.config = config or {}
        self.embedding_model = embedding_model

        # Database setup
        self.db_path = db_path or str(Path.home() / ".openjarvis" / "memory.db")
        self._init_db()

        # In-memory caches
        self.working_memory: deque = deque(maxlen=20)  # Limited capacity
        self.episodic_cache: Dict[str, MemoryNode] = {}
        self.semantic_cache: Dict[str, MemoryNode] = {}
        self.procedural_cache: Dict[str, MemoryNode] = {}
        self.meta_cache: Dict[str, MemoryNode] = {}

        # Consolidation
        self.consolidation_interval = 300  # 5 minutes
        self.last_consolidation = time.time()
        self._consolidation_task = None

        # Retrieval weights
        self.retrieval_weights = {
            "recency": 0.3,
            "relevance": 0.4,
            "strength": 0.2,
            "access_frequency": 0.1,
        }

    def _init_db(self):
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS memories (
                    id TEXT PRIMARY KEY,
                    type TEXT NOT NULL,
                    content TEXT NOT NULL,
                    embedding BLOB,
                    metadata TEXT,
                    created_at REAL,
                    accessed_at REAL,
                    access_count INTEGER DEFAULT 0,
                    strength REAL DEFAULT 1.0,
                    connections TEXT,
                    tags TEXT,
                    source TEXT
                )
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_type_created ON memories(type, created_at)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_tags ON memories(tags)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_accessed ON memories(accessed_at)
            """)

    async def store(
        self,
        content: str,
        type: MemoryType = MemoryType.EPISODIC,
        metadata: Dict = None,
        tags: Set[str] = None,
        source: str = "interaction",
        connections: List[str] = None,
    ) -> str:
        """Store a new memory."""
        memory_id = self._generate_id(content, type)
        embedding = await self._get_embedding(content) if self.embedding_model else None

        node = MemoryNode(
            id=memory_id,
            type=type,
            content=content,
            embedding=embedding,
            metadata=metadata or {},
            tags=tags or set(),
            source=source,
            connections=connections or [],
        )

        # Save to DB
        await self._save_to_db(node)

        # Update cache
        self._add_to_cache(node)

        return memory_id

    async def store_reasoning(self, trace) -> str:
        """Store a reasoning trace as episodic memory."""
        return await self.store(
            content=f"Reasoning: {trace.query}\nSteps: {len(trace.steps)}\nAnswer: {trace.final_answer}",
            type=MemoryType.EPISODIC,
            metadata={
                "reasoning_trace": trace.to_dict(),
                "confidence": trace.overall_confidence,
                "mode": trace.mode.value if hasattr(trace.mode, 'value') else str(trace.mode),
            },
            tags={"reasoning", trace.mode.value if hasattr(trace.mode, 'value') else "unknown"},
            source="reasoning",
        )

    def _generate_id(self, content: str, type: MemoryType) -> str:
        base = f"{type.value}:{content}:{time.time()}"
        return hashlib.sha256(base.encode()).hexdigest()[:16]

    async def _get_embedding(self, text: str) -> List[float]:
        if self.embedding_model:
            try:
                return await self.embedding_model.embed(text)
            except:
                pass
        return None

    def _add_to_cache(self, node: MemoryNode):
        cache_map = {
            MemoryType.EPISODIC: self.episodic_cache,
            MemoryType.SEMANTIC: self.semantic_cache,
            MemoryType.PROCEDURAL: self.procedural_cache,
            MemoryType.META: self.meta_cache,
        }
        cache = cache_map.get(node.type, self.episodic_cache)
        cache[node.id] = node

        # Also add to working memory if episodic
        if node.type == MemoryType.EPISODIC:
            self.working_memory.append(node.id)

    async def _save_to_db(self, node: MemoryNode):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                INSERT OR REPLACE INTO memories
                (id, type, content, embedding, metadata, created_at, accessed_at,
                 access_count, strength, connections, tags, source)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                node.id,
                node.type.value,
                node.content,
                json.dumps(node.embedding) if node.embedding else None,
                json.dumps(node.metadata),
                node.created_at,
                node.accessed_at,
                node.access_count,
                node.strength,
                json.dumps(node.connections),
                json.dumps(list(node.tags)),
                node.source,
            ))

    async def retrieve(
        self,
        query: str,
        type: MemoryType = None,
        k: int = 5,
        min_strength: float = 0.1,
    ) -> List[MemoryNode]:
        """Retrieve memories by semantic similarity and relevance."""
        candidates = []

        # Search appropriate cache
        if type:
            caches = [self._get_cache(type)]
        else:
            caches = [
                self.episodic_cache,
                self.semantic_cache,
                self.procedural_cache,
                self.meta_cache,
            ]

        for cache in caches:
            for node in cache.values():
                if node.strength >= min_strength:
                    score = await self._score_relevance(node, query)
                    if score > 0.3:
                        candidates.append((score, node))

        # Sort by score
        candidates.sort(key=lambda x: x[0], reverse=True)
        return [node for _, node in candidates[:k]]

    async def retrieve_relevant(self, query: str, k: int = 5) -> List[Dict]:
        """Retrieve relevant memories formatted for reasoning context."""
        nodes = await self.retrieve(query, k=k)
        return [
            {
                "id": n.id,
                "type": n.type.value,
                "content": n.content,
                "metadata": n.metadata,
                "tags": list(n.tags),
                "strength": n.strength,
            }
            for n in nodes
        ]

    async def _score_relevance(self, node: MemoryNode, query: str) -> float:
        """Score memory relevance to query."""
        # Embedding similarity (if available)
        sim_score = 0.0
        if node.embedding and self.embedding_model:
            query_emb = await self._get_embedding(query)
            if query_emb:
                sim_score = self._cosine_similarity(query_emb, node.embedding)

        # Keyword overlap
        query_words = set(query.lower().split())
        content_words = set(node.content.lower().split())
        keyword_score = len(query_words & content_words) / max(len(query_words), 1)

        # Recency decay
        age_hours = (time.time() - node.created_at) / 3600
        recency_score = np.exp(-age_hours / 168)  # Half-life ~1 week

        # Strength
        strength_score = node.strength

        # Access frequency
        access_score = min(node.access_count / 10, 1.0)

        # Weighted combination
        weights = self.retrieval_weights
        total = (
            weights["relevance"] * max(sim_score, keyword_score) +
            weights["recency"] * recency_score +
            weights["strength"] * strength_score +
            weights["access_frequency"] * access_score
        )

        return total

    def _cosine_similarity(self, a: List[float], b: List[float]) -> float:
        a = np.array(a)
        b = np.array(b)
        return np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-8)

    def _get_cache(self, type: MemoryType) -> Dict:
        return {
            MemoryType.EPISODIC: self.episodic_cache,
            MemoryType.SEMANTIC: self.semantic_cache,
            MemoryType.PROCEDURAL: self.procedural_cache,
            MemoryType.META: self.meta_cache,
        }.get(type, self.episodic_cache)

    async def get_working_memory(self) -> List[MemoryNode]:
        """Get current working memory contents."""
        nodes = []
        for mem_id in self.working_memory:
            for cache in [self.episodic_cache, self.semantic_cache]:
                if mem_id in cache:
                    nodes.append(cache[mem_id])
                    break
        return nodes

    async def add_to_working(self, memory_id: str):
        """Add memory to working memory."""
        if memory_id not in self.working_memory:
            self.working_memory.append(memory_id)

    async def consolidate(self):
        """Memory consolidation: strengthen connections, prune weak memories."""
        # 1. Find related memories and create connections
        await self._build_connections()

        # 2. Apply forgetting curve
        await self._apply_forgetting()

        # 3. Promote strong episodic to semantic
        await self._promote_to_semantic()

        # 4. Compress old memories
        await self._compress_old_memories()

        self.last_consolidation = time.time()

    async def _build_connections(self):
        """Build semantic connections between related memories."""
        all_nodes = []
        for cache in [self.episodic_cache, self.semantic_cache]:
            all_nodes.extend(cache.values())

        for i, node1 in enumerate(all_nodes):
            for node2 in all_nodes[i+1:]:
                if node1.id in node2.connections:
                    continue

                # Check similarity
                if node1.embedding and node2.embedding:
                    sim = self._cosine_similarity(node1.embedding, node2.embedding)
                    if sim > 0.8:
                        node1.connections.append(node2.id)
                        node2.connections.append(node1.id)
                        await self._save_to_db(node1)
                        await self._save_to_db(node2)

    async def _apply_forgetting(self):
        """Apply Ebbinghaus forgetting curve."""
        now = time.time()
        threshold = self.config.get("forget_threshold", 0.05)

        for cache in [self.episodic_cache, self.semantic_cache]:
            to_remove = []
            for node_id, node in cache.items():
                # Exponential decay
                days_passed = (now - node.accessed_at) / 86400
                decay = np.exp(-days_passed / 30)  # Month half-life
                node.strength *= decay

                # Boost by access frequency
                node.strength *= (1 + np.log1p(node.access_count) * 0.1)

                if node.strength < threshold:
                    to_remove.append(node_id)

            for node_id in to_remove:
                await self._delete_memory(node_id)
                del cache[node_id]

    async def _promote_to_semantic(self):
        """Promote strong, frequently accessed episodic memories to semantic."""
        for node in list(self.episodic_cache.values()):
            if (node.access_count > 5 and
                node.strength > 0.8 and
                node.type == MemoryType.EPISODIC):
                # Create semantic version
                semantic_node = MemoryNode(
                    id=self._generate_id(node.content, MemoryType.SEMANTIC),
                    type=MemoryType.SEMANTIC,
                    content=node.content,
                    embedding=node.embedding,
                    metadata={**node.metadata, "promoted_from": node.id},
                    tags=node.tags | {"promoted"},
                    strength=node.strength,
                    connections=node.connections.copy(),
                    source="consolidation",
                )
                await self._save_to_db(semantic_node)
                self.semantic_cache[semantic_node.id] = semantic_node

    async def _compress_old_memories(self):
        """Compress detailed episodic memories into summaries."""
        cutoff = time.time() - (90 * 86400)  # 90 days
        for node in list(self.episodic_cache.values()):
            if node.created_at < cutoff and len(node.content) > 500:
                # Create compressed version
                summary = f"[Compressed] {node.content[:200]}... ({len(node.content)} chars)"
                node.content = summary
                node.metadata["compressed"] = True
                node.metadata["original_length"] = len(node.content)
                await self._save_to_db(node)

    async def _delete_memory(self, memory_id: str):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("DELETE FROM memories WHERE id = ?", (memory_id,))

    async def reflect(self, topic: str) -> Dict:
        """Meta-cognitive reflection on what Ultron knows about a topic."""
        memories = await self.retrieve(topic, k=20)

        known_facts = []
        gaps = []
        confidence_levels = []

        for node in memories:
            known_facts.append(node.content)
            confidence_levels.append(node.strength)

        # Identify gaps via meta-memory
        meta_memories = await self.retrieve(f"knowledge about {topic}", type=MemoryType.META, k=5)
        for m in meta_memories:
            if "gap" in m.content.lower() or "unknown" in m.content.lower():
                gaps.append(m.content)

        return {
            "topic": topic,
            "known_facts_count": len(known_facts),
            "avg_confidence": np.mean(confidence_levels) if confidence_levels else 0,
            "identified_gaps": gaps,
            "memory_types": list(set(n.type.value for n in memories)),
        }

    async def get_stats(self) -> Dict:
        return {
            "episodic_count": len(self.episodic_cache),
            "semantic_count": len(self.semantic_cache),
            "procedural_count": len(self.procedural_cache),
            "meta_count": len(self.meta_cache),
            "working_memory_size": len(self.working_memory),
            "total_connections": sum(len(n.connections) for n in self.episodic_cache.values()),
            "avg_strength": np.mean([n.strength for n in self.episodic_cache.values()]) if self.episodic_cache else 0,
        }