"""Desktop app configuration with JSON schema validation."""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any, Literal

from ultron.core.paths import get_config_dir

log = logging.getLogger("ultron.desktop.config")

CONFIG_DIR = get_config_dir()
CONFIG_PATH = CONFIG_DIR / "desktop.json"
SCHEMA_VERSION = 2


@dataclass
class DesktopConfig:
    """Desktop app configuration."""

    # Schema
    schema_version: int = SCHEMA_VERSION

    # Tray / orb
    show_tray: bool = True
    show_orb_widget: bool = True
    orb_widget_position: tuple[int, int] | None = None
    orb_widget_size: int = 96

    # Wake word
    wake_word_enabled: bool = True
    wake_word_engine: Literal["openwakeword", "vosk", "sphinx"] = "openwakeword"
    wake_word_model: Literal["default", "small", "medium", "large"] = "default"
    wake_word_model_path: str = ""  # Path to custom trained .onnx model
    wake_word_sensitivity: float = 0.7
    wake_word_phrases: list[str] = field(default_factory=lambda: ["ultron"])

    # Voice I/O
    stt_engine: Literal["faster-whisper", "vosk", "browser"] = "faster-whisper"
    stt_model: str = "base.en"
    tts_engine: Literal["kokoro", "edge", "sapi", "browser"] = "kokoro"
    tts_voice: str = ""  # Empty = default

    # Audio
    input_device: str = ""  # Empty = default
    output_device: str = ""  # Empty = default
    sample_rate: int = 16000
    vad_threshold: float = 0.5
    follow_up_seconds: float = 8.0
    pause_threshold: float = 1.1

    # Behavior
    listening_enabled: bool = True
    private_voice: bool = False  # Use offline TTS
    auto_start: bool = False
    minimize_to_tray: bool = True
    start_on_login: bool = False

    # Server connection
    api_url: str = "http://127.0.0.1:8000"
    api_key: str = ""
    hud_port: int = 5173

    # Theme (synced with HUD)
    orb_theme: Literal["ultron-red", "ultron-blue", "ultron-green", "custom"] = "ultron-red"
    orb_custom_primary: str = "#ff1a1a"
    orb_custom_secondary: str = "#cc0000"
    orb_custom_accent: str = "#ff6600"

    # Advanced
    log_level: str = "INFO"
    debug_mode: bool = False

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        data = asdict(self)
        # Convert tuples to lists
        if data.get("orb_widget_position"):
            data["orb_widget_position"] = list(data["orb_widget_position"])
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "DesktopConfig":
        """Create from dictionary."""
        # Convert lists back to tuples
        if data.get("orb_widget_position"):
            data["orb_widget_position"] = tuple(data["orb_widget_position"])
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})

    def validate(self) -> list[str]:
        """Validate config, return list of errors."""
        errors = []
        if not 0.0 <= self.wake_word_sensitivity <= 1.0:
            errors.append("wake_word_sensitivity must be between 0.0 and 1.0")
        if self.orb_widget_size < 48 or self.orb_widget_size > 256:
            errors.append("orb_widget_size must be between 48 and 256")
        if self.follow_up_seconds < 1.0 or self.follow_up_seconds > 60.0:
            errors.append("follow_up_seconds must be between 1 and 60")
        return errors


_DEFAULTS = DesktopConfig()


def load_config() -> DesktopConfig:
    """Load configuration from disk."""
    try:
        if CONFIG_PATH.exists():
            data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            # Handle migration from v1
            if data.get("schema_version", 1) < SCHEMA_VERSION:
                log.info("Migrating desktop config from v%s to v%s", data.get("schema_version", 1), SCHEMA_VERSION)
                data = _migrate_config(data)
            config = DesktopConfig.from_dict(data)
            errors = config.validate()
            if errors:
                log.warning("Config validation errors: %s", errors)
            return config
    except (OSError, json.JSONDecodeError) as e:
        log.warning("Failed to load desktop config: %s", e)
    return _DEFAULTS


def save_config(config: DesktopConfig) -> None:
    """Save configuration to disk."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    errors = config.validate()
    if errors:
        raise ValueError(f"Invalid config: {errors}")
    CONFIG_PATH.write_text(json.dumps(config.to_dict(), indent=1), encoding="utf-8")
    log.debug("Saved desktop config to %s", CONFIG_PATH)


def _migrate_config(data: dict[str, Any]) -> dict[str, Any]:
    """Migrate config from older schema versions."""
    # v1 -> v2: Add new fields with defaults
    defaults = _DEFAULTS.to_dict()
    for key, value in defaults.items():
        if key not in data:
            data[key] = value
    data["schema_version"] = SCHEMA_VERSION
    return data


def get_orb_theme_colors(config: DesktopConfig) -> dict[str, str]:
    """Get orb theme colors for the current config."""
    presets = {
        "ultron-red": {"primary": "#ff1a1a", "secondary": "#cc0000", "accent": "#ff6600"},
        "ultron-blue": {"primary": "#0066ff", "secondary": "#0044cc", "accent": "#0099ff"},
        "ultron-green": {"primary": "#00ff88", "secondary": "#00cc66", "accent": "#66ff33"},
    }
    if config.orb_theme == "custom":
        return {
            "primary": config.orb_custom_primary,
            "secondary": config.orb_custom_secondary,
            "accent": config.orb_custom_accent,
        }
    return presets.get(config.orb_theme, presets["ultron-red"])