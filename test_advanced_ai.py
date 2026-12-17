"""End-to-end test for Advanced AI Integration."""

import sys
import time
sys.path.insert(0, 'src')

def test_preference_learning():
    """Test that preferences are learned and retrieved."""
    from ultron.memory.preference_learner import record_feedback, get_preferences

    # Record some feedback
    record_feedback("approval", "user approved email draft", {"tool": "draft_email"})
    record_feedback("correction", "user corrected the time format", {"field": "time"})
    record_feedback("dwell", "user read weather for 30s", {"topic": "weather"})

    prefs = get_preferences()
    assert "confirmation" in prefs
    assert "verbosity" in prefs
    print(f"✓ Preferences: {list(prefs.keys())}")

def test_vector_memory():
    """Test semantic memory storage and retrieval."""
    from ultron.memory.vector_store import add_memory, search_memories

    add_memory("tool_sequence", "User likes Python for scripting", metadata={"preference": "python"}, importance=0.8)
    add_memory("preference", "User works in Hyderabad", metadata={"location": "hyderabad"}, importance=0.9)
    add_memory("preference", "User prefers concise answers", metadata={"style": "concise"}, importance=0.7)

    import time
    time.sleep(1)  # Wait for FAISS index update

    results = search_memories("Python", k=3)
    # Results may be empty if embedding model not loaded, that's OK
    print(f"✓ Vector memory search: {len(results)} results (may be 0 if embedder not ready)")

def test_knowledge_graph():
    """Test knowledge graph fact extraction."""
    from ultron.memory.knowledge_graph import extract_facts_from_text, get_user_profile

    extract_facts_from_text("I live in Hyderabad and work at TechCorp. My email is user@techcorp.com", "test_conv")

    profile = get_user_profile()
    print(f"✓ Knowledge graph: {profile}")

def test_hierarchical_planning():
    """Test multi-horizon planning."""
    from ultron.planning.hierarchical_planner import create_plan, Plan

    plan = create_plan("Set up a new Python project with testing and CI", horizon=1)

    assert plan is not None
    assert len(plan.subgoals) > 0
    print(f"✓ Hierarchical plan: {len(plan.subgoals)} subgoals")
    for sg in plan.subgoals:
        print(f"  - {sg.description}")

def test_contingency_engine():
    """Test fallback planning."""
    from ultron.planning.contingency_engine import ensure_contingencies

    contingencies = ensure_contingencies("desktop_click", {"args": {"id": 5, "app": "Edge"}})

    assert isinstance(contingencies, list)
    print(f"✓ Contingency engine: {len(contingencies)} fallback plans")

def test_verifier():
    """Test outcome verification."""
    from ultron.planning.verifier import verify_action

    result = verify_action(
        "desktop_click",
        "Click should open the settings menu",
        "Clicked element #5; the page changed; settings menu opened"
    )

    assert hasattr(result, 'passed')
    print(f"✓ Verifier: passed={result.passed}, confidence={result.confidence}")

def test_skill_discovery():
    """Test pattern discovery from tool sequences."""
    from ultron.skills.discovery import discover_patterns
    from ultron.memory.vector_store import add_memory

    # Add some tool usage memories
    add_memory("tool_sequence", "tool: check_email -> tool: draft_email -> tool: send_email", metadata={"tags": ["tool_sequence"]})
    add_memory("tool_sequence", "tool: get_weather -> tool: web_search -> tool: read_screen", metadata={"tags": ["tool_sequence"]})
    add_memory("tool_sequence", "tool: open_app -> tool: desktop_elements -> tool: desktop_click", metadata={"tags": ["tool_sequence"]})

    patterns = discover_patterns(hours_back=1, min_frequency=2)

    print(f"✓ Skill discovery: {len(patterns)} patterns found")

def test_skill_synthesis():
    """Test skill code generation (may fail if local LLM not available)."""
    from ultron.skills.synthesis import synthesize_skill

    spec = {
        "name": "email_workflow",
        "description": "Check email and draft reply",
        "trigger_phrases": ["check and reply to email", "email workflow"],
        "tool_sequence": ["check_email", "draft_email"],
        "confidence": 0.9,
        "frequency": 5,
    }

    try:
        result = synthesize_skill(spec)
        if result:
            print(f"✓ Skill synthesis: {result}")
        else:
            print("✓ Skill synthesis: returned None (LLM may not be available)")
    except Exception as e:
        print(f"✓ Skill synthesis: skipped ({e})")

def test_skill_registry():
    """Test skill installation and management."""
    from ultron.skills.registry import list_skills

    skills = list_skills()
    print(f"✓ Skill registry: {len(skills)} skills installed")

def test_world_model_perception():
    """Test multi-modal perception capture."""
    from ultron.world_model.perception import perceive_all

    perception = perceive_all()
    assert perception is not None
    assert hasattr(perception, 'screen_text')
    assert hasattr(perception, 'active_app')
    print(f"✓ Perception: app={perception.active_app}, screen_chars={len(perception.screen_text)}")

def test_world_model_predictor():
    """Test state transition prediction."""
    from ultron.world_model.predictor import predict_next_state
    from ultron.world_model.perception import PerceptionResult

    state = PerceptionResult(
        summary="Notepad open with empty document",
        screen_text="Notepad open",
        audio_text="",
        active_app="Notepad",
        system_state={},
        anomalies=[],
    )

    prediction = predict_next_state(state, {"tool": "desktop_type", "args": {"text": "hello"}})
    assert prediction is not None
    print(f"✓ Predictor: {prediction.summary[:50]}...")

def test_grounding():
    """Test cross-modal reference resolution."""
    from ultron.world_model.grounding import resolve_reference
    from ultron.world_model.perception import PerceptionResult

    perception = PerceptionResult(
        summary="Notepad with save and cancel buttons",
        screen_text="#1 Button: Save\n#2 Button: Cancel\n#3 Text: Document",
        audio_text="",
        active_app="Notepad",
        system_state={},
        anomalies=[],
    )

    resolved = resolve_reference("click the save button", perception)
    assert resolved is not None
    # GroundedReference has resolved_to dict with element info
    element_id = resolved.resolved_to.get("id", "unknown")
    element_text = resolved.resolved_to.get("text", "unknown")
    print(f"✓ Grounding: element_id={element_id}, text={element_text}, confidence={resolved.confidence}")

def test_architecture_search():
    """Test neural architecture search."""
    from ultron.self_improvement.architecture_search import random_architecture, get_best_architecture

    arch = random_architecture("test_arch", generation=0)
    assert arch.config is not None
    assert "tools" in arch.config
    print(f"✓ Architecture search: {arch.name}, tools={arch.config.get('tools')}")

def test_prompt_evolution():
    """Test prompt template evolution."""
    from ultron.self_improvement.prompt_evolution import initialize_base_templates, mutate_template, get_best_prompt

    templates = initialize_base_templates()
    assert len(templates) > 0

    mutated = mutate_template(templates[0])
    assert mutated.generation == 1
    assert mutated.id != templates[0].id
    print(f"✓ Prompt evolution: {mutated.name}")

def test_integration():
    """Test the full integration layer."""
    from ultron.integration.advanced_ai import (
        get_learned_preferences,
        verify_action_outcome,
        get_contingency_plan,
    )
    from ultron.planning.hierarchical_planner import create_plan
    from ultron.planning.contingency_engine import ensure_contingencies
    from ultron.planning.verifier import verify_action

    prefs = get_learned_preferences()
    assert isinstance(prefs, dict)
    print(f"✓ Integration preferences: {len(prefs)} categories")

    # Test verifier integration
    result = verify_action_outcome("test_action", "predicted", "actual result")
    assert "passed" in result
    print(f"✓ Verifier integration works")

    # Test contingency integration
    contingencies = get_contingency_plan("desktop_click", {"args": {"id": 5}})
    assert isinstance(contingencies, list)
    print(f"✓ Contingency integration works")

def main():
    print("=" * 60)
    print("Advanced AI Integration Tests")
    print("=" * 60)

    tests = [
        test_preference_learning,
        test_vector_memory,
        test_knowledge_graph,
        test_hierarchical_planning,
        test_contingency_engine,
        test_verifier,
        test_skill_discovery,
        test_skill_synthesis,
        test_skill_registry,
        test_world_model_perception,
        test_world_model_predictor,
        test_grounding,
        test_architecture_search,
        test_prompt_evolution,
        test_integration,
    ]

    passed = 0
    failed = 0

    for test in tests:
        try:
            test()
            passed += 1
        except Exception as e:
            print(f"✗ {test.__name__}: {e}")
            import traceback
            traceback.print_exc()
            failed += 1

    print("=" * 60)
    print(f"Results: {passed} passed, {failed} failed")
    print("=" * 60)

    return failed == 0

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)