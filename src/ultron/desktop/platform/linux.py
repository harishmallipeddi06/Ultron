"""Linux-specific implementations using DBus, X11/Wayland, and GTK/Qt."""

from __future__ import annotations

import logging
import os
import subprocess
import threading
import time
from typing import Callable, Optional

try:
    import pystray
    from PIL import Image, ImageDraw
    PYSTRAY_AVAILABLE = True
except ImportError:
    PYSTRAY_AVAILABLE = False

try:
    import gi
    gi.require_version("Gtk", "3.0")
    gi.require_version("AppIndicator3", "0.1")
    from gi.repository import Gtk, Gdk, GLib, AppIndicator3
    GTK_AVAILABLE = True
except ImportError:
    GTK_AVAILABLE = False

try:
    from Xlib import display, X
    XLIB_AVAILABLE = True
except ImportError:
    XLIB_AVAILABLE = False

from ultron.desktop.config import DesktopConfig, get_orb_theme_colors
from ultron.desktop.platform import PlatformTray, PlatformOrbWidget, PlatformVoiceIO

try:
    import cairo
    CAIRO_AVAILABLE = True
except ImportError:
    CAIRO_AVAILABLE = False
    cairo = None

log = logging.getLogger("ultron.desktop.platform.linux")


class LinuxTray(PlatformTray):
    """Linux system tray using AppIndicator3 (GTK) or pystray fallback."""

    def __init__(
        self,
        config: DesktopConfig,
        on_click: Callable[[], None],
        on_quit: Callable[[], None],
    ):
        self.config = config
        self.on_click = on_click
        self.on_quit = on_quit
        self._indicator = None
        self._menu = None
        self._running = False

    def _create_icon(self) -> str:
        """Create icon and return path using theme colors."""
        theme_colors = get_orb_theme_colors(self.config)
        primary = theme_colors["primary"].lstrip('#')
        color = tuple(int(primary[i:i+2], 16) for i in (0, 2, 4))

        size = 24
        img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        margin = 2
        draw.ellipse([margin, margin, size - margin, size - margin], fill=color)
        inner_margin = 6
        # Lighten color for inner circle
        light_color = tuple(min(c + 74, 255) for c in color)
        draw.ellipse([inner_margin, inner_margin, size - inner_margin, size - inner_margin], fill=light_color)

        # Save to temp file
        import tempfile
        temp_path = os.path.join(tempfile.gettempdir(), "ultron_tray_icon.png")
        img.save(temp_path)
        return temp_path

    def run(self) -> None:
        """Start the tray event loop."""
        self._running = True

        if GTK_AVAILABLE:
            self._run_gtk()
        elif PYSTRAY_AVAILABLE:
            self._run_pystray()
        else:
            log.error("No tray backend available (need GTK or pystray)")

    def _run_gtk(self) -> None:
        """Run using GTK AppIndicator."""
        def run():
            GLib.threads_init()
            Gdk.threads_init()

            # Create indicator
            icon_path = self._create_icon()
            self._indicator = AppIndicator3.Indicator.new(
                "ultron",
                icon_path,
                AppIndicator3.IndicatorCategory.APPLICATION_STATUS
            )
            self._indicator.set_status(AppIndicator3.IndicatorStatus.ACTIVE)
            self._indicator.set_title("Ultron")

            # Create menu
            self._menu = Gtk.Menu()

            open_item = Gtk.MenuItem(label="Open Ultron")
            open_item.connect("activate", lambda _: self.on_click())
            self._menu.append(open_item)

            sep = Gtk.SeparatorMenuItem()
            self._menu.append(sep)

            quit_item = Gtk.MenuItem(label="Quit")
            quit_item.connect("activate", lambda _: self.on_quit())
            self._menu.append(quit_item)

            self._menu.show_all()
            self._indicator.set_menu(self._menu)

            Gtk.main()

        self._thread = threading.Thread(target=run, daemon=True)
        self._thread.start()
        time.sleep(0.5)

    def _run_pystray(self) -> None:
        """Run using pystray fallback."""
        from .windows import WindowsTray
        tray = WindowsTray(self.config, self.on_click, self.on_quit)
        tray.run()
        self._indicator = tray  # Store for stop()

    def stop(self) -> None:
        """Stop the tray."""
        self._running = False
        if GTK_AVAILABLE and self._indicator:
            GLib.idle_add(Gtk.main_quit)
        elif hasattr(self._indicator, 'stop'):
            self._indicator.stop()

    def set_icon(self, icon_path: str, tooltip: str) -> None:
        """Update tray icon and tooltip."""
        if GTK_AVAILABLE and self._indicator:
            def update():
                self._indicator.set_icon_full(icon_path, tooltip)
            GLib.idle_add(update)
        elif hasattr(self._indicator, 'set_icon'):
            self._indicator.set_icon(icon_path, tooltip)

    def set_menu(self, items: list[tuple[str, Callable[[], None], bool]]) -> None:
        """Update menu items."""
        if GTK_AVAILABLE and self._menu:
            def update():
                # Clear existing
                for child in self._menu.get_children():
                    self._menu.remove(child)

                for label, callback, enabled in items:
                    if label == "SEPARATOR":
                        sep = Gtk.SeparatorMenuItem()
                        self._menu.append(sep)
                    else:
                        item = Gtk.MenuItem(label=label)
                        item.set_sensitive(enabled)
                        item.connect("activate", lambda _: callback())
                        self._menu.append(item)
                self._menu.show_all()
            GLib.idle_add(update)

    def show_notification(self, title: str, message: str) -> None:
        """Show a system notification using notify-send."""
        try:
            subprocess.run(["notify-send", title, message], check=False)
        except Exception as e:
            log.warning("Failed to show notification: %s", e)


class LinuxOrbWidget(PlatformOrbWidget):
    """Linux floating orb widget using GTK or tkinter."""

    def __init__(self, config: DesktopConfig, get_state: Callable[[], str]):
        self.config = config
        self.get_state = get_state
        self._window = None
        self._running = False
        self._thread = None

    def show(self) -> None:
        """Show the orb widget."""
        if self._running:
            return

        if GTK_AVAILABLE:
            self._show_gtk()
        else:
            self._show_tkinter()

    def _show_gtk(self) -> None:
        """Show using GTK."""
        def run():
            GLib.threads_init()
            Gdk.threads_init()

            size = self.config.orb_widget_size
            label_h = max(20, size // 4)

            self._window = Gtk.Window(type=Gtk.WindowType.TOPLEVEL)
            self._window.set_decorated(False)
            self._window.set_keep_above(True)
            self._window.set_skip_taskbar_hint(True)
            self._window.set_skip_pager_hint(True)
            self._window.set_type_hint(Gdk.WindowTypeHint.DOCK)
            self._window.set_default_size(size, size + label_h)

            # Enable transparency
            screen = self._window.get_screen()
            visual = screen.get_rgba_visual()
            if visual:
                self._window.set_visual(visual)
            self._window.set_app_paintable(True)

            # Drawing area
            drawing_area = Gtk.DrawingArea()
            drawing_area.connect("draw", self._on_draw)
            self._window.add(drawing_area)

            # Position
            if self.config.orb_widget_position:
                x, y = self.config.orb_widget_position
            else:
                # Bottom right
                monitor = screen.get_monitor_at_window(screen.get_root_window())
                geometry = screen.get_monitor_geometry(monitor)
                x = geometry.width - size - 24
                y = geometry.height - size - label_h - 48
            self._window.move(x, y)

            # Click handling
            def on_click(widget, event):
                if event.type == Gdk.EventType.BUTTON_PRESS:
                    if event.button == 1:
                        self.on_click()
                    elif event.button == 3:
                        self._show_context_menu(event)
                return True

            self._window.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
            self._window.connect("button-press-event", on_click)

            # Drag handling
            self._drag_start = None
            def on_button_press(widget, event):
                if event.button == 1:
                    self._drag_start = (event.x_root, event.y_root, self._window.get_position())
                return True

            def on_motion(widget, event):
                if self._drag_start:
                    x0, y0, (wx, wy) = self._drag_start
                    dx = int(event.x_root) - x0
                    dy = int(event.y_root) - y0
                    self._window.move(wx + dx, wy + dy)
                return True

            def on_button_release(widget, event):
                if self._drag_start:
                    self.config.orb_widget_position = self._window.get_position()
                    from ultron.desktop.config import save_config
                    save_config(self.config)
                    self._drag_start = None
                return True

            self._window.add_events(
                Gdk.EventMask.BUTTON_PRESS_MASK |
                Gdk.EventMask.BUTTON_RELEASE_MASK |
                Gdk.EventMask.POINTER_MOTION_MASK
            )
            self._window.connect("button-press-event", on_button_press)
            self._window.connect("motion-notify-event", on_motion)
            self._window.connect("button-release-event", on_button_release)

            self._window.show_all()

            # Animation loop
            def animate():
                if self._running:
                    drawing_area.queue_draw()
                    return True  # Continue timeout
                return False

            GLib.timeout_add(100, animate)

            Gtk.main()

        self._thread = threading.Thread(target=run, daemon=True)
        self._thread.start()
        self._running = True

    def _show_tkinter(self) -> None:
        """Fallback using tkinter."""
        from .windows import WindowsOrbWidget
        widget = WindowsOrbWidget(self.config, self.get_state)
        widget.show()
        self._window = widget  # Store for stop()

    def _hex_to_rgba(self, hex_color: str, alpha: float = 1.0) -> tuple:
        """Convert hex color to RGBA tuple (0-1 range)."""
        hex_color = hex_color.lstrip('#')
        r, g, b = tuple(int(hex_color[i:i+2], 16) / 255.0 for i in (0, 2, 4))
        return (r, g, b, alpha)

    def _lighten_rgba(self, rgba: tuple, factor: float = 0.4) -> tuple:
        """Lighten an RGBA color."""
        r, g, b, a = rgba
        r = min(r + (1.0 - r) * factor, 1.0)
        g = min(g + (1.0 - g) * factor, 1.0)
        b = min(b + (1.0 - b) * factor, 1.0)
        return (r, g, b, a)

    def _on_draw(self, widget, cr):
        """Draw the orb using theme colors."""
        if not self._running or not CAIRO_AVAILABLE:
            return

        state = self.get_state()
        theme_colors = get_orb_theme_colors(self.config)

        primary_rgba = self._hex_to_rgba(theme_colors["primary"])
        accent_rgba = self._hex_to_rgba(theme_colors["accent"])
        secondary_rgba = self._hex_to_rgba(theme_colors["secondary"])

        state_colors = {
            "idle": primary_rgba,
            "listening": accent_rgba,
            "thinking": secondary_rgba,
            "speaking": primary_rgba,
            "paused": (0.43, 0.43, 0.43, 1.0),
            "error": (1.0, 0.0, 0.0, 1.0),
        }
        r, g, b, a = state_colors.get(state, primary_rgba)

        size = self.config.orb_widget_size
        label_h = max(20, size // 4)

        # Clear background
        cr.set_source_rgba(0, 0, 0, 0)
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)

        # Draw orb
        cr.arc(size / 2, label_h + size / 2, size / 2 - 4, 0, 2 * 3.14159)
        cr.set_source_rgba(r, g, b, a)
        cr.fill_preserve()

        # Inner highlight
        highlight_rgba = self._lighten_rgba(primary_rgba)
        cr.set_source_rgba(*highlight_rgba)
        cr.set_line_width(2)
        cr.stroke()

        # Draw label
        cr.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(max(10, size // 6))
        cr.set_source_rgba(r, g, b, a)
        text = "ULTRON"
        extents = cr.text_extents(text)
        cr.move_to((size - extents.width) / 2, label_h / 2 + extents.height / 2)
        cr.show_text(text)

    def _show_context_menu(self, event):
        """Show right-click context menu."""
        menu = Gtk.Menu()

        open_item = Gtk.MenuItem(label="Open Ultron")
        open_item.connect("activate", lambda _: self.on_click())
        menu.append(open_item)

        hide_item = Gtk.MenuItem(label="Hide Orb")
        hide_item.connect("activate", lambda _: self.hide())
        menu.append(hide_item)

        menu.show_all()
        menu.popup_at_pointer(event)

    def hide(self) -> None:
        """Hide the orb widget."""
        self._running = False
        if self._window:
            if GTK_AVAILABLE:
                GLib.idle_add(self._window.destroy)
            elif hasattr(self._window, 'hide'):
                self._window.hide()
            self._window = None

    def set_position(self, x: int, y: int) -> None:
        if self._window and GTK_AVAILABLE:
            GLib.idle_add(lambda: self._window.move(x, y))

    def set_size(self, size: int) -> None:
        if self._window and GTK_AVAILABLE:
            label_h = max(20, size // 4)
            GLib.idle_add(lambda: self._window.resize(size, size + label_h))

    def update_state(self, state: str) -> None:
        # Handled by animation loop
        pass

    def on_click(self) -> None:
        """Handle click - open HUD."""
        try:
            import webbrowser
            webbrowser.open(f"http://localhost:{self.config.hud_port}/ultron?app=1")
        except Exception as e:
            log.warning("Failed to open HUD: %s", e)


class LinuxVoiceIO(PlatformVoiceIO):
    """Linux voice I/O using faster-whisper and various TTS backends."""

    def __init__(self, config: DesktopConfig):
        self.config = config
        self._stt_model = None
        self._init_stt()
        self._init_tts()

    def _init_stt(self) -> None:
        """Initialize STT model."""
        try:
            from faster_whisper import WhisperModel
            model_size = self.config.stt_model
            self._stt_model = WhisperModel(model_size, device="cpu", compute_type="int8")
            log.info("Loaded STT model: %s", model_size)
        except Exception as e:
            log.warning("STT initialization failed: %s", e)

    def _init_tts(self) -> None:
        """Initialize TTS (check for available backends)."""
        # Check for kokoro, edge-tts, espeak-ng, festival
        pass

    def transcribe(self, audio_data: bytes) -> str:
        """Transcribe audio to text."""
        if not self._stt_model:
            return ""

        import numpy as np
        import tempfile
        import soundfile as sf

        try:
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
                audio_np = np.frombuffer(audio_data, dtype=np.int16).astype(np.float32) / 32768.0
                sf.write(f.name, audio_np, self.config.sample_rate)
                temp_path = f.name

            segments, _ = self._stt_model.transcribe(
                temp_path,
                language="en",
                beam_size=5,
                vad_filter=True,
            )
            text = " ".join(seg.text for seg in segments).strip()

            try:
                os.unlink(temp_path)
            except OSError:
                pass

            return text
        except Exception as e:
            log.warning("Transcription failed: %s", e)
            return ""

    def speak(self, text: str) -> None:
        """Speak text using available TTS."""
        if not text.strip():
            return

        if self.config.private_voice:
            # Try offline TTS backends in order
            for tts_cmd in [
                ["espeak-ng", "-v", "en-us", text],
                ["festival", "--tts"],  # stdin
                ["spd-say", text],
            ]:
                try:
                    if tts_cmd[0] == "festival":
                        subprocess.run(tts_cmd, input=text.encode(), check=True)
                    else:
                        subprocess.run(tts_cmd, check=True)
                    return
                except (subprocess.CalledProcessError, FileNotFoundError):
                    continue
            log.warning("No offline TTS available")
        else:
            # Use neural voice via API
            try:
                import httpx
                r = httpx.post(
                    f"{self.config.api_url}/v1/ultron/speak",
                    json={"text": text[:1500]},
                    timeout=30,
                )
                r.raise_for_status()
                import sounddevice as sd
                import soundfile as sf
                import io
                data, sr = sf.read(io.BytesIO(r.content))
                sd.play(data, sr)
                sd.wait()
            except Exception as e:
                log.warning("Neural voice failed: %s", e)
                # Try offline as fallback
                self.speak(text)  # Will try private_voice path

    def stop_speaking(self) -> None:
        try:
            import sounddevice as sd
            sd.stop()
        except Exception:
            pass
        # Kill any running TTS processes
        for cmd in ["espeak-ng", "festival", "spd-say"]:
            try:
                subprocess.run(["pkill", "-f", cmd], check=False)
            except Exception:
                pass