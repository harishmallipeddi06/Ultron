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

    # Start skill loader watcher (hot-reload installed skills)
    from ultron.server import skill_loader
    skill_loader.start_watcher()

    # Start proactive daily brief scheduler
    threading.Thread(target=_daily_brief_scheduler, name="ultron-daily-brief", daemon=True).start()

    # Start cross-session goal persistence
    threading.Thread(target=_goal_persistence_scheduler, name="ultron-goal-persistence", daemon=True).start()

    # Start interruption manager
    threading.Thread(target=_interruption_scheduler, name="ultron-interruption", daemon=True).start()

    # Phase 3: Self-Improvement Loop
    threading.Thread(target=_self_improvement_scheduler, name="ultron-self-improvement", daemon=True).start()
    threading.Thread(target=_prompt_evolution_scheduler, name="ultron-prompt-evolution", daemon=True).start()
    threading.Thread(target=_model_routing_scheduler, name="ultron-model-routing", daemon=True).start()
    threading.Thread(target=_failure_mining_scheduler, name="ultron-failure-mining", daemon=True).start()

    logger.info("Advanced AI modules started (including Phase 3)")


def _consolidation_scheduler() -> None:
    """Run nightly memory consolidation (dream cycle)."""
    from ultron.memory.consolidation import schedule_nightly

    # Start the scheduler thread from consolidation module
    schedule_nightly(hour=3, minute=0)
    # Keep this thread alive (schedule_nightly starts daemon thread)
    while True:
        time.sleep(24 * 3600)


def _skill_discovery_scheduler() -> None:
    """Periodically discover, synthesize, test, and install new skills from user patterns."""
    while True:
        try:
            # Run at 2 AM daily for nightly discovery
            now = time.localtime()
            if now.tm_hour == 2 and now.tm_min < 30:
                _run_nightly_skill_pipeline()
            else:
                time.sleep(300)  # Check every 5 minutes
        except Exception as e:
            logger.warning(f"Skill discovery scheduler error: {e}")
            time.sleep(300)


def _run_nightly_skill_pipeline() -> None:
    """Run the full skill pipeline: discover -> synthesize -> test -> install."""
    logger.info("Running nightly skill discovery pipeline...")

    from ultron.memory.vector_store import search_memories
    from ultron.skills.discovery import discover_patterns
    from ultron.skills.synthesis import synthesize_skill
    from ultron.skills.registry import install_skill

    # Discover patterns from last 48 hours
    patterns = discover_patterns(hours_back=48, min_frequency=3)

    installed_count = 0
    for pattern in patterns:
        if pattern.confidence > 0.8 and installed_count < 5:  # Max 5 per night
            logger.info(f"Processing pattern: {pattern.name} (confidence: {pattern.confidence:.2f})")

            # Synthesize the skill
            spec = {
                "name": pattern.name,
                "description": pattern.description,
                "trigger_phrases": pattern.trigger_phrases,
                "tool_sequence": [s.get("tool", "") for s in pattern.sequence],
                "confidence": pattern.confidence,
                "frequency": pattern.frequency,
                "workflow": "sequential",
                "requires_approval": False,
            }

            skill_path = synthesize_skill(spec)
            if not skill_path:
                logger.warning(f"Synthesis failed for {pattern.name}")
                continue

            # Auto-test the synthesized skill
            test_result = _test_synthesized_skill(skill_path)
            if not test_result:
                logger.warning(f"Tests failed for {pattern.name}")
                continue

            # Install the verified skill
            try:
                install_skill(pattern.name)  # Install by name (uses latest version)
                installed_count += 1
                logger.info(f"Auto-installed skill: {pattern.name}")
            except Exception as e:
                logger.warning(f"Install failed for {pattern.name}: {e}")

    if installed_count > 0:
        _notify_new_skills(installed_count)

    logger.info(f"Nightly skill pipeline complete: {installed_count} skills installed")


def _test_synthesized_skill(skill_path: str) -> bool:
    """Run the generated test file for a synthesized skill."""
    try:
        import subprocess
        result = subprocess.run(
            ["python", "-m", "pytest", skill_path, "-v", "--tb=short"],
            capture_output=True,
            timeout=60,
            cwd="C:/Users/Harish Mallipeddi/OpenUltron",
        )
        return result.returncode == 0
    except Exception as e:
        logger.warning(f"Skill test error: {e}")
        return False


def _notify_new_skills(count: int) -> None:
    """Notify user of newly installed skills (for morning brief)."""
    from ultron.memory.vector_store import add_memory
    add_memory(
        content=f"Auto-installed {count} new skill(s) overnight via discovery pipeline",
        kind="system",
        importance=0.7,
        metadata={"type": "skill_install", "count": count, "auto": True},
    )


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


def _daily_brief_scheduler() -> None:
    """Run morning brief generator at configured time (default 7 AM)."""
    from ultron.memory.preference_learner import get_preference

    brief_hour = 7
    brief_minute = 0

    while True:
        try:
            now = time.localtime()
            if now.tm_hour == brief_hour and now.tm_min == brief_minute:
                logger.info("Generating morning brief...")
                _generate_and_deliver_brief()
                # Sleep until next day
                time.sleep(24 * 3600)
            else:
                time.sleep(60)  # Check every minute
        except Exception as e:
            logger.warning(f"Daily brief scheduler error: {e}")
            time.sleep(300)


def _generate_and_deliver_brief() -> None:
    """Generate personalized morning brief and store for delivery."""
    try:
        from ultron.server.assistant_tools import run as run_tool
        from ultron.memory.preference_learner import get_preferences
        from ultron.memory.vector_store import add_memory

        # Get user preferences for personalization
        prefs = get_preferences()

        # Generate brief using existing tool
        brief = run_tool("morning_brief", {"city": ""}, "morning brief")

        # Add personalized priority items based on learned preferences
        priority_items = _get_priority_items(prefs)

        # Store brief for delivery (HUD, Telegram, etc.)
        add_memory(
            content=f"Morning brief generated: {brief}",
            kind="system",
            importance=0.8,
            metadata={
                "type": "morning_brief",
                "brief": brief,
                "priorities": priority_items,
                "delivered": False,
            },
        )

        logger.info("Morning brief generated and queued for delivery")
    except Exception as e:
        logger.warning(f"Failed to generate morning brief: {e}")


def _get_priority_items(prefs: dict) -> list[str]:
    """Get personalized priority items based on learned preferences."""
    priorities = []

    # Proactivity level affects what's surfaced
    proactivity = prefs.get("proactivity", 0.5)
    if proactivity > 0.6:
        priorities.append("Proactive suggestions enabled")

    # Tool usage preference
    tool_usage = prefs.get("tool_usage", 0.5)
    if tool_usage > 0.6:
        priorities.append("Auto-tool usage active")

    return priorities


def _goal_persistence_scheduler() -> None:
    """Periodically save active H2/H3 goals to disk for cross-session persistence."""
    while True:
        try:
            time.sleep(300)  # Every 5 minutes

            _persist_active_goals()

        except Exception as e:
            logger.warning(f"Goal persistence scheduler error: {e}")
            time.sleep(300)


def _persist_active_goals() -> None:
    """Save active goals from hierarchical planner to disk."""
    try:
        from ultron.planning.hierarchical_planner import HierarchicalPlanner

        planner = HierarchicalPlanner()
        active_goals = planner.get_active_goals()

        if active_goals:
            from ultron.memory.vector_store import add_memory
            for goal in active_goals:
                add_memory(
                    content=f"Active goal: {goal}",
                    kind="goal",
                    importance=0.9,
                    metadata={"type": "active_goal", "goal": goal},
                )
    except Exception as e:
        logger.debug(f"Goal persistence check: {e}")


def _interruption_scheduler() -> None:
    """Periodically check for pending notifications and deliver if appropriate."""
    while True:
        try:
            time.sleep(30)  # Check every 30 seconds
            _deliver_pending_notifications()
        except Exception as e:
            logger.warning(f"Interruption scheduler error: {e}")
            time.sleep(60)


def _deliver_pending_notifications() -> None:
    """Check for pending notifications and deliver based on context."""
    try:
        from ultron.memory.vector_store import search_memories
        from ultron.world_model.perception import get_active_app, should_interrupt, get_escalation_reason

        # Search for undelivered notifications
        memories = search_memories("notification", k=50)

        if not memories:
            return

        active_app = get_active_app()

        for mem in memories:
            meta = mem.get("metadata", {})
            if meta.get("type") != "notification" or meta.get("delivered"):
                continue

            importance = mem.get("importance", 0.5)

            # Check for escalation reasons
            escalation = get_escalation_reason(importance, meta.get("context", {}))
            if escalation:
                logger.info(f"Delivering notification (escalation): {escalation}")
                _deliver_notification(mem, escalation)
                continue

            # Normal interruption check
            if should_interrupt(importance, active_app):
                logger.info(f"Delivering notification (importance={importance:.2f})")
                _deliver_notification(mem)
            else:
                logger.debug(f"Suppressing notification (focus mode, importance={importance:.2f})")
    except Exception as e:
        logger.debug(f"Notification delivery check: {e}")


def _deliver_notification(mem: dict, escalation_reason: str | None = None) -> None:
    """Deliver a notification to the user (HUD, TTS, etc.)."""
    try:
        from ultron.memory.vector_store import add_memory

        # Mark as delivered
        meta = mem.get("metadata", {})
        meta["delivered"] = True
        meta["delivered_ts"] = time.time()
        if escalation_reason:
            meta["escalation"] = escalation_reason

        # Re-add with updated metadata
        add_memory(
            content=mem["content"],
            kind="system",
            importance=mem["importance"],
            metadata=meta,
        )

        # Here you would actually deliver via HUD/TTS/Telegram
        # For now, just log it
        logger.info(f"Notification delivered: {mem['content'][:100]}")

    except Exception as e:
        logger.warning(f"Failed to deliver notification: {e}")


def queue_notification(content: str, importance: float = 0.5, context: dict | None = None) -> None:
    """Queue a notification for context-aware delivery."""
    from ultron.memory.vector_store import add_memory

    add_memory(
        content=content,
        kind="system",
        importance=importance,
        metadata={
            "type": "notification",
            "context": context or {},
            "delivered": False,
            "queued_ts": time.time(),
        },
    )


# =====================================================================
# Phase 3: Self-Improvement Loop Schedulers
# =====================================================================

def _self_improvement_scheduler() -> None:
    """Run self-improvement cycle: architecture search -> test -> PR."""
    while True:
        try:
            # Run weekly (Sunday 3 AM)
            now = time.localtime()
            if now.tm_wday == 6 and now.tm_hour == 3 and now.tm_min < 30:
                logger.info("Running weekly self-improvement cycle...")
                from ultron.self_improvement.self_dev_pr import run_self_improvement_cycle
                result = run_self_improvement_cycle()

                if result.get("success"):
                    logger.info(f"Self-improvement PR created: {result.get('pr_url')}")
                else:
                    logger.warning(f"Self-improvement cycle failed: {result.get('error')}")

                # Also check and merge any ready PRs
                from ultron.self_improvement.self_dev_pr import check_and_merge_prs
                merged = check_and_merge_prs()
                if merged:
                    logger.info(f"Auto-merged {len(merged)} self-improvement PRs")

                # Sleep until next week
                time.sleep(7 * 24 * 3600)
            else:
                time.sleep(3600)  # Check hourly
        except Exception as e:
            logger.warning(f"Self-improvement scheduler error: {e}")
            time.sleep(3600)


def _prompt_evolution_scheduler() -> None:
    """Run prompt evolution on conversation history."""
    while True:
        try:
            # Run every 3 days
            time.sleep(3 * 24 * 3600)

            logger.info("Running prompt evolution...")
            from ultron.self_improvement.prompt_evolution import evolve_prompts, deploy_champion_prompt

            categories = ["system", "tool_desc", "response_guide", "verification"]
            for cat in categories:
                try:
                    evolve_prompts(cat, generations=5, population=15)
                    deployed = deploy_champion_prompt(cat, min_fitness_delta=0.05)
                    if deployed:
                        logger.info(f"Deployed new champion prompt for {cat}")
                except Exception as e:
                    logger.warning(f"Prompt evolution failed for {cat}: {e}")

        except Exception as e:
            logger.warning(f"Prompt evolution scheduler error: {e}")
            time.sleep(24 * 3600)


def _model_routing_scheduler() -> None:
    """Periodically optimize model routing based on accumulated stats."""
    while True:
        try:
            # Run daily at 4 AM
            now = time.localtime()
            if now.tm_hour == 4 and now.tm_min < 30:
                logger.info("Optimizing model routing...")
                from ultron.self_improvement.model_routing import get_routing_policy

                # Log routing policies for all task types
                for task_type in ["weather", "web_search", "email_read", "email_write", "pc_control",
                                 "screen_reading", "memory_recall", "calendar", "reminder", "file_ops",
                                 "media_control", "system_status", "general_chat", "coding", "analysis",
                                 "creative", "planning"]:
                    policy = get_routing_policy(task_type)
                    logger.info(f"Routing for {task_type}: {policy['recommended']} (top 3: {policy['ranked_models'][:3]})")

                time.sleep(24 * 3600)
            else:
                time.sleep(3600)
        except Exception as e:
            logger.warning(f"Model routing scheduler error: {e}")
            time.sleep(3600)


def _failure_mining_scheduler() -> None:
    """Mine verifier failures and auto-discover failure modes."""
    while True:
        try:
            # Run daily at 5 AM
            now = time.localtime()
            if now.tm_hour == 5 and now.tm_min < 30:
                logger.info("Running failure mode mining...")

                from ultron.planning.contingency_engine import (
                    mine_verifier_failures, auto_discover_failure_modes, get_coverage_stats
                )

                learned1 = mine_verifier_failures()
                learned2 = auto_discover_failure_modes()

                logger.info(f"Failure mining: {learned1} from verifier, {learned2} from history")

                # Log coverage
                coverage = get_coverage_stats()
                logger.info(f"Contingency coverage: {coverage['coverage_pct']:.1f}% ({coverage['covered_action_patterns']}/{coverage['total_action_patterns']})")

                if coverage['uncovered_failures']:
                    logger.warning(f"Uncovered failure patterns: {coverage['uncovered_failures'][:10]}")

                time.sleep(24 * 3600)
            else:
                time.sleep(3600)
        except Exception as e:
            logger.warning(f"Failure mining scheduler error: {e}")
            time.sleep(3600)


# Initialize on import
_started = False

def ensure_started():
    global _started
    if not _started:
        start_advanced_ai()
        _started = True

ensure_started()