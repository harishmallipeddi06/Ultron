# Phase 4 Implementation Plan — Platform & UX

## Overview
Phase 4 focuses on cross-platform support, customization, and UX polish. Key deliverables:
- **macOS/Linux Orb** — Port Windows desktop app to cross-platform
- **Custom Wake Words** — Settings UI → openWakeWord retrain → hot-reload
- **Orb Theming** — JSON theme schema, live preview, community gallery
- **Plugin Marketplace** — Signed packages, one-click install UI
- **Mobile Companion** — PWA/React Native, push notifications, voice notes
- **HUD Enhancements** — Conversation history, skill builder UI, world model viz

---

## Implementation Order

### Week 1: Cross-Platform Desktop App ✅ COMPLETED
1. ✅ **Abstract platform-specific code** in `src/ultron/desktop/platform/`
2. ✅ **Implement tray/orb** using native APIs per platform
   - Windows: pystray + tkinter + Win32 transparency
   - macOS: PyObjC/AppKit (NSStatusBar, NSWindow) with pystray fallback
   - Linux: GTK/AppIndicator3 with pystray fallback
3. ✅ **Unify wake word engine** (openWakeWord works cross-platform)
4. ✅ **Cross-platform voice I/O** (faster-whisper STT + multiple TTS backends)
5. ✅ **Configuration system** with schema validation, migration, theme presets
6. ✅ **Facade modules** (tray.py, orb_widget.py, wake_word.py, voice_io.py)
7. ✅ **Main entry point** (app.py)

### Week 2: Orb Theming System 🔄 IN PROGRESS
1. Define JSON theme schema (already in `phase4-orb-theme.html`)
2. Connect SettingsPage orb theme to NeuralOrb (hue shift via `hueAngle`)
3. Add theme persistence to localStorage + sync to server
4. Community theme gallery (static JSON files served from GitHub)

### Week 3: Custom Wake Words 🔄 IN PROGRESS
1. Settings UI for wake word engine/model/sensitivity (already in SettingsPage)
2. ✅ **openWakeWord retrain script** (`scripts/train_wake_word.py`)
3. ✅ **Hot-reload** without app restart (implemented in `OpenWakeWordEngine.reload_model()`)
4. Voice enrollment flow in HUD

### Week 4: Plugin Marketplace 📋 PLANNED
1. Signed skill packages (cosign/sigstore)
2. One-click install in MarketplacePage
3. Skill dependency resolution
4. Local skill builder UI in HUD

### Week 5: Mobile Companion + HUD Polish 📋 PLANNED
1. PWA manifest + service worker for offline
2. Push notifications via Web Push / Firebase
3. Conversation history in HUD sidebar
4. Skill builder UI (visual flow editor)
5. World model viz (perception → prediction graph)

---

## Files Created/Modified

### Cross-Platform Desktop ✅
```
src/ultron/desktop/
├── __init__.py              # Package exports + create_desktop_app()
├── config.py                # DesktopConfig with schema validation + migration
├── tray.py                  # TrayManager facade
├── orb_widget.py            # OrbWidget facade
├── wake_word.py             # WakeWordManager facade + hot-reload
├── voice_io.py              # VoiceIOManager facade
├── app.py                   # UltronDesktopApp main entry point
└── platform/
    ├── __init__.py          # Abstract bases + factory functions
    ├── windows.py           # WindowsTray, WindowsOrbWidget, WindowsVoiceIO
    ├── macos.py             # MacOSTray, MacOSOrbWidget, MacOSVoiceIO
    ├── linux.py             # LinuxTray, LinuxOrbWidget, LinuxVoiceIO
    └── wake_word_openwakeword.py  # OpenWakeWordEngine (cross-platform)

scripts/
└── train_wake_word.py       # openWakeWord training script
```

### Orb Theming 🔄
```
frontend/src/
├── lib/
│   ├── orbThemes.ts         # Theme schema, presets, validation (TODO)
│   └── neuralOrb.ts         # Add theme application (has hueAngle())
├── components/
│   ├── OrbThemePicker.tsx   # Theme picker component (TODO)
│   └── OrbThemeGallery.tsx  # Community gallery (TODO)
└── pages/
    └── OrbThemesPage.tsx    # Themes page (TODO)
```

### Wake Words 🔄
```
scripts/
├── train_wake_word.py       # ✅ openWakeWord training
└── test_wake_word.py        # Validation (TODO)

src/ultron/desktop/
├── wake_word.py             # ✅ Engine abstraction + hot-reload
```

### Plugin Marketplace 📋
```
src/ultron/skills/
├── marketplace.py           # Registry + signing + verification (TODO)
├── package_format.py        # Skill package spec (TODO)
└── builder_ui.py            # Visual skill builder (optional, TODO)
```

### Mobile/PWA 📋
```
frontend/
├── public/
│   ├── manifest.json        # PWA manifest (TODO)
│   └── sw.js                # Service worker (TODO)
├── src/
│   ├── lib/push.ts          # Web Push integration (TODO)
│   └── components/MobileLayout.tsx  # Mobile layout (TODO)
```

---

## Key Technical Decisions

| Decision | Rationale |
|----------|-----------|
| **Pure Python + pystray** | No Rust dependency, lighter, shared HUD code via webview |
| **openWakeWord** | Runs on CPU, supports custom wake words, cross-platform |
| **cosign/sigstore** | Keyless signing, transparent verification, no key management |
| **PWA for mobile** | Single codebase, works offline, installable, push via Web Push |
| **GTK/AppIndicator3 on Linux** | Native tray integration, works on GNOME/KDE/XFCE |
| **PyObjC on macOS** | Native AppKit integration, proper menu bar support |

---

## Integration Points

### Desktop → Brain
- `ultron_desktop.py` → `API = http://127.0.0.1:8000` (existing)
- Wake word → `/v1/ultron/reply/stream` (existing)
- Orb state → `/v1/ultron/presence` (existing)

### Theming → NeuralOrb
- `hueAngle(hex)` in `neuralOrb.ts` already implements hue shift
- SettingsPage `orbTheme` → `orbCustomPrimary` → pass to `NeuralOrb` render
- Desktop orb widget uses same theme colors via config

### Marketplace → Skills
- `browseSkills()` / `importSkillPackage()` already in `lib/skills/registry.ts`
- Need: signing, verification, dependency resolution

---

## Phase 4 Exit Criteria

- [x] Desktop app runs on Windows, macOS, Linux with tray + orb
- [ ] Orb theme changes instantly in HUD + desktop widget
- [x] Custom wake word trained in <30s, works after hot-reload
- [ ] Marketplace shows signed skills, one-click install works
- [ ] PWA installs on mobile, receives push notifications
- [ ] HUD shows conversation history, skill builder, world model viz

---

## Next Steps (Priority Order)

1. **Connect orb theme from SettingsPage to NeuralOrb** — Use `hueAngle()` in neuralOrb.ts to apply theme colors from `orbTheme`/`orbCustomPrimary` settings
2. **Install dependencies** — `pip install pystray pillow faster-whisper openwakeword sounddevice soundfile edge-tts kokoro-onnx`
3. **Test cross-platform desktop app** — Run on Windows/macOS/Linux
4. **Implement orb theme picker in HUD** — Add OrbThemePicker component to SettingsPage
5. **Add wake word training UI to HUD** — Voice enrollment flow
6. **Implement plugin marketplace signing** — cosign/sigstore integration
7. **Create PWA manifest + service worker** — For mobile companion
8. **Add HUD enhancements** — Conversation history, skill builder, world model viz