"""
Advanced Reasoning Engine — Chain-of-Thought with Visible Thinking
===================================================================
Ultron doesn't just answer — it THINKS. Every response shows its reasoning trail,
allowing you to see HOW it reached conclusions, not just WHAT it concluded.

Features:
- Multi-step reasoning with explicit intermediate steps
- Uncertainty quantification and confidence scoring
- Counterfactual reasoning (what-if scenarios)
- Analogical reasoning across domains
- Code-like structured thinking for complex problems
- Real-time reasoning visualization in HUD
"""

import asyncio
import json
import time
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Callable
from pathlib import Path
import hashlib

from .memory import UnifiedMemorySystem


class ReasoningMode(Enum):
    FAST = "fast"           # Single-pass, intuitive
    DEEP = "deep"           # Multi-step, analytical
    CREATIVE = "creative"   # Divergent, exploratory
    CRITICAL = "critical"   # Adversarial, self-critique
    CODE = "code"           # Structured, algorithmic
    VISUAL = "visual"       # Spatial, diagrammatic


class ConfidenceLevel(Enum):
    VERY_LOW = (0.0, 0.2)
    LOW = (0.2, 0.4)
    MEDIUM = (0.4, 0.6)
    HIGH = (0.6, 0.8)
    VERY_HIGH = (0.8, 1.0)

    def __contains__(self, value: float) -> bool:
        return self.value[0] <= value < self.value[1]


@dataclass
class ReasoningStep:
    step_id: str
    type: str  # observation, inference, hypothesis, verification, conclusion
    content: str
    confidence: float
    evidence: List[str] = field(default_factory=list)
    alternatives: List[str] = field(default_factory=list)
    timestamp: float = field(default_factory=time.time)
    metadata: Dict = field(default_factory=dict)

    def to_dict(self) -> Dict:
        return {
            "step_id": self.step_id,
            "type": self.type,
            "content": self.content,
            "confidence": self.confidence,
            "evidence": self.evidence,
            "alternatives": self.alternatives,
            "timestamp": self.timestamp,
            "metadata": self.metadata,
        }


@dataclass
class ReasoningTrace:
    query: str
    mode: ReasoningMode
    steps: List[ReasoningStep]
    final_answer: str
    overall_confidence: float
    reasoning_time_ms: float
    tokens_used: int
    metadata: Dict = field(default_factory=dict)

    def to_dict(self) -> Dict:
        return {
            "query": self.query,
            "mode": self.mode.value,
            "steps": [s.to_dict() for s in self.steps],
            "final_answer": self.final_answer,
            "overall_confidence": self.overall_confidence,
            "reasoning_time_ms": self.reasoning_time_ms,
            "tokens_used": self.tokens_used,
            "metadata": self.metadata,
        }


class AdvancedReasoningEngine:
    """
    Next-gen reasoning engine that thinks before speaking.
    Shows its work like a mathematician showing steps.
    """

    def __init__(
        self,
        llm_client,
        memory: UnifiedMemorySystem,
        config: Dict = None,
    ):
        self.llm = llm_client
        self.memory = memory
        self.config = config or {}
        self.reasoning_history: List[ReasoningTrace] = []
        self.max_history = 100

        # Reasoning templates for different modes
        self.templates = self._load_templates()

    def _load_templates(self) -> Dict:
        return {
            ReasoningMode.FAST: """
Think briefly and give a direct answer. One or two steps max.
""",
            ReasoningMode.DEEP: """
Think step by step. For each step:
1. State what you know (observation)
2. Draw an inference
3. Check if it leads toward the answer
4. If uncertain, note alternative paths
5. Conclude with confidence level
""",
            ReasoningMode.CREATIVE: """
Explore multiple perspectives:
1. List 3+ different angles on the problem
2. For each, develop a line of reasoning
3. Synthesize into novel combinations
4. Highlight most promising directions
""",
            ReasoningMode.CRITICAL: """
Adversarial thinking:
1. Form initial answer
2. Attack it: find flaws, edge cases, counterexamples
3. Strengthen or revise
4. Repeat until robust
5. State remaining uncertainties
""",
            ReasoningMode.CODE: """
Algorithmic thinking:
1. Define inputs, outputs, constraints
2. Break into subproblems
3. Design algorithm/pseudocode
4. Trace through examples
5. Analyze complexity
5. Produce implementation
""",
            ReasoningMode.VISUAL: """
Spatial reasoning:
1. Create mental diagram
2. Identify components and relationships
3. Simulate transformations
4. Verify spatial consistency
5. Describe visually
""",
        }

    async def reason(
        self,
        query: str,
        mode: ReasoningMode = ReasoningMode.DEEP,
        context: Dict = None,
        show_thinking: bool = True,
        callback: Callable = None,  # For real-time HUD updates
    ) -> ReasoningTrace:
        """
        Main reasoning entry point. Returns full trace with steps.
        """
        start_time = time.time()
        context = context or {}

        # Retrieve relevant memories
        memories = await self.memory.retrieve_relevant(query, k=5)

        # Build reasoning prompt
        prompt = self._build_reasoning_prompt(query, mode, context, memories)

        # Execute reasoning with step extraction
        steps = []
        full_response = ""

        if mode == ReasoningMode.FAST:
            # Single pass
            response = await self._single_pass_reason(prompt, show_thinking, callback)
            steps = self._parse_steps(response)
        else:
            # Multi-pass iterative reasoning
            steps, full_response = await self._iterative_reason(prompt, mode, show_thinking, callback)

        # Extract final answer
        final_answer = self._extract_final_answer(steps, full_response)

        # Calculate overall confidence
        overall_confidence = self._calculate_confidence(steps)

        trace = ReasoningTrace(
            query=query,
            mode=mode,
            steps=steps,
            final_answer=final_answer,
            overall_confidence=overall_confidence,
            reasoning_time_ms=(time.time() - start_time) * 1000,
            tokens_used=self._estimate_tokens(prompt + full_response),
            metadata={"mode": mode.value, "memory_count": len(memories)},
        )

        # Store in history and memory
        self.reasoning_history.append(trace)
        if len(self.reasoning_history) > self.max_history:
            self.reasoning_history.pop(0)

        await self.memory.store_reasoning(trace)

        # Notify callback with complete trace
        if callback:
            await callback(trace)

        return trace

    def _build_reasoning_prompt(
        self,
        query: str,
        mode: ReasoningMode,
        context: Dict,
        memories: List[Dict],
    ) -> str:
        template = self.templates.get(mode, self.templates[ReasoningMode.DEEP])

        memory_str = "\n".join([f"- {m.get('content', '')[:200]}" for m in memories[:3]])

        return f"""You are Ultron, an advanced AI with visible reasoning.
Query: {query}

Context: {json.dumps(context, indent=2)}

Relevant Memories:
{memory_str}

{template}

Format each reasoning step as:
[STEP N: TYPE] content | confidence: X.XX | evidence: [...] | alternatives: [...]

Types: observation, inference, hypothesis, verification, conclusion

Begin reasoning:"""

    async def _single_pass_reason(
        self,
        prompt: str,
        show_thinking: bool,
        callback: Callable,
    ) -> str:
        response = await self.llm.complete(prompt, temperature=0.3, max_tokens=2048)
        return response

    async def _iterative_reason(
        self,
        prompt: str,
        mode: ReasoningMode,
        show_thinking: bool,
        callback: Callable,
    ) -> tuple:
        all_steps = []
        full_response = ""
        max_iterations = 5 if mode == ReasoningMode.DEEP else 3

        current_prompt = prompt

        for iteration in range(max_iterations):
            response = await self.llm.complete(
                current_prompt,
                temperature=0.4 if mode == ReasoningMode.CREATIVE else 0.2,
                max_tokens=2048,
            )

            steps = self._parse_steps(response)
            all_steps.extend(steps)
            full_response += "\n" + response

            # Real-time callback
            if callback and steps:
                await callback(ReasoningTrace(
                    query="",
                    mode=mode,
                    steps=steps,
                    final_answer="",
                    overall_confidence=0,
                    reasoning_time_ms=0,
                    tokens_used=0,
                    metadata={"iteration": iteration, "partial": True},
                ))

            # Check if reasoning is complete
            if self._is_reasoning_complete(steps):
                break

            # Build next iteration prompt
            current_prompt = self._build_continuation_prompt(current_prompt, response, mode)

        return all_steps, full_response

    def _parse_steps(self, response: str) -> List[ReasoningStep]:
        steps = []
        lines = response.split("\n")
        current_step = None

        for line in lines:
            line = line.strip()
            if not line:
                continue

            # Match [STEP N: TYPE] pattern
            if line.startswith("[STEP"):
                if current_step:
                    steps.append(current_step)

                # Parse header
                import re
                match = re.match(r"\[STEP\s+(\d+):\s*(\w+)\]", line)
                if match:
                    step_num, step_type = match.groups()
                    content = line[match.end():].strip()
                    current_step = ReasoningStep(
                        step_id=f"step_{step_num}",
                        type=step_type.lower(),
                        content=content,
                        confidence=0.5,
                    )
            elif current_step and "|" in line:
                # Parse confidence, evidence, alternatives
                parts = line.split("|")
                for part in parts:
                    part = part.strip()
                    if part.startswith("confidence:"):
                        try:
                            current_step.confidence = float(part.split(":")[1].strip())
                        except:
                            pass
                    elif part.startswith("evidence:"):
                        try:
                            current_step.evidence = json.loads(part.split(":", 1)[1].strip())
                        except:
                            current_step.evidence = [part.split(":", 1)[1].strip()]
                    elif part.startswith("alternatives:"):
                        try:
                            current_step.alternatives = json.loads(part.split(":", 1)[1].strip())
                        except:
                            current_step.alternatives = [part.split(":", 1)[1].strip()]
                    else:
                        current_step.content += " " + part

        if current_step:
            steps.append(current_step)

        return steps

    def _is_reasoning_complete(self, steps: List[ReasoningStep]) -> bool:
        if not steps:
            return False
        last = steps[-1]
        return last.type == "conclusion" and last.confidence > 0.7

    def _build_continuation_prompt(self, original: str, response: str, mode: ReasoningMode) -> str:
        return f"""{original}

Previous reasoning:
{response}

Continue reasoning. If complete, provide final conclusion with high confidence.
If not, continue with next step."""

    def _extract_final_answer(self, steps: List[ReasoningStep], full_response: str) -> str:
        for step in reversed(steps):
            if step.type == "conclusion":
                return step.content
        return full_response.strip()

    def _calculate_confidence(self, steps: List[ReasoningStep]) -> float:
        if not steps:
            return 0.0
        conclusion_steps = [s for s in steps if s.type == "conclusion"]
        if conclusion_steps:
            return max(s.confidence for s in conclusion_steps)
        return sum(s.confidence for s in steps) / len(steps)

    def _estimate_tokens(self, text: str) -> int:
        return len(text) // 4

    async def explain_reasoning(self, trace: ReasoningTrace) -> str:
        """Generate natural language explanation of reasoning."""
        explanation = f"I approached this by "
        for i, step in enumerate(trace.steps):
            if i == 0:
                explanation += f"first {step.type}: {step.content}. "
            elif i == len(trace.steps) - 1:
                explanation += f"finally concluded: {step.content} (confidence: {step.confidence:.0%}). "
            else:
                explanation += f"then {step.type}: {step.content}. "
        return explanation

    def get_reasoning_stats(self) -> Dict:
        if not self.reasoning_history:
            return {}
        return {
            "total_reasonings": len(self.reasoning_history),
            "avg_confidence": sum(t.overall_confidence for t in self.reasoning_history) / len(self.reasoning_history),
            "avg_time_ms": sum(t.reasoning_time_ms for t in self.reasoning_history) / len(self.reasoning_history),
            "mode_distribution": self._get_mode_distribution(),
        }

    def _get_mode_distribution(self) -> Dict:
        dist = {}
        for t in self.reasoning_history:
            dist[t.mode.value] = dist.get(t.mode.value, 0) + 1
        return dist