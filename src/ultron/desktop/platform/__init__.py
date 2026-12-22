"""Platform-specific implementations for desktop app."""

from __future__ import annotations

import sys
from abc import ABC, abstractmethod
from typing import Callable, Optional

from ultron.desktop.config import DesktopConfig


class PlatformTray(ABC):
    """Abstract system tray implementation."""

    @abstractmethod
    def __init__(self, config: DesktopConfig, on_click: Callable[[], None], on_quit: Callable[[], None]):
        pass

    @abstractmethod
    def run(self) -> None:
        """Start the tray event loop (blocking)."""
        pass

    @abstractmethod
    def stop(self) -> None:
        """Stop the tray."""
        pass

    @abstractmethod
    def set_icon(self, icon_path: str, tooltip: str) -> None:
        """Update tray icon and tooltip."""
        pass

    @abstractmethod
    def set_menu(self, items: list[tuple[str, Callable[[], None], bool]]) -> None:
        """Update menu items: [(label, callback, enabled), ...]."""
        pass

    @abstractmethod
    def show_notification(self, title: str, message: str) -> None:
        """Show a system notification."""
        pass


class PlatformOrbWidget(ABC):
    """Abstract floating orb widget."""

    @abstractmethod
    def __init__(self, config: DesktopConfig, get_state: Callable[[], str]):
        pass

    @abstractmethod
    def show(self) -> None:
        pass

    @abstractmethod
    def hide(self) -> None:
        pass

    @abstractmethod
    def set_position(self, x: int, y: int) -> None:
        pass

    @abstractmethod
    def set_size(self, size: int) -> None:
        pass

    @abstractmethod
    def update_state(self, state: str) -> None:
        pass


class PlatformWakeWord(ABC):
    """Abstract wake word engine."""

    @abstractmethod
    def __init__(self, config: DesktopConfig):
        pass

    @abstractmethod
    def start(self, on_wake: Callable[[], None]) -> None:
        """Start listening for wake word."""
        pass

    @abstractmethod
    def stop(self) -> None:
        pass

    @abstractmethod
    def reload_model(self) -> None:
        """Hot-reload model after training."""
        pass


class PlatformVoiceIO(ABC):
    """Abstract voice I/O (STT + TTS)."""

    @abstractmethod
    def __init__(self, config: DesktopConfig):
        pass

    @abstractmethod
    def transcribe(self, audio_data: bytes) -> str:
        """Transcribe audio to text."""
        pass

    @abstractmethod
    def speak(self, text: str) -> None:
        """Speak text (blocking)."""
        pass

    @abstractmethod
    def stop_speaking(self) -> None:
        """Stop current speech."""
        pass


# Import platform implementations to register them (after base classes to avoid circular imports)
from . import windows, macos, linux, wake_word_openwakeword  # noqa: F401


def get_platform() -> str:
    """Get current platform identifier."""
    if sys.platform == "win32":
        return "windows"
    elif sys.platform == "darwin":
        return "macos"
    elif sys.platform.startswith("linux"):
        return "linux"
    return "unknown"


def create_tray(config: DesktopConfig, on_click: Callable[[], None], on_quit: Callable[[], None]) -> PlatformTray:
    """Factory for platform-specific tray."""
    platform = get_platform()
    if platform == "windows":
        from .windows import WindowsTray
        return WindowsTray(config, on_click, on_quit)
    elif platform == "macos":
        from .macos import MacOSTray
        return MacOSTray(config, on_click, on_quit)
    elif platform == "linux":
        from .linux import LinuxTray
        return LinuxTray(config, on_click, on_quit)
    raise RuntimeError(f"No tray implementation for platform: {platform}")


def create_orb_widget(config: DesktopConfig, get_state: Callable[[], str]) -> PlatformOrbWidget:
    """Factory for platform-specific orb widget."""
    platform = get_platform()
    if platform == "windows":
        from .windows import WindowsOrbWidget
        return WindowsOrbWidget(config, get_state)
    elif platform == "macos":
        from .macos import MacOSOrbWidget
        return MacOSOrbWidget(config, get_state)
    elif platform == "linux":
        from .linux import LinuxOrbWidget
        return LinuxOrbWidget(config, get_state)
    raise RuntimeError(f"No orb widget implementation for platform: {platform}")


def create_wake_word(config: DesktopConfig) -> PlatformWakeWord:
    """Factory for platform-specific wake word engine."""
    # openWakeWord works cross-platform, so use it everywhere
    from .wake_word_openwakeword import OpenWakeWordEngine
    return OpenWakeWordEngine(config)


def create_voice_io(config: DesktopConfig) -> PlatformVoiceIO:
    """Factory for platform-specific voice I/O."""
    platform = get_platform()
    if platform == "windows":
        from .windows import WindowsVoiceIO
        return WindowsVoiceIO(config)
    elif platform == "macos":
        from .macos import MacOSVoiceIO
        return MacOSVoiceIO(config)
    elif platform == "linux":
        from .linux import LinuxVoiceIO
        return LinuxVoiceIO(config)
    raise RuntimeError(f"No voice I/O implementation for platform: {platform}")