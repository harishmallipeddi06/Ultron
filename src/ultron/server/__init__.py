"""Ultron Server Package."""

from .ultron_brain import (
    reply,
    reply_stream,
    reply_events,
    ultron_router,
    machine_stats,
    persona,
)

from .assistant_tools import start as start_assistant_tools

# Phase 3: Self-Improvement
from ultron.self_improvement import (
    run_self_improvement_cycle,
    check_and_merge_prs,
    evolve_prompts,
    deploy_champion_prompt,
    get_routing_decision,
    record_model_call,
    mine_verifier_failures,
    auto_discover_failure_modes,
    get_coverage_stats,
)

__all__ = [
    "reply",
    "reply_stream",
    "reply_events",
    "ultron_router",
    "machine_stats",
    "persona",
    "start_assistant_tools",
    # Phase 3
    "run_self_improvement_cycle",
    "check_and_merge_prs",
    "evolve_prompts",
    "deploy_champion_prompt",
    "get_routing_decision",
    "record_model_call",
    "mine_verifier_failures",
    "auto_discover_failure_modes",
    "get_coverage_stats",
]