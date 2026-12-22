"""System tray facade - uses platform-specific implementation."""

from __future__ import annotations

from ultron.desktop.config import DesktopConfig
from ultron.desktop.platform import create_tray, PlatformTray


class TrayManager:
    """High-level tray manager that delegates to platform implementation."""

    def __init__(self, config: DesktopConfig, on_click: callable, on_quit: callable):
        self.config = config
        self._tray: PlatformTray | None = None
        self._on_click = on_click
        self._on_quit = on_quit

    def start(self) -> None:
        """Start the system tray."""
        self._tray = create_tray(self.config, self._on_click, self._on_quit)
        self._tray.run()

    def stop(self) -> None:
        """Stop the system tray."""
        if self._tray:
            self._tray.stop()
            self._tray = None

    def set_icon(self, icon_path: str, tooltip: str = "Ultron") -> None:
        """Update tray icon and tooltip."""
        if self._tray:
            self._tray.set_icon(icon_path, tooltip)

    def set_menu(self, items: list[tuple[str, callable, bool]]) -> None:
        """Update menu items."""
        if self._tray:
            self._tray.set_menu(items)

    def show_notification(self, title: str, message: str) -> None:
        """Show system notification."""
        if self._tray:
            self._tray.show_notification(title, message)

    @property
    def is_running(self) -> bool:
        return self._tray is not None