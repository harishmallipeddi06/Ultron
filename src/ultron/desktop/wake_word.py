"""Wake word detection facade - uses platform-specific implementation."""

from __future__ import annotations

import logging
import threading
from typing import Callable, Optional

from ultron.desktop.config import DesktopConfig
from ultron.desktop.platform import create_wake_word, PlatformWakeWord

log = logging.getLogger("ultron.desktop.wake_word")


class WakeWordManager:
    """High-level wake word manager that delegates to platform implementation."""

    def __init__(
        self,
        config: DesktopConfig,
        on_wake: Callable[[], None],
        on_error: Callable[[Exception], None] | None = None,
    ):
        self.config = config
        self._on_wake = on_wake
        self._on_error = on_error
        self._engine: PlatformWakeWord | None = None
        self._thread: threading.Thread | None = None
        self._running = False

    def start(self) -> None:
        """Start wake word detection."""
        if not self.config.wake_word_enabled:
            log.info("Wake word detection disabled in config")
            return

        self._engine = create_wake_word(self.config)
        self._running = True

        def run():
            try:
                self._engine.start(self._on_wake)
            except Exception as e:
                log.error("Wake word engine error: %s", e)
                if self._on_error:
                    self._on_error(e)

        self._thread = threading.Thread(target=run, daemon=True)
        self._thread.start()
        log.info("Wake word detection started (engine: %s)", self.config.wake_word_engine)

    def stop(self) -> None:
        """Stop wake word detection."""
        self._running = False
        if self._engine:
            self._engine.stop()
            self._engine = None
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2)
        log.info("Wake word detection stopped")

    def set_sensitivity(self, sensitivity: float) -> None:
        """Update wake word sensitivity."""
        self.config.wake_word_sensitivity = max(0.1, min(1.0, sensitivity))
        if self._engine:
            self._engine.set_sensitivity(self.config.wake_word_sensitivity)

    def set_engine(self, engine: str) -> None:
        """Change wake word engine (requires restart)."""
        self.config.wake_word_engine = engine
        if self._running:
            self.stop()
            self.start()

    def reload_model(self) -> None:
        """Hot-reload the wake word model after training."""
        if self._engine and hasattr(self._engine, 'reload_model'):
            self._engine.reload_model()
            log.info("Wake word model hot-reloaded")
        else:
            log.warning("Wake word engine does not support hot-reload")

    @property
    def is_running(self) -> bool:
        return self._running and self._engine is not None