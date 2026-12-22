"""Ultron Desktop — Cross-platform background app with tray, orb widget, and wake word."""

from __future__ import annotations

from .config import DesktopConfig, load_config, save_config
from .tray import TrayManager
from .orb_widget import OrbWidget
from .wake_word import WakeWordManager
from .voice_io import VoiceIOManager

__all__ = [
    "DesktopConfig",
    "load_config",
    "save_config",
    "TrayManager",
    "OrbWidget",
    "WakeWordManager",
    "VoiceIOManager",
]


def create_desktop_app(config: DesktopConfig, on_hud_open: callable, on_quit: callable) -> tuple[TrayManager, OrbWidget, WakeWordManager, VoiceIOManager]:
    """Create all desktop components."""
    tray = TrayManager(config, on_hud_open, on_quit)

    def get_orb_state() -> str:
        # This will be connected to the actual brain state
        return "idle"

    orb = OrbWidget(config, get_orb_state)

    def on_wake():
        # Trigger voice interaction
        log = __import__("logging").getLogger("ultron.desktop")
        log.info("Wake word detected!")
        # TODO: Connect to voice_io.start_listening()

    wake_word = WakeWordManager(config, on_wake)

    def on_transcript(text: str):
        log = __import__("logging").getLogger("ultron.desktop")
        log.info("Transcript: %s", text)
        # TODO: Send to ultron brain

    def on_voice_error(e: Exception):
        log = __import__("logging").getLogger("ultron.desktop")
        log.error("Voice error: %s", e)

    voice_io = VoiceIOManager(config, on_transcript, on_voice_error)

    return tray, orb, wake_word, voice_io