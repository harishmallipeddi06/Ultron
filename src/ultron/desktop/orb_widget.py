"""Floating orb widget facade - uses platform-specific implementation."""

from __future__ import annotations

from ultron.desktop.config import DesktopConfig
from ultron.desktop.platform import create_orb_widget, PlatformOrbWidget


class OrbWidget:
    """High-level orb widget manager that delegates to platform implementation."""

    def __init__(self, config: DesktopConfig, get_state: callable):
        self.config = config
        self._widget: PlatformOrbWidget | None = None
        self._get_state = get_state

    def show(self) -> None:
        """Show the orb widget."""
        if not self.config.show_orb_widget:
            return
        self._widget = create_orb_widget(self.config, self._get_state)
        self._widget.show()

    def hide(self) -> None:
        """Hide the orb widget."""
        if self._widget:
            self._widget.hide()
            self._widget = None

    def set_position(self, x: int, y: int) -> None:
        """Set widget position."""
        if self._widget:
            self._widget.set_position(x, y)

    def set_size(self, size: int) -> None:
        """Set widget size."""
        if self._widget:
            self._widget.set_size(size)

    def update_state(self, state: str) -> None:
        """Update widget state for animation."""
        if self._widget:
            self._widget.update_state(state)

    def on_click(self) -> None:
        """Handle click - open HUD."""
        if self._widget:
            self._widget.on_click()

    @property
    def is_visible(self) -> bool:
        return self._widget is not None