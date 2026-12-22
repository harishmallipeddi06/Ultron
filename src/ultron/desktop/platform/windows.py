"""Windows-specific implementations using Win32, pystray, and uiautomation."""

from __future__ import annotations

import ctypes
import logging
import os
import threading
import time
from pathlib import Path
from typing import Callable, Optional

import pystray
from PIL import Image, ImageDraw

from ultron.desktop.config import DesktopConfig, get_orb_theme_colors
from ultron.desktop.platform import PlatformTray, PlatformOrbWidget, PlatformVoiceIO

log = logging.getLogger("ultron.desktop.platform.windows")

# Win32 constants
WM_USER = 0x0400
NIM_ADD = 0x00000000
NIM_MODIFY = 0x00000001
NIM_DELETE = 0x00000002
NIF_ICON = 0x00000002
NIF_MESSAGE = 0x00000001
NIF_TIP = 0x00000004
NIF_INFO = 0x00000010
NIIF_INFO = 0x00000001

WM_TRAYICON = WM_USER + 1


class WindowsTray(PlatformTray):
    """Windows system tray using pystray."""

    def __init__(
        self,
        config: DesktopConfig,
        on_click: Callable[[], None],
        on_quit: Callable[[], None],
    ):
        self.config = config
        self.on_click = on_click
        self.on_quit = on_quit
        self._icon: Optional[pystray.Icon] = None
        self._menu_items: list = []
        self._running = False

    def _create_icon_image(self) -> Image.Image:
        """Create a simple tray icon using theme colors."""
        theme_colors = get_orb_theme_colors(self.config)
        # Parse hex color
        primary = theme_colors["primary"].lstrip('#')
        color = tuple(int(primary[i:i+2], 16) for i in (0, 2, 4))

        size = 64
        img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        # Draw a simple circle
        margin = 4
        draw.ellipse([margin, margin, size - margin, size - margin], fill=color)
        # Add a small inner circle
        inner_margin = 16
        # Lighten the color for inner circle
        light_color = tuple(min(c + 74, 255) for c in color)
        draw.ellipse([inner_margin, inner_margin, size - inner_margin, size - inner_margin], fill=light_color)
        return img

    def run(self) -> None:
        """Start the tray event loop."""
        self._running = True
        icon_img = self._create_icon_image()

        def on_clicked(icon, button, time):
            if button == pystray.MouseButton.left:
                self.on_click()

        def on_quit(icon, item):
            self._running = False
            icon.stop()
            self.on_quit()

        # Build menu
        menu = pystray.Menu(
            pystray.MenuItem("Open Ultron", lambda: self.on_click(), default=True),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quit", on_quit),
        )

        self._icon = pystray.Icon(
            "ultron",
            icon_img,
            "Ultron",
            menu,
            on_click=on_clicked,
        )

        # Run in background thread
        def run_icon():
            self._icon.run()

        self._thread = threading.Thread(target=run_icon, daemon=True)
        self._thread.start()

        # Wait for icon to be ready
        while self._running and not self._icon.visible:
            time.sleep(0.1)

    def stop(self) -> None:
        """Stop the tray."""
        self._running = False
        if self._icon:
            self._icon.stop()

    def set_icon(self, icon_path: str, tooltip: str) -> None:
        """Update tray icon and tooltip."""
        if self._icon:
            try:
                img = Image.open(icon_path)
                self._icon.icon = img
                self._icon.title = tooltip
            except Exception as e:
                log.warning("Failed to update tray icon: %s", e)

    def set_menu(self, items: list[tuple[str, Callable[[], None], bool]]) -> None:
        """Update menu items."""
        if not self._icon:
            return

        def make_item(label, callback, enabled):
            if label == "SEPARATOR":
                return pystray.Menu.SEPARATOR
            return pystray.MenuItem(
                label,
                callback,
                enabled=enabled,
            )

        menu_items = [make_item(label, cb, enabled) for label, cb, enabled in items]
        self._icon.menu = pystray.Menu(*menu_items)
        self._icon.update_menu()

    def show_notification(self, title: str, message: str) -> None:
        """Show a system notification."""
        if self._icon:
            self._icon.notify(message, title)


class WindowsOrbWidget(PlatformOrbWidget):
    """Windows floating orb widget using tkinter with Win32 transparency."""

    def __init__(self, config: DesktopConfig, get_state: Callable[[], str]):
        self.config = config
        self.get_state = get_state
        self._root = None
        self._canvas = None
        self._label = None
        self._running = False
        self._thread = None

    def show(self) -> None:
        """Show the orb widget."""
        if self._running:
            return

        def run_widget():
            import tkinter as tk
            from tkinter import font

            self._root = tk.Tk()
            self._root.withdraw()  # Hide main window

            self._win = tk.Toplevel(self._root)
            self._win.overrideredirect(True)
            self._win.attributes("-topmost", True)

            # Transparency key (color that becomes transparent)
            TRANSPARENT_COLOR = "#010203"
            self._win.attributes("-transparentcolor", TRANSPARENT_COLOR)
            self._win.configure(bg=TRANSPARENT_COLOR)

            size = self.config.orb_widget_size
            label_h = max(20, size // 4)

            self._canvas = tk.Canvas(
                self._win,
                width=size,
                height=size,
                bg=TRANSPARENT_COLOR,
                highlightthickness=0,
                bd=0,
            )
            self._canvas.pack()

            # Label under orb
            self._label = tk.Label(
                self._win,
                text="ULTRON",
                font=font.Font(family="Segoe UI", size=max(10, size // 6), weight="bold"),
                fg="#ff3b2e",
                bg=TRANSPARENT_COLOR,
                bd=0,
                highlightthickness=0,
            )
            self._label.pack()

            self._win.geometry(f"{size}x{size + label_h}")

            # Position
            if self.config.orb_widget_position:
                x, y = self.config.orb_widget_position
            else:
                # Bottom right by default
                sw = self._root.winfo_screenwidth()
                sh = self._root.winfo_screenheight()
                x, y = sw - size - 24, sh - size - label_h - 90
            self._win.geometry(f"+{x}+{y}")

            # Drag to move
            self._drag_data = {"x": 0, "y": 0, "moved": False}

            def on_press(e):
                self._drag_data["x"] = e.x_root
                self._drag_data["y"] = e.y_root
                self._drag_data["moved"] = False

            def on_drag(e):
                dx = e.x_root - self._drag_data["x"]
                dy = e.y_root - self._drag_data["y"]
                if not self._drag_data["moved"] and abs(dx) + abs(dy) > 4:
                    self._drag_data["moved"] = True
                if self._drag_data["moved"]:
                    x = self._win.winfo_x() + dx
                    y = self._win.winfo_y() + dy
                    self._win.geometry(f"+{x}+{y}")
                    self._drag_data["x"] = e.x_root
                    self._drag_data["y"] = e.y_root

            def on_release(e):
                if self._drag_data["moved"]:
                    self.config.orb_widget_position = (self._win.winfo_x(), self._win.winfo_y())
                    from ultron.desktop.config import save_config
                    save_config(self.config)
                else:
                    self.on_click()
                self._drag_data = {"x": 0, "y": 0, "moved": False}

            self._canvas.bind("<ButtonPress-1>", on_press)
            self._canvas.bind("<B1-Motion>", on_drag)
            self._canvas.bind("<ButtonRelease-1>", on_release)
            self._label.bind("<ButtonPress-1>", on_press)
            self._label.bind("<B1-Motion>", on_drag)
            self._label.bind("<ButtonRelease-1>", on_release)

            # Right-click menu
            self._menu = tk.Menu(self._win, tearoff=0)
            self._menu.add_command(label="Open Ultron", command=self.on_click)
            self._menu.add_command(label="Hide Orb", command=self.hide)

            def show_menu(e):
                self._menu.tk_popup(e.x_root, e.y_root)

            self._canvas.bind("<Button-3>", show_menu)
            self._label.bind("<Button-3>", show_menu)

            self._running = True
            self._animate()
            self._root.mainloop()

        self._thread = threading.Thread(target=run_widget, daemon=True)
        self._thread.start()

    def hide(self) -> None:
        """Hide the orb widget."""
        self._running = False
        if self._root:
            self._root.after(0, self._root.destroy)
            self._root = None

    def set_position(self, x: int, y: int) -> None:
        """Set widget position."""
        if self._win:
            self._win.geometry(f"+{x}+{y}")

    def set_size(self, size: int) -> None:
        """Set widget size."""
        if self._win and self._canvas:
            label_h = max(20, size // 4)
            self._canvas.config(width=size, height=size)
            self._win.geometry(f"{size}x{size + label_h}")

    def update_state(self, state: str) -> None:
        """Update orb visual state."""
        # The animation loop handles state changes
        pass

    def on_click(self) -> None:
        """Handle click - open HUD."""
        try:
            import webbrowser
            webbrowser.open(f"http://localhost:{self.config.hud_port}/ultron?app=1")
        except Exception as e:
            log.warning("Failed to open HUD: %s", e)

    def _animate(self) -> None:
        """Animation loop for orb."""
        if not self._running or not self._root:
            return

        try:
            state = self.get_state()
            theme_colors = get_orb_theme_colors(self.config)

            # State-specific color variations based on theme
            state_colors = {
                "idle": theme_colors["primary"],
                "listening": theme_colors["accent"],
                "thinking": theme_colors["secondary"],
                "speaking": theme_colors["primary"],
                "paused": "#6e6e6e",
                "error": "#ff0000",
            }
            color = state_colors.get(state, theme_colors["primary"])

            # Calculate lighter shade for inner glow
            def lighten(hex_color: str, factor: float = 0.4) -> str:
                hex_color = hex_color.lstrip('#')
                r, g, b = tuple(int(hex_color[i:i+2], 16) for i in (0, 2, 4))
                r = min(int(r + (255 - r) * factor), 255)
                g = min(int(g + (255 - g) * factor), 255)
                b = min(int(b + (255 - b) * factor), 255)
                return f"#{r:02x}{g:02x}{b:02x}"

            inner_glow = lighten(theme_colors["primary"])

            # Draw a simple pulsing circle
            size = self.config.orb_widget_size
            self._canvas.delete("orb")
            padding = 4
            self._canvas.create_oval(
                padding, padding, size - padding, size - padding,
                fill=color, outline="", tags="orb"
            )

            # Inner glow
            inner_padding = size // 4
            self._canvas.create_oval(
                inner_padding, inner_padding, size - inner_padding, size - inner_padding,
                fill="", outline=inner_glow, width=2, tags="orb"
            )

            # Update label color
            if self._label:
                self._label.config(fg=color)

        except Exception as e:
            log.debug("Orb animation error: %s", e)

        if self._running and self._root:
            self._root.after(100, self._animate)


class WindowsVoiceIO(PlatformVoiceIO):
    """Windows voice I/O using SAPI for TTS and faster-whisper for STT."""

    def __init__(self, config: DesktopConfig):
        self.config = config
        self._sapi = None
        self._stt_model = None
        self._init_tts()
        self._init_stt()

    def _init_tts(self) -> None:
        """Initialize Windows SAPI TTS."""
        try:
            import comtypes.client
            comtypes.CoInitialize()
            self._sapi = comtypes.client.CreateObject("SAPI.SpVoice")
            # Set voice if specified
            if self.config.tts_voice:
                for voice in self._sapi.GetVoices():
                    if self.config.tts_voice.lower() in voice.GetDescription().lower():
                        self._sapi.Voice = voice
                        break
        except Exception as e:
            log.warning("SAPI TTS initialization failed: %s", e)
            self._sapi = None

    def _init_stt(self) -> None:
        """Initialize STT model."""
        try:
            from faster_whisper import WhisperModel
            model_size = self.config.stt_model
            self._stt_model = WhisperModel(model_size, device="cpu", compute_type="int8")
            log.info("Loaded STT model: %s", model_size)
        except Exception as e:
            log.warning("STT initialization failed: %s", e)
            self._stt_model = None

    def transcribe(self, audio_data: bytes) -> str:
        """Transcribe audio to text using faster-whisper."""
        if not self._stt_model:
            return ""

        import numpy as np
        import tempfile
        import soundfile as sf

        try:
            # Save audio to temp file
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
                # Assume 16-bit PCM at sample_rate
                audio_np = np.frombuffer(audio_data, dtype=np.int16).astype(np.float32) / 32768.0
                sf.write(f.name, audio_np, self.config.sample_rate)
                temp_path = f.name

            # Transcribe
            segments, _ = self._stt_model.transcribe(
                temp_path,
                language="en",
                beam_size=5,
                vad_filter=True,
            )
            text = " ".join(seg.text for seg in segments).strip()

            # Cleanup
            try:
                os.unlink(temp_path)
            except OSError:
                pass

            return text
        except Exception as e:
            log.warning("Transcription failed: %s", e)
            return ""

    def speak(self, text: str) -> None:
        """Speak text using SAPI."""
        if not text.strip():
            return

        if self.config.private_voice and self._sapi:
            # Use offline SAPI voice
            self._sapi.Speak(text, 1)  # SVSFlagsAsync
            while self._sapi.WaitUntilDone(100) == 0:
                pass
        else:
            # Use Ultron's neural voice via API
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
                log.warning("Neural voice failed, falling back to SAPI: %s", e)
                if self._sapi:
                    self._sapi.Speak(text, 1)
                    while self._sapi.WaitUntilDone(100) == 0:
                        pass

    def stop_speaking(self) -> None:
        """Stop current speech."""
        if self._sapi:
            try:
                self._sapi.Speak("", 3)  # SVSFlagsAsync | SVSFPurgeBeforeSpeak
            except Exception:
                pass
        try:
            import sounddevice as sd
            sd.stop()
        except Exception:
            pass