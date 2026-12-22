"""Ultron Desktop App - Main entry point for the cross-platform desktop application."""

from __future__ import annotations

import logging
import signal
import sys
import threading
from typing import Optional

from ultron.desktop import (
    DesktopConfig,
    load_config,
    save_config,
    create_desktop_app,
    TrayManager,
    OrbWidget,
    WakeWordManager,
    VoiceIOManager,
)

log = logging.getLogger("ultron.desktop.app")


class UltronDesktopApp:
    """Main desktop application coordinator."""

    def __init__(self, config: Optional[DesktopConfig] = None):
        self.config = config or load_config()
        self._tray: Optional[TrayManager] = None
        self._orb: Optional[OrbWidget] = None
        self._wake_word: Optional[WakeWordManager] = None
        self._voice_io: Optional[VoiceIOManager] = None
        self._running = False
        self._shutdown_event = threading.Event()

    def start(self) -> None:
        """Start all desktop components."""
        log.info("Starting Ultron Desktop App...")

        # Create components
        def on_hud_open():
            log.info("Opening HUD...")
            self._open_hud()

        def on_quit():
            log.info("Quit requested from tray")
            self.stop()

        self._tray, self._orb, self._wake_word, self._voice_io = create_desktop_app(
            self.config, on_hud_open, on_quit
        )

        # Show orb widget if enabled
        if self.config.show_orb_widget:
            self._orb.show()

        # Start wake word detection if enabled
        if self.config.wake_word_enabled:
            self._wake_word.start()

        # Start tray (this blocks on some platforms)
        if self._tray:
            # Run tray in background thread on platforms where it blocks
            import sys
            if sys.platform != "darwin":  # macOS AppKit runs on main thread
                tray_thread = threading.Thread(target=self._tray.start, daemon=True)
                tray_thread.start()
            else:
                self._tray.start()

        self._running = True
        log.info("Ultron Desktop App started")

        # Setup signal handlers
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)

    def _signal_handler(self, signum, frame):
        log.info("Received signal %d, shutting down...", signum)
        self.stop()

    def _open_hud(self) -> None:
        """Open the HUD in default browser."""
        import webbrowser
        try:
            url = f"http://localhost:{self.config.hud_port}/ultron?app=1"
            webbrowser.open(url)
        except Exception as e:
            log.warning("Failed to open HUD: %s", e)

    def stop(self) -> None:
        """Stop all desktop components."""
        if not self._running:
            return

        log.info("Stopping Ultron Desktop App...")
        self._running = False

        if self._wake_word:
            self._wake_word.stop()

        if self._voice_io:
            self._voice_io.stop()

        if self._orb:
            self._orb.hide()

        if self._tray:
            self._tray.stop()

        self._shutdown_event.set()
        log.info("Ultron Desktop App stopped")

    def wait(self) -> None:
        """Wait for shutdown signal."""
        self._shutdown_event.wait()

    def update_config(self, config: DesktopConfig) -> None:
        """Update configuration and apply changes."""
        self.config = config
        save_config(config)

        # Apply orb widget changes
        if self._orb:
            if config.show_orb_widget and not self._orb.is_visible:
                self._orb.show()
            elif not config.show_orb_widget and self._orb.is_visible:
                self._orb.hide()

        # Apply wake word changes
        if self._wake_word:
            if config.wake_word_enabled and not self._wake_word.is_running:
                self._wake_word.start()
            elif not config.wake_word_enabled and self._wake_word.is_running:
                self._wake_word.stop()

    def get_status(self) -> dict:
        """Get current app status."""
        return {
            "running": self._running,
            "tray": self._tray.is_running if self._tray else False,
            "orb_visible": self._orb.is_visible if self._orb else False,
            "wake_word_running": self._wake_word.is_running if self._wake_word else False,
            "voice_io_running": self._voice_io.is_running if self._voice_io else False,
        }


def main():
    """Main entry point."""
    # Setup logging
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    # Load config
    config = load_config()

    # Create and start app
    app = UltronDesktopApp(config)

    try:
        app.start()
        app.wait()
    except KeyboardInterrupt:
        pass
    finally:
        app.stop()


if __name__ == "__main__":
    main()