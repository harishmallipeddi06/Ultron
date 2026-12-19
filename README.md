<div align="center">

<img src="assets/ultron-banner.png" alt="ULTRON: the glowing red neural orb next to the word ULTRON" width="820">

# ULTRON

### Your personal AI that **learns you**, **plans ahead**, **builds its own skills**, **sees your world**, and **improves itself** — all running locally on your PC, for $0.

Say **"Ultron"**. Get a spoken answer in under a second. Free cloud models when online, local LLM when offline. Your data never leaves your machine. **It knows your voice** — answers only you, ignores the TV, videos, guests, and its own speakers.

[![Stars](https://img.shields.io/github/stars/harishmallipeddi06/Ultron?style=social)](https://github.com/harishmallipeddi06/Ultron/stargazers)
[![License](https://img.shields.io/badge/license-Apache%202.0-green)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.11%E2%80%933.13-blue)](pyproject.toml)
[![Local-first](https://img.shields.io/badge/local--first-127.0.0.1%20only-red)](#privacy--security)
[![Built on OpenJarvis](https://img.shields.io/badge/built%20on-OpenJarvis%20(Stanford)-8c1515)](https://github.com/open-jarvis/OpenJarvis)
[![Advanced AI](https://img.shields.io/badge/Advanced%20AI-Phases%200%E2%80%933%20Complete-ff6b35)](#advanced-ai--what-makes-this-ultron-unique)

[Quick start](#-quick-start) · [Free API keys](#-free-cloud-brain) · [Local LLM](#-local-llm-ollama) · [Advanced AI](#advanced-ai--what-makes-this-ultron-unique) · [Privacy](#privacy--security) · [Credits](#credits-openjarvis) · [Support](#support-ultron)

<img src="assets/ultron-demo.gif" alt="The Ultron neural orb moving through its states: idle, wake word, listening, thinking (easy, normal, hard), using a tool, speaking, done and error" width="560">

</div>

---

> **Standing on the shoulders of giants.** ULTRON is built on **[OpenJarvis](https://github.com/open-jarvis/OpenJarvis)**, the local-first personal AI framework by **Jon Saad-Falcon, Avanika Narayan and the team at Stanford's [Hazy Research](https://hazyresearch.stanford.edu/) and [Scaling Intelligence Lab](https://scalingintelligence.stanford.edu/)** ([paper](https://arxiv.org/abs/2605.17172) · [project site](https://openjarvis.stanford.edu/)). All core agent, memory, skills and eval machinery is theirs. ULTRON adds the voice assistant layer + **Advanced AI (Phases 0–3 Complete)**. Please go star **[their repo](https://github.com/open-jarvis/OpenJarvis)** too. Full credits [below](#credits-openjarvis).

---

## 🧠 Advanced AI — What Makes This ULTRON Unique

This isn't just another voice assistant. ULTRON includes a **full Advanced AI stack (Phases 0–3 complete)** that runs entirely on your machine — no cloud dependency, no subscription, no data leaving your PC.

| Capability | What It Does | Status |
|---|---|---|
| **Continuous Learning & Memory** | Episodic + Semantic fusion, nightly "dream cycle" consolidation, inverse RL preference learning from your approvals/denials/corrections | ✅ Phase 0 |
| **Hierarchical Planning (H0→H3)** | 4-horizon planner: H0 (immediate tool use) → H1 (session goals) → H2 (daily/weekly) → H3 (strategic), with verification & pre-computed contingencies | ✅ Phase 0 + 1.1 |
| **Autonomous Skill Acquisition** | Discovers patterns in your tool usage → synthesizes Python skills via LLM → tests → installs with versioning & rollback | ✅ Phase 0 + 1.5 |
| **Multi-Modal World Model** | Unified perception (screen via vision, audio via Whisper, system telemetry, active app), predictive state transitions, cross-modal grounding ("click that" → finds UI element → executes) | ✅ Phase 0 + 1.3 |
| **Self-Improvement Loops** | Evolutionary architecture search (tool sets, prompts, routing), genetic prompt evolution, model routing optimization — validated against regression suites | ✅ Phase 0 + 3 |
| **Autonomous Operation** | Automated skill pipeline (discover→synthesize→install at 2 AM), daily brief generation (7 AM), goal persistence (5 min), context-aware interruption with focus mode detection | ✅ Phase 2 |

**All Advanced AI modules live in `src/ultron/{memory,planning,skills,world_model,self_improvement,integration}/`** and integrate natively with the Ultron brain, tools, and safety systems.

---

## ✨ Features

### 🔐 Voice ID — It Only Listens to You
On first start, ULTRON asks you to read three short sentences and learns your voiceprint. After that, it ignores every other voice: TV, videos, guests, voice notes, its own speakers. The voiceprint is a small local file in `~/.openjarvis`, never uploaded. Say *"learn my voice"* to redo it, *"forget my voice"* to disable.

### 🎙️ Hands-Free Voice — Fully Offline
Offline "Ultron" wake word (openWakeWord) + faster-whisper speech-to-text on CPU. Deep metallic voice via Edge neural TTS (or fully offline Windows SAPI). **Zero audio leaves your PC** — only the transcribed text goes to the model.

### 🔴 Floating Orb + Holographic HUD
Always-on-top neural orb on your desktop, and a full-screen sci-fi HUD at `http://localhost:5173/ultron` with live transcript. The orb is a live WebGL2 dust cloud: ripples as you talk, folds tighter the harder it thinks, spins rings while tools run, pulses as it speaks. Open `/ultron?orbdemo` to tour every state.

### 🤖 Two Looks: Orb OR Humanoid Sentinel
Prefer a face? Switch to the **humanoid** — a full-screen Sentinel hologram that listens, thinks, and speaks with the same states. Say *"Ultron, humanoid mode"* / *"back to the orb"*, or pick in Settings → Look.

<img src="assets/ultron-looks.png" alt="The Ultron HUD side by side: the red neural orb on the left, the humanoid Sentinel hologram on the right" width="820">

### 🎯 Pilot Mode — ULTRON Drives Your PC
Say *"pilot mode"* (or press **PILOT** in the HUD), then command: *"open Calculator and add 12 and 30"*. A red AI cursor flies to each button and clicks it while you watch. Reuses open windows/tabs, asks "yes?" before risky actions, stops instantly on Esc×2 or mouse move. Windows only, free models.

<img src="assets/pilot-demo.gif" alt="Pilot mode: asked to add 12 and 30, then multiply 7 by 8, a red AI cursor clicks Calculator's buttons by itself and gets 42, then 56" width="600">

### ⚡ Sub-Second Instant Commands
Time, volume, media, brightness, lock, app launch — **~0.1 s, no model call**. Cloud replies stream sentence-by-sentence.

### 🆓 Free Cloud Brain — OmniRoute
NVIDIA Nemotron + OpenRouter `:free` models via [OmniRoute](https://github.com/cheaper-inference/OmniRoute) with automatic failover. Or skip OmniRoute and use Gemini, OpenAI, Claude, GLM, DeepSeek, or any OpenAI-compatible endpoint directly.

### 🏠 Local Fallback — Ollama
Any Ollama model (default `qwen3.5:2b`, runs on 4 GB GPU / CPU). Fully offline mode: just skip API keys.

### 🧰 Real Tools That Do Things
Weather, web search, reminders + morning brief, Google Calendar, Gmail (read + draft), memory, files, clipboard, media keys, open/close apps, browser automation, "what's on my screen" (local vision model).

### 📱 Telegram Bot
Text or voice notes in, voice replies out, locked to your chat only.

### 🛡️ Safety Built In
Secret/OTP/card redaction before cloud, approval gates on side effects, action log, CSRF + DNS-rebinding protection, localhost-only binding.

### 🧪 Full OpenJarvis Framework
Agents, skills, presets, memory backends, evals, learning loop — all via `ultron` CLI.

---

## 🏗️ Architecture — How It Fits Together

```
 you ──voice──▶ orb / HUD ──▶ ULTRON server (127.0.0.1:8000)
                                   │
                                   ├──▶ OmniRoute (127.0.0.1:20128) ──▶ NVIDIA Nemotron (free)
                                   │                                 └─▶ OpenRouter :free models
                                   ├──▶ Ollama (127.0.0.1:11434) ──▶ local fallback + vision
                                   └──▶ Advanced AI Modules
                                         ├── Memory: Vector Store + Knowledge Graph + Nightly Consolidation + Preference Learner
                                         ├── Planning: H0–H3 Hierarchical Planner + Contingency Engine + Adversarial Verifier
                                         ├── Skills: Discovery → Synthesis → Versioned Registry (install/uninstall/rollback)
                                         ├── World Model: Perception (screen+audio+system) + Predictor + Cross-Modal Grounding
                                         └── Self-Improvement: Architecture Search + Prompt Evolution + Model Routing (regression-validated)
```

**Everything listens on `127.0.0.1` only. Nothing is reachable from your network.**

---

## 📋 Requirements

| | |
|---|---|
| **OS** | Windows 10/11 (desktop orb + PC control). Server, CLI, HUD also run on macOS/Linux. |
| **Python** | 3.11 – 3.13 |
| **uv** | [Python package manager](https://docs.astral.sh/uv/getting-started/installation/) |
| **Node.js** | 22+ (HUD frontend + OmniRoute) |
| **Ollama** | [Local models](https://ollama.com/download) (optional but recommended) |
| **Rust** | Only for native extension (`--group desktop-native`) |
| **Microphone** | For voice |

---

## 🚀 Quick Start

> Non-interactive setup checklist: [`docs/getting-started/voice-assistant.md`](docs/getting-started/voice-assistant.md)

```bash
# 1. Clone your ULTRON
git clone https://github.com/harishmallipeddi06/Ultron.git
cd Ultron

# 2. Install Python deps (desktop + voice + browser + native)
uv sync --extra desktop --extra voice --extra ultron-desktop --extra browser --group desktop-native

# 3. Install HUD frontend
cd frontend && npm install && cd ..

# 4. (Optional) Drop --group desktop-native if no Rust — works fine, just slower
```

---

## 🏠 Local LLM (Ollama)

```bash
# 1. Install & start Ollama
#    https://ollama.com/download

# 2. Pull default fallback (~2 GB, runs on 4 GB VRAM or CPU)
ollama pull qwen3.5:2b

# 3. Verify
ollama run qwen3.5:2b "Say hi in five words"
```

**Want a different model?** Pull it and set `OMNIROUTE_LOCAL_FALLBACK=<model>` in your keys file (step 5). Same model used for screen reading unless `ULTRON_VISION_MODEL` is set.

**Fully offline?** Skip cloud keys. ULTRON answers from Ollama whenever OmniRoute is unreachable (~2–3 s first word on mid GPU vs <1 s cloud).

---

## ☁️ Free Cloud Brain

### Option A: OmniRoute (recommended — auto failover between free models)

```bash
npm install -g omniroute
omniroute --no-open
# Windows: set OMNIROUTE_SERVER_HOST=127.0.0.1 first (desktop app does this)
```

1. Open **http://127.0.0.1:20128**
2. Add **NVIDIA** provider (`nvapi-…` key from [build.nvidia.com](https://build.nvidia.com))
3. Add **OpenRouter** provider (`sk-or-…` key from [openrouter.ai](https://openrouter.ai)) — optional but recommended
4. Create combo named exactly **`ultron-free`** with models in order:
   1. NVIDIA Nemotron (lightning/nano first, bigger second)
   2. OpenRouter `:free` models
5. Keep client API-key auth **OFF** (local calls need no key)

> **Stable storage key:** Put `STORAGE_ENCRYPTION_KEY=<openssl rand -hex 32>` in `~/.omniroute/.env` or keys become unreadable after restart.

### Option B: Direct Provider (skip OmniRoute)

Put in your keys file:
```ini
ULTRON_PROVIDER=gemini
GEMINI_API_KEY=your-key
```

| Provider | Key | Default Model |
|---|---|---|
| `gemini` | `GEMINI_API_KEY` ([Google AI Studio](https://aistudio.google.com/apikey)) | `gemini-3.8-flash` |
| `openai` | `OPENAI_API_KEY` | `gpt-6-luna` |
| `claude` | `ANTHROPIC_API_KEY` | `claude-haiku-5-5` |
| `glm` | `ZAI_API_KEY` ([Z.ai](https://z.ai)) | `glm-5.3-flash` |
| `deepseek` | `DEEPSEEK_API_KEY` | `deepseek-chat` |
| `openrouter` | `OPENROUTER_API_KEY` | `nvidia/nemotron-3.5-lightning:free` |
| `nvidia` | `NVIDIA_API_KEY` | `nvidia/nemotron-3.5-lightning-30b-a3b` |
| `custom` | `ULTRON_API_KEY` + `ULTRON_API_BASE` | set `ULTRON_BRAIN_MODEL` |

---

## 🔑 Your Keys File

Create `~/.openjarvis/cloud-keys.env` (Windows: `C:\Users\<you>\.openjarvis\cloud-keys.env`). **Never committed — lives outside repo.**

```ini
# Cloud brain (also stored in OmniRoute if using it)
NVIDIA_API_KEY=nvapi-xxxxxxxx
OPENROUTER_API_KEY=sk-or-xxxxxxxx

# Your name — swapped in locally only, never sent to cloud
ULTRON_CREATOR=YourName

# Optional: Telegram bot (@BotFather)
TELEGRAM_BOT_TOKEN=

# Optional: Gmail (App password, not real password)
GMAIL_ADDRESS=
GMAIL_APP_PASSWORD=

# Optional: Google Calendar (Secret iCal URL)
GOOGLE_CALENDAR_ICS=

# Optional tuning
ULTRON_HOME_CITY=
OMNIROUTE_LOCAL_FALLBACK=qwen3.5:2b
```

Then set model in `~/.openjarvis/config.toml`:
```toml
[intelligence]
default_model = "ultron-free"
```

---

## ▶️ Run It

### Windows (desktop app — orb + tray + HUD)

```powershell
.venv\Scripts\pythonw.exe -m ultron.ultron_desktop --open
```

**Or double-click** `scripts/tools/start_ultron.bat` — starts OmniRoute + server hidden, shows tray icon + floating orb + opens HUD. Right-click orb/tray for options (mute mic, private offline voice, quit).

### Any OS (server + HUD in browser)

```bash
uv run ultron gui
# Then open http://localhost:5173/ultron
```

**Talk to it:** Say **"Ultron"**, then your question. Or click the core in the HUD.

> Only one listener runs at a time. HUD mic active → orb pauses. Close HUD mic → orb resumes in ~8 s.

---

## 🧠 Advanced AI — Usage

The Advanced AI modules run automatically in background schedulers. You can also drive them manually:

| Feature | Access |
|---|---|
| **Nightly consolidation** | Runs 03:00 local, or `ultron.consolidation.run_now()` |
| **Skill discovery** | `ultron.skills.discover_patterns(min_occurrences=3)` |
| **Skill synthesis** | `ultron.skills.synthesize_skill(name, description, trigger)` |
| **Skill install/list** | `ultron.skills.install_skill(path)`, `ultron.skills.list_skills()` |
| **Hierarchical planning** | Auto-used for complex goals; `ultron.planning.plan(goal, horizon)` |
| **World model sync** | `ultron.world_model.perceive_all()` captures screen+audio+system |
| **Grounding** | `ultron.world_model.resolve_reference("click that", perception)` |
| **Architecture search** | `ultron.self_improvement.run_generation(population=8)` |
| **Prompt evolution** | `ultron.self_improvement.evolve_prompts(generations=5)` |
| **Model routing** | `ultron.self_improvement.route_task(task_type)` |
| **Self-dev PR** | `ultron.self_improvement.create_self_dev_pr()` |

**Python imports:**
```python
from ultron.memory import VectorStore, KnowledgeGraph, ConsolidationEngine, PreferenceLearner
from ultron.planning import HierarchicalPlanner, ContingencyEngine, Verifier
from ultron.skills import SkillDiscovery, SkillSynthesis, SkillRegistry
from ultron.world_model import PerceptionEngine, StatePredictor, CrossModalGrounding
from ultron.self_improvement import ArchitectureSearch, PromptEvolution, ModelRouting
```

---

## 🔧 Troubleshooting

| Symptom | Fix |
|---|---|
| Orb ignores "Ultron" | HUD tab is listening (see note above), or wrong mic. Check `~/.openjarvis/desktop.log` for `Listening on …` / `Wake check:` |
| "Network error" opening HUD | Use `http://localhost:5173` (Vite binds IPv6), not `127.0.0.1` |
| Empty Nemotron replies | Leave `OMNIROUTE_REASONING` unset (default `none`) — reasoning mode hides thinking |
| Keys "expired" after restart | Set fixed `STORAGE_ENCRYPTION_KEY` in `~/.omniroute/.env`, re-enter keys once |
| Slow first local reply | Normal: model loads once (10–20 s), then stays warm |
| `ultron gui` won't start after update | Close any `ultron chat` window (locks `ultron.exe`), run `uv sync` again |

**Logs:** `~/.openjarvis/desktop.log` (orb), `~/.openjarvis/server.log` (server)

---

## 🔒 Privacy & Security

- **Local by default** — telemetry, leaderboards, update pings disabled. Only your chat text leaves (if cloud configured); fully local is one flag away.
- **Secrets redacted** — API keys, OTPs, card numbers stripped from tool results before any cloud call.
- **Your name stays local** — creator name inserted on your PC after reply returns.
- **Side effects need your "yes"** — email send, power actions, file moves, etc. held until you confirm.
- **Localhost only** — Origin + Host checks on every route (CSRF + DNS-rebinding protection).
- **Screen reading = local vision model** — screenshots never leave machine.
- **Advanced AI data** (memories, preferences, skills, world model) stays in `~/.openjarvis/` — SQLite + FAISS, never uploaded.

Full write-up: [SECURITY-ASSESSMENT.md](SECURITY-ASSESSMENT.md). Found a vuln? Open a **private security advisory** on GitHub, not a public issue.

---

## ⚙️ The Framework Underneath (OpenJarvis CLI)

```bash
uv run ultron                     # chat in terminal
uv run ultron init --preset deep-research --force
uv run ultron ask "Summarize this repo"
uv run ultron doctor              # check your setup
```

Presets (`morning-digest-*`, `deep-research`, `code-assistant`, `scheduled-monitor`, `chat-simple`), skills, memory, agents, evals, learning loop — documented in [`docs/`](docs/).

---

## 🤝 Contributing

```bash
uv sync --extra dev
uv run pytest tests/ -q
```

See [CONTRIBUTING.md](CONTRIBUTING.md). Good first issues: wake-word variants, instant commands, macOS/Linux orb, translations, voices, Advanced AI tests.

---

## 🗺️ Roadmap

- [x] **Advanced AI Phase 0:** Core modules (Memory, Planning, Skills, World Model, Self-Improvement)
- [x] **Advanced AI Phase 1:** Integration (Planner→Brain, Preferences→Approvals, Grounding→Voice/Desktop, Consolidation Scheduler, Skill Loader)
- [x] **Advanced AI Phase 2:** Autonomous Operation (Skill Pipeline, Daily Brief, Goal Persistence, Context-Aware Interruption)
- [x] **Advanced AI Phase 3:** Self-Improvement Loop (Self-Dev PRs, Model Routing, Prompt Evolution, Verifier Mining)
- [ ] One-click Windows installer
- [ ] macOS + Linux desktop orb
- [ ] Custom wake words from settings drawer
- [ ] ULTRON logo/artwork (assets still carry upstream branding)
- [ ] More free providers in default OmniRoute combo
- [ ] **Advanced AI Phase 4:** Platform & UX (plugin marketplace, mobile companion, orb theming)
- [ ] **Advanced AI Phase 5:** Hardening & Scale (encryption, TPM keys, signed skills, GDPR export, multi-device sync)

---

## ❓ FAQ

**Is it really free?** Yes. NVIDIA + OpenRouter free tiers, Ollama free/local. No credit card ever needed.

**Needs GPU?** No. STT runs on CPU. 4 GB GPU speeds local model; without it, Ollama runs on CPU.

**Is my voice sent to cloud?** No. Wake word + STT run locally. Only transcribed text goes to cloud (if configured).

**Why "ULTRON"?** Villain-red take on the personal assistant. `openjarvis` import name kept for clean upstream merges.

**What's different from original OpenUltron?** See [Advanced AI](#advanced-ai--what-makes-this-ultron-unique) — continuous learning, hierarchical planning, autonomous skills, multi-modal world model, self-improvement loops are all new in this fork.

---

<div align="center">

**If ULTRON is useful to you, a ⭐ helps others find it.**

[![Star History](https://api.star-history.com/svg?repos=harishmallipeddi06/Ultron&type=Date)](https://star-history.com/#harishmallipeddi06/Ultron&Date)

</div>

---

## ☕ Support ULTRON

ULTRON is free and always will be. A ⭐ on GitHub helps others find it; a coffee (or chai, tea, café…) keeps its one human building it.

<div align="center">

| From India · UPI | Outside India · USDT (ERC-20) |
| :---: | :---: |
| <img src="assets/donate-upi.png" alt="UPI QR code" width="180"> | <img src="assets/donate-usdt-erc20.png" alt="QR code for the USDT (ERC-20) donation address" width="180"> |
| Scan with any UPI app · a chai or coffee ☕ | `0x0FCC9898c5b9a3AC2961a05bAcd983405F3Bc584` |

</div>

> **Send only USDT or ETH on Ethereum (ERC-20) to the crypto address.** Tokens sent on other networks (Tron/TRC-20, BNB/BEP-20, etc.) cannot be recovered.

> **Note:** Replace `assets/donate-upi.png` and `assets/donate-usdt-erc20.png` with your new QR code images when ready.

### Early Access for Supporters

New features reach supporters first, then free for everyone ~6 weeks later. Nothing working today will ever be locked.

1. Support ULTRON any way above (GitHub Sponsors coming soon)
2. Email **ultron.supporters@gmail.com** with your desired key name + how you supported (UPI note / tx ID)
3. Paste key into **Settings → Supporter**

One-time $9 / ₹499+ = lifetime key. Checked offline: no account, no tracking.

### Hall of Fame

The people who keep ULTRON going. Supported it? Put your name/handle in the UPI note, or say hi in [Discussions](https://github.com/harishmallipeddi06/Ultron/discussions) — you'll be listed here (with your OK).

- *Your name could be first.* ✨

---

## 🙏 Credits: OpenJarvis

ULTRON would not exist without **[OpenJarvis](https://github.com/open-jarvis/OpenJarvis)**, created by the **[open-jarvis](https://github.com/open-jarvis)** organization at Stanford's **[Hazy Research](https://hazyresearch.stanford.edu/)** and **[Scaling Intelligence Lab](https://scalingintelligence.stanford.edu/)** ([Stanford SAIL](https://ai.stanford.edu/)), part of the [Intelligence Per Watt](https://www.intelligence-per-watt.ai/) initiative.

**OpenJarvis authors:** Jon Saad-Falcon, Avanika Narayan, Robby Manihani, Tanvir Bhathal, Herumb Shandilya, Hakki Orhun Akengin, Gabriel Bo, Andrew Park, Matthew Hart, Caia Costello, Chuan Li, Christopher Ré, Azalia Mirhoseini.

**From OpenJarvis:** framework (engines: Ollama, vLLM, cloud), agents, tools/registries, memory/storage, skills, connectors, channels, presets, eval suite, learning loop, Rust security crates, CLI, base web/desktop UI.

**ULTRON adds:** voice layer (desktop orb/tray, offline "Ultron" wake word, holographic HUD), OmniRoute free-model engine with local fallback, assistant brain & tools (PC, browser, desktop control, reminders, calendar, Gmail, screen reading), ULTRON voice, Telegram voice notes, secret redaction, telemetry removal.

**This fork adds (Advanced AI Phases 0–3):** continuous memory consolidation with inverse RL preference learning, 4-horizon hierarchical planner with verification & contingencies, autonomous skill discovery → synthesis → versioned registry with hot-reload, multi-modal perception (screen+audio+system) with predictive world model & cross-modal grounding, evolutionary architecture search & prompt evolution for self-improvement, automated self-dev PR creation, bandit-based model routing, verifier failure mining for contingency coverage.

ULTRON is a derivative work under [Apache License 2.0](LICENSE); original copyright kept, attribution in [NOTICE](NOTICE). Project site: [openjarvis.stanford.edu](https://openjarvis.stanford.edu/). For research, cite the original paper:

```bibtex
@misc{saadfalcon2026openjarvispersonalaipersonal,
      title={OpenJarvis: Personal AI, On Personal Devices},
      author={Jon Saad-Falcon and Avanika Narayan and Robby Manihani and Tanvir Bhathal and Herumb Shandilya and Hakki Orhun Akengin and Gabriel Bo and Andrew Park and Matthew Hart and Caia Costello and Chuan Li and Christopher Ré and Azalia Mirhoseini},
      year={2026},
      eprint={2605.17172},
      archivePrefix={arXiv},
      primaryClass={cs.LG},
      url={https://arxiv.org/abs/2605.17172},
}
```

Voice ID uses [WeSpeaker](https://github.com/wenet-e2e/wespeaker) ResNet34 speaker model (VoxCeleb, [model](https://huggingface.co/Wespeaker/wespeaker-voxceleb-resnet34-LM), CC BY 4.0), local via onnxruntime.

ULTRON is independent — not affiliated with or endorsed by OpenJarvis authors, NVIDIA, OpenRouter, or OmniRoute.

## License

[Apache 2.0](LICENSE)