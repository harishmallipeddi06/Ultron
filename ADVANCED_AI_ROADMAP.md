# ULTRON Advanced AI — Phased Improvement Plan

> **Current State:** Phase 0 Complete (16 modules, all tests passing)
> **Goal:** Transform ULTRON into a truly autonomous, self-improving personal AI

---

## 📅 Phase Overview

| Phase | Focus | Duration | Key Deliverable |
|---|---|---|---|
| **Phase 1** | **Integration & Activation** | 1-2 weeks | Advanced AI modules actually *used* by the brain |
| **Phase 2** | **Autonomous Operation** | 2-3 weeks | ULTRON acts proactively, builds skills nightly |
| **Phase 3** | **Self-Improvement Loop** | 4-6 weeks | ULTRON optimizes its own architecture/prompts |
| **Phase 4** | **Platform & UX** | Ongoing | macOS/Linux, custom wake words, plugin marketplace |
| **Phase 5** | **Hardening & Scale** | Ongoing | Encryption, signed skills, mobile companion |

---

## 🎯 Phase 1: Integration & Activation (Weeks 1-2)

**Objective:** Wire Phase 0 modules into the live brain so they affect every interaction.

### 1.1 Planner → Brain Execution Bridge
| Task | File | Description |
|---|---|---|
| Add `execute_plan()` to brain | `src/ultron/server/ultron_brain.py` | Convert H1/H2 subgoals → tool calls with verification |
| Register planner as tool | `src/ultron/server/ultron_brain.py` | Expose `plan(goal, horizon)` to LLM for complex requests |
| Add contingency fallback | `src/ultron/server/ultron_brain.py` | On tool failure, auto-retry with contingency engine |

### 1.2 Preference Learning → Approval Gates
| Task | File | Description |
|---|---|---|
| Inject preferences into system prompt | `src/ultron/server/ultron_brain.py` | Already partially done — expand to all 8 categories |
| Auto-approve high-confidence actions | `src/ultron/server/assistant_tools.py` | If `preference.approval_rate > 0.9`, skip "yes?" gate |
| Learn from denials/corrections | `src/ultron/memory/preference_learner.py` | Already works — verify integration |

### 1.3 Grounding → Voice + Desktop Control
| Task | File | Description |
|---|---|---|
| Voice command → grounding resolve | `src/ultron/server/ultron_brain.py` | "click that" → `resolve_reference()` → `desktop_click()` |
| Screen perception on demand | `src/ultron/world_model/perception.py` | Trigger `perceive_all()` before grounding |
| Cache perception for follow-ups | `src/ultron/integration/advanced_ai.py` | 5s TTL for "click that" → "now type hello" |

### 1.4 Consolidation Scheduler Activation
| Task | File | Description |
|---|---|---|
| Enable nightly consolidation | `src/ultron/integration/advanced_ai.py` | Start `ConsolidationEngine.scheduler` on boot |
| Expose `run_now()` via CLI | `src/ultron/cli.py` | `uv run ultron consolidate` |
| Update USER.md/MEMORY.md | `src/ultron/memory/consolidation.py` | Verify rewrite works |

### 1.5 Skill Registry → Brain Tool Registry
| Task | File | Description |
|---|---|---|
| Auto-register installed skills | `src/ultron/skills/registry.py` | On `install_skill()`, add to brain's tool map |
| Hot-reload without restart | `src/ultron/server/ultron_brain.py` | Watch `~/.openjarvis/skills/` for changes |
| Skill metadata in tool descriptions | `src/ultron/skills/registry.py` | Include trigger phrases, confidence in LLM tool schema |

**Phase 1 Exit Criteria:**
- [ ] Complex multi-step goal ("set up Python project with tests") executes via planner
- [ ] "Ultron, click that" works end-to-end via voice
- [ ] Nightly consolidation runs and updates memory files
- [ ] Installed skills callable immediately without restart
- [ ] Preference auto-approval reduces "yes?" prompts by >50%

---

## 🤖 Phase 2: Autonomous Operation (Weeks 3-5)

**Objective:** ULTRON acts on your behalf without constant prompting.

### 2.1 Skill Pipeline Automation
| Task | File | Description |
|---|---|---|
| Nightly discovery job | `src/ultron/integration/advanced_ai.py` | `SkillDiscovery.discover_patterns(min_occurrences=3)` at 02:00 |
| Auto-synthesize high-confidence patterns | `src/ultron/skills/synthesis.py` | If `pattern.confidence > 0.8`, call `synthesize_skill()` |
| Auto-test synthesized skills | `src/ultron/skills/synthesis.py` | Run generated test file, only install if passes |
| Auto-install verified skills | `src/ultron/skills/registry.py` | `install_skill()` with version bump |
| Notify user of new skills | `src/ultron/server/assistant_tools.py` | Morning brief: "I built 2 new skills overnight: email_triage, data_export" |

### 2.2 Proactive Daily Brief
| Task | File | Description |
|---|---|---|
| Morning digest generator | `src/ultron/server/assistant_tools.py` | Calendar + email + weather + learned priorities |
| Priority scoring from preferences | `src/ultron/memory/preference_learner.py` | Weight items by learned importance |
| Deliver via HUD + Telegram | `src/ultron/server/assistant_tools.py` | Configurable channel, time, format |

### 2.3 Context-Aware Interruption
| Task | File | Description |
|---|---|---|
| Focus mode detection | `src/ultron/world_model/perception.py` | Active app = IDE/terminal → suppress non-critical |
| Importance threshold from preferences | `src/ultron/memory/preference_learner.py` | `interruption_tolerance` category |
| Escalation for true urgency | `src/ultron/server/assistant_tools.py` | Calendar conflict, system alert, high-priority email |

### 2.4 Cross-Session Goal Persistence
| Task | File | Description |
|---|---|---|
| Serialize H2/H3 plans to disk | `src/ultron/planning/hierarchical_planner.py` | SQLite already used — add `active_goals` table |
| Resume on startup | `src/ultron/integration/advanced_ai.py` | Load active goals, show in HUD |
| Progress tracking | `src/ultron/planning/hierarchical_planner.py` | Mark subgoals complete, auto-advance |

**Phase 2 Exit Criteria:**
- [ ] ULTRON discovers, builds, and installs ≥1 skill/week automatically
- [ ] Morning brief delivered daily with personalized priorities
- [ ] Interruptions respect focus mode (measured by user override rate <10%)
- [ ] Multi-day goals persist across restarts with progress visible

---

## 🔄 Phase 3: Self-Improvement Loop (Weeks 6-11)

**Objective:** ULTRON optimizes its own brain architecture and prompts.

### 3.1 Architecture Search → Self-Dev PR
| Task | File | Description |
|---|---|---|
| Best config → git worktree | `src/ultron/self_improvement/architecture_search.py` | Export evolved `AgentConfig` as JSON |
| Auto-generate PR | `src/ultron/self_improvement/architecture_search.py` | Use `gh` CLI or GitHub API to open PR |
| CI validation gate | `.github/workflows/self_improvement.yml` | Run regression suite on PR, require pass |
| Auto-merge on green | `.github/workflows/self_improvement.yml` | Merge if all checks pass + fitness improved |

### 3.2 Prompt Evolution → Regression Gate
| Task | File | Description |
|---|---|---|
| Evaluate on real conversation history | `src/ultron/self_improvement/prompt_evolution.py` | Sample last 100 conversations as test cases |
| Fitness = user satisfaction proxy | `src/ultron/self_improvement/prompt_evolution.py` | Approval rate, correction rate, task completion |
| Champion prompt deployment | `src/ultron/integration/advanced_ai.py` | Hot-swap system prompt if fitness delta > 5% |

### 3.3 Model Routing Optimizer
| Task | File | Description |
|---|---|---|
| Track per-task model performance | `src/ultron/integration/advanced_ai.py` | Log: task_type, model, latency, success, user_rating |
| Learn routing policy | `src/ultron/self_improvement/architecture_search.py` | Bandit/RL on model selection per task category |
| Dynamic routing in OmniRoute combo | `src/ultron/server/ultron_brain.py` | Override combo order per request type |

### 3.4 Failure Mode Mining
| Task | File | Description |
|---|---|---|
| Analyze verifier failures | `src/ultron/planning/verifier.py` | Cluster failed verifications by tool + error pattern |
| Auto-generate contingencies | `src/ultron/planning/contingency_engine.py` | New fallback branches for discovered failure modes |
| Add to contingency engine | `src/ultron/planning/contingency_engine.py` | Persist learned contingencies, prioritize by frequency |

**Phase 3 Exit Criteria:**
- [ ] ≥1 self-improvement PR merged per month
- [ ] Prompt evolution shows measurable fitness gain over baseline
- [ ] Model routing reduces avg latency by >20% vs static combo
- [ ] Contingency engine covers >90% of observed failure modes

---

## 🌐 Phase 4: Platform & UX (Ongoing)

| Area | Tasks |
|---|---|
| **macOS/Linux Orb** | Port Tauri app, native tray/orb, window management |
| **Custom Wake Words** | Settings UI → openWakeWord retrain → hot-reload |
| **Orb Theming** | JSON theme schema, community gallery, live preview |
| **Plugin Marketplace** | Skill package format, signed packages, one-click install UI |
| **Mobile Companion** | React Native / Flutter app, push notifications, voice notes |
| **HUD Enhancements** | Conversation history, skill builder UI, world model viz |

---

## 🔒 Phase 5: Hardening & Scale (Ongoing)

| Priority | Task |
|---|---|
| **P0** | Encrypt `~/.openjarvis/` at rest (SQLCipher + Fernet for FAISS) |
| **P0** | TPM-backed key storage (Windows Hello / macOS Secure Enclave) |
| **P1** | Signed skill packages (cosign/sigstore, verify on install) |
| **P1** | GDPR/CCPA data export (`uv run ultron export-data`) |
| **P2** | Multi-device sync (Tailscale mesh, encrypted conflict-free sync) |
| **P2** | Plugin sandbox (WASM or restricted Python execution) |

---

## 📋 Step-by-Step Execution Order

```
WEEK 1-2: Phase 1 (Integration)
  Day 1-2  → 1.1 Planner → Brain execution
  Day 3-4  → 1.2 Preferences → Approval gates
  Day 5    → 1.3 Grounding → Voice + Desktop
  Day 6    → 1.4 Consolidation scheduler
  Day 7    → 1.5 Skill Registry → Brain tools
  Day 8-10 → Integration testing, fix loops

WEEK 3-5: Phase 2 (Autonomy)
  Week 3   → 2.1 Skill pipeline automation
  Week 4   → 2.2 Proactive brief + 2.3 Interruption
  Week 5   → 2.4 Goal persistence + polish

WEEK 6-11: Phase 3 (Self-Improvement)
  Week 6-7 → 3.1 Architecture search → PR
  Week 8-9 → 3.2 Prompt evolution + 3.3 Model routing
  Week 10-11 → 3.4 Failure mining + integration

ONGOING:   Phase 4 + 5 (Parallel tracks)
```

---

## 🎯 Immediate Next Step (Start Here)

**Phase 1.1: Planner → Brain Execution Bridge**

This unlocks everything else. The hierarchical planner exists but isn't wired to actually *do* the subgoals.

**Files to modify:**
1. `src/ultron/server/ultron_brain.py` — add `_execute_hierarchical_plan(plan)` method
2. `src/ultron/server/ultron_brain.py` — register `plan()` as a tool the LLM can call
3. `src/ultron/planning/hierarchical_planner.py` — add `execute_subgoal()` helper

**Want me to implement Phase 1.1 now?** I'll start with the planner execution bridge — it's ~200 lines of focused changes and immediately makes the hierarchical planner functional.