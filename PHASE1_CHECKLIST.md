# Phase 1 Checklist — Integration & Activation

> **Goal:** Wire all Phase 0 modules into the live brain
> **Target:** 1-2 weeks | **Start:** Phase 1.1 (Planner → Brain)

---

## ✅ 1.1 Planner → Brain Execution Bridge

| Task | Status | Notes |
|---|---|---|
| Add `_execute_hierarchical_plan(plan)` to `ultron_brain.py` | ☐ | Iterate subgoals → call tools → verify → contingency on fail |
| Register `plan(goal, horizon)` as LLM tool | ☐ | Add to `TOOL_SCHEMAS` in `ultron_brain.py` |
| Add contingency fallback on tool failure | ☐ | Call `ensure_contingencies()`, retry with fallback |
| Test: "Ultron, set up a new Python project with tests and CI" | ☐ | Should decompose → execute → verify |

---

## ✅ 1.2 Preference Learning → Approval Gates

| Task | Status | Notes |
|---|---|---|
| Expand preference injection to all 8 categories | ☐ | Currently partial — add verbosity, format, timing, etc. |
| Auto-approve if `approval_rate > 0.9` | ☐ | In `assistant_tools.py` approval gate logic |
| Learn from denials/corrections (verify) | ☐ | `record_feedback("denial", ...)` already works |
| Test: Approve email draft → next time auto-sends | ☐ | Measure prompt reduction |

---

## ✅ 1.3 Grounding → Voice + Desktop Control

| Task | Status | Notes |
|---|---|---|
| Voice "click that" → `resolve_reference()` → `desktop_click()` | ☐ | In instant command router |
| Trigger `perceive_all()` before grounding | ☐ | Fresh screen capture for reference resolution |
| Cache perception (5s TTL) for follow-ups | ☐ | "click that" → "now type hello" |
| Test: "Ultron, click the save button" → clicks it | ☐ | End-to-end via voice |

---

## ✅ 1.4 Consolidation Scheduler Activation

| Task | Status | Notes |
|---|---|---|
| Start `ConsolidationEngine.scheduler` on boot | ☐ | In `advanced_ai.py` `start_advanced_ai()` |
| Expose `run_now()` via CLI | ☐ | Add `ultron consolidate` command |
| Verify USER.md/MEMORY.md rewrite | ☐ | Check output files after consolidation |
| Test: Run consolidation → check updated memories | ☐ | |

---

## ✅ 1.5 Skill Registry → Brain Tool Registry

| Task | Status | Notes |
|---|---|---|
| Auto-register installed skills as tools | ☐ | On `install_skill()`, add to brain's tool map |
| Hot-reload skills without restart | ☐ | Watch `~/.openjarvis/skills/` for changes |
| Include trigger phrases in tool schema | ☐ | LLM knows when to call auto-discovered skills |
| Test: Discover → synthesize → install → call via voice | ☐ | Full pipeline |

---

## 🧪 Phase 1 Exit Criteria (All Must Pass)

- [ ] Complex multi-step goal executes via planner (not just returns plan)
- [ ] "Ultron, click that" works end-to-end via voice
- [ ] Nightly consolidation runs automatically and updates memory files
- [ ] Installed skills callable immediately without restart
- [ ] Preference auto-approval reduces "yes?" prompts by >50%

---

## 📝 Notes / Blockers

```
# Add notes here as you work
```

---

## 🚀 Next: Phase 2 (Autonomous Operation)

Once all Phase 1 items ✅, move to:
- Skill pipeline automation (nightly discover → synthesize → install)
- Proactive daily brief
- Context-aware interruption
- Cross-session goal persistence