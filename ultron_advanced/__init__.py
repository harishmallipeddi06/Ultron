"""
Ultron Advanced AI Core — Next-Generation Intelligence Layer
=============================================================
This module transforms Ultron from a voice assistant into a genuine
autonomous AI agent with reasoning, planning, learning, and proactive capabilities.

Key Differentiators:
- Chain-of-thought reasoning with visible thinking
- Persistent episodic + semantic memory with consolidation
- Autonomous goal decomposition and planning
- Proactive context-aware suggestions
- Multi-modal fusion (voice, vision, text, code)
- Real-time learning from every interaction
- Personality-driven responses with emotional intelligence
- Tool orchestration with dependency resolution
- Meta-cognition: knows what it knows/doesn't know
"""

from .reasoning import AdvancedReasoningEngine
from .memory import UnifiedMemorySystem
from .planning import AutonomousPlanner
from .proactive import ProactiveIntelligence
from .personality import PersonalityEngine
from .learning import ContinuousLearner
from .orchestrator import ToolOrchestrator
from .metacognition import MetaCognition

__all__ = [
    "AdvancedReasoningEngine",
    "UnifiedMemorySystem",
    "AutonomousPlanner",
    "ProactiveIntelligence",
    "PersonalityEngine",
    "ContinuousLearner",
    "ToolOrchestrator",
    "MetaCognition",
]

__version__ = "2.0.0"
__codename__ = "NEURAL-NEXUS"