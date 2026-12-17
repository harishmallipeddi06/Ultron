"""Advanced AI Integration — Wires all Phase 0 modules into the running Ultron system."""

from __future__ import annotations

import logging
import threading
import time
from pathlib import Path

logger = logging.getLogger(__name__)


def start_advanced_ai() -> None:
    """Start all advanced AI background processes."""
    # Start memory consolidation scheduler
    threading.Thread(target=_consolidation_scheduler, name="ultron-consolidation", daemon=True).start()

    # Start skill discovery scheduler
    threading.Thread(target=_skill_discovery_scheduler, name="ultron-skill-discovery", daemon=True).start()

    # Start architecture search (periodic optimization)
    threading.Thread(target=_architecture_search_scheduler, name="ultron-arch-search", daemon=True).start()

    # Start world model sync
    threading.Thread(target=_world_model_scheduler, name="ultron-world-model", daemon=True).start()

    logger.info("Advanced AI modules started")


def _consolidation_scheduler() -> None:
    """Run nightly memory consolidation (dream cycle)."""
    while True:
        try:
            now = time.localtime()
            # Run at 3 AM daily
            if now.tm_hour == 3 and now.tm_min < 15:
                logger.info("Running nightly memory consolidation...")
                from ultron.memory.consolidation import run_consolidation
                result = run_consolidation()
                logger.info(f"Consolidation complete: {result}")
                # Sleep until next day
                time.sleep(24 * 3600)
            else:
                time.sleep(300)  # Check every 5 minutes
        except Exception as e:
            logger.warning(f"Consolidation scheduler error: {e}")
            time.sleep(300)


def _skill_discovery_scheduler() -> None:
    """Periodically discover and synthesize new skills from user patterns."""
    while True:
        try:
            time.sleep(3600)  # Run hourly

            # Get recent tool-use memories
            from ultron.memory.vector_store import search_memories
            from ultron.skills.discovery import discover_patterns
            from ultron.skills.synthesis import synthesize_skill
            from ultron.skills.registry import install_skill

            memories = search_memories("tool", k=100)
            if not memories:
                continue

            # Discover patterns
            patterns = discover_patterns(hours_back=24, min_frequency=3)

            for pattern in patterns:
                if pattern.confidence > 0.8:
                    # Synthesize the skill
                    spec = {
                        "name": pattern.name,
                        "description": pattern.description,
                        "trigger_phrases": pattern.trigger_phrases,
                        "tool_sequence": [s.get("tool", "") for s in pattern.sequence],
                        "confidence": pattern.confidence,
                        "frequency": pattern.frequency,
                    }
                    result = synthesize_skill(spec)
                    if result:
                        # Install it
                        install_skill(result)
                        logger.info(f"Auto-installed skill: {pattern.name}")
        except Exception as e:
            logger.warning(f"Skill discovery scheduler error: {e}")


def _architecture_search_scheduler() -> None:
    """Periodically run architecture search to optimize configuration."""
    while True:
        try:
            time.sleep(86400)  # Run daily

            logger.info("Running architecture search...")
            from ultron.self_improvement.architecture_search import run_generation, get_best_architecture
            results = run_generation(population_size=10, elite_size=3, generations=3)
            best = get_best_architecture()
            if best:
                logger.info(f"Best config fitness: {best.fitness:.3f}")
        except Exception as e:
            logger.warning(f"Architecture search scheduler error: {e}")


def _world_model_scheduler() -> None:
    """Periodically update world model with latest perceptions."""
    last_state = None

    while True:
        try:
            time.sleep(30)  # Every 30 seconds

            from ultron.world_model.perception import perceive_all
            from ultron.world_model.predictor import record_transition

            perception = perceive_all()
            if perception and last_state:
                record_transition(last_state, "observe", perception)
            last_state = perception
        except Exception as e:
            logger.warning(f"World model scheduler error: {e}")


def integrate_with_brain(brain_reply_func):
    """Wrap the brain's reply function to add hierarchical planning."""
    from ultron.planning.hierarchical_planner import create_plan

    def wrapped_reply(conv: str, messages: list[dict]):
        # Check if this is a complex goal needing H1+ planning
        last_msg = next((m.get("content", "") for m in reversed(messages) if m.get("role") == "user"), "")

        # Use planner for multi-step requests
        if _needs_planning(last_msg):
            plan = create_plan(last_msg, horizon=1)
            if plan and plan.subgoals:
                # Prepend plan context to messages
                plan_context = _format_plan_context(plan)
                messages = [{"role": "system", "content": plan_context}, *messages]

        return brain_reply_func(conv, messages)

    return wrapped_reply


def _needs_planning(text: str) -> bool:
    """Heuristic: does this request need multi-step planning?"""
    planning_keywords = [
        "plan", "schedule", "organize", "set up", "configure", "build",
        "create", "make", "write", "develop", "implement", "automate",
        "research", "analyze", "compare", "find", "collect", "summarize"
    ]
    text_lower = text.lower()
    return any(kw in text_lower for kw in planning_keywords) and len(text.split()) > 5


def _format_plan_context(plan) -> str:
    """Format plan as context for the model."""
    lines = ["CURRENT PLAN (follow these steps):"]
    for i, sg in enumerate(plan.subgoals, 1):
        lines.append(f"  {i}. {sg.description}")
        if sg.verification:
            lines.append(f"     ✓ Verify: {sg.verification}")
    lines.append("Execute step by step. Report progress.")
    return "\n".join(lines)


def enhance_perception_with_grounding(user_input: str, perception_result) -> str:
    """Use cross-modal grounding to resolve references in user input."""
    from ultron.world_model.grounding import resolve_reference

    # Try to resolve any references
    try:
        result = resolve_reference(user_input, perception_result)
        if result and hasattr(result, 'action'):
            return f"{user_input} -> {result.action} {result.element_id}"
    except Exception as e:
        logger.debug(f"Grounding failed: {e}")

    return user_input


def get_learned_preferences() -> dict:
    """Get user preferences for personalization."""
    from ultron.memory.preference_learner import get_preferences
    return get_preferences()


def verify_action_outcome(action: str, predicted: str, actual: str) -> dict:
    """Verify an action's outcome using the verifier."""
    from ultron.planning.verifier import verify_action
    result = verify_action(action, predicted, actual)
    return {"passed": result.passed, "confidence": result.confidence, "issues": result.issues, "suggestions": result.suggestions}


def get_contingency_plan(action: str, context: dict) -> list:
    """Get fallback plans for an action."""
    from ultron.planning.contingency_engine import ensure_contingencies
    return ensure_contingencies(action, context)


# Initialize on import
_started = False

def ensure_started():
    global _started
    if not _started:
        start_advanced_ai()
        _started = True

ensure_started()