"""macOS-specific implementations using AppKit, PyObjC, and native APIs."""

from __future__ import annotations

import logging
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
    from AppKit import (
        NSApplication, NSStatusBar, NSMenu, NSMenuItem,
        NSImage, NSVariableStatusItemLength, NSSquareStatusItemLength,
        NSWindow, NSBorderlessWindowMask, NSWindowLevel,
        NSFloatingWindowLevel, NSColor, NSBezierPath,
        NSGraphicsContext, NSImageView, NSView, NSMakeRect,
        NSFont, NSFontAttributeName, NSForegroundColorAttributeName,
        NSAttributedString, NSTimer, NSRunLoop, NSDefaultRunLoopMode
    )
    from Foundation import NSObject, NSThread, NSAutoreleasePool
    import objc
    PYobjc_AVAILABLE = True
except ImportError:
    PYobjc_AVAILABLE = False

def _hex_to_rgba(hex_color: str, alpha: float = 1.0) -> tuple:
    """Convert hex color to RGBA tuple (0-1 range)."""
    hex_color = hex_color.lstrip('#')
    r, g, b = tuple(int(hex_color[i:i+2], 16) / 255.0 for i in (0, 2, 4))
    return (r, g, b, alpha)


def _lighten_rgba(rgba: tuple, factor: float = 0.4) -> tuple:
    """Lighten an RGBA color."""
    r, g, b, a = rgba
    r = min(r + (1.0 - r) * factor, 1.0)
    g = min(g + (1.0 - g) * factor, 1.0)
    b = min(b + (1.0 - b) * factor, 1.0)
    return (r, g, b, a)


if PYobjc_AVAILABLE:
    # Custom NSView for drawing the orb (only defined when PyObjC is available)
    class OrbView(NSView):
        def initWithFrame_(self, frame):
            self = objc.super(OrbView, self).initWithFrame_(frame)
            if self:
                self._orb_widget = None
            return self

        def setOrbWidget_(self, widget):
            self._orb_widget = widget

        def drawRect_(self, rect):
            if not self._orb_widget:
                return

            state = self._orb_widget.get_state()
            config = self._orb_widget.config
            theme_colors = get_orb_theme_colors(config)

            # State-specific color variations based on theme
            primary_rgba = _hex_to_rgba(theme_colors["primary"])
            accent_rgba = _hex_to_rgba(theme_colors["accent"])
            secondary_rgba = _hex_to_rgba(theme_colors["secondary"])

            state_colors = {
                "idle": primary_rgba,
                "listening": accent_rgba,
                "thinking": secondary_rgba,
                "speaking": primary_rgba,
                "paused": (0.43, 0.43, 0.43, 1.0),
                "error": (1.0, 0.0, 0.0, 1.0),
            }
            r, g, b, a = state_colors.get(state, primary_rgba)

            size = config.orb_widget_size
            label_h = max(20, size // 4)

            # Draw orb circle
            path = NSBezierPath.bezierPathWithOvalInRect_(
                NSMakeRect(4, label_h, size - 8, size - 8)
            )
            color = NSColor.colorWithCalibratedRed_green_blue_alpha_(r, g, b, a)
            color.setFill()
            path.fill()

            # Inner highlight
            inner = NSBezierPath.bezierPathWithOvalInRect_(
                NSMakeRect(size // 4, label_h + size // 4, size // 2, size // 2)
            )
            highlight_rgba = _lighten_rgba(primary_rgba)
            highlight = NSColor.colorWithCalibratedRed_green_blue_alpha_(*highlight_rgba)
            highlight.setStroke()
            inner.setLineWidth_(2)
            inner.stroke()

            # Draw "ULTRON" label
            label_rect = NSMakeRect(0, 0, size, label_h)
            font = NSFont.boldSystemFontOfSize_(max(10, size // 6))
            attrs = {
                NSFontAttributeName: font,
                NSForegroundColorAttributeName: color,
            }
            text = NSAttributedString.alloc().initWithString_attributes_("ULTRON", attrs)
            text.drawInRect_(label_rect)

        def mouseDown_(self, event):
            # Handle click/drag
            pass

        def mouseDragged_(self, event):
            pass

        def mouseUp_(self, event):
            if self._orb_widget:
                self._orb_widget.on_click()

from ultron.desktop.config import DesktopConfig, get_orb_theme_colors
from ultron.desktop.platform import PlatformTray, PlatformOrbWidget, PlatformVoiceIO

log = logging.getLogger("ultron.desktop.platform.macos")


class MacOSTray(PlatformTray):
    """macOS system tray using NSStatusBar."""

    def __init__(
        self,
        config: DesktopConfig,
        on_click: Callable[[], None],
        on_quit: Callable[[], None],
    ):
        self.config = config
        self.on_click = on_click
        self.on_quit = on_quit
        self._status_item = None
        self._menu = None
        self._app = None
        self._running = False

    def _create_icon_image(self) -> NSImage:
        """Create a simple tray icon using theme colors."""
        if not PYobjc_AVAILABLE:
            return None

        theme_colors = get_orb_theme_colors(self.config)
        primary = theme_colors["primary"].lstrip('#')
        r, g, b = tuple(int(primary[i:i+2], 16) / 255.0 for i in (0, 2, 4))

        size = 18  # macOS menu bar icon size
        image = NSImage.alloc().initWithSize_((size, size))
        image.lockFocus()

        # Draw circle
        path = NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(2, 2, size - 4, size - 4))
        ns_color = NSColor.colorWithCalibratedRed_green_blue_alpha_(r, g, b, 1.0)
        ns_color.setFill()
        path.fill()

        image.unlockFocus()
        image.setTemplate_(True)  # Template image adapts to dark/light mode
        return image

    def run(self) -> None:
        """Start the tray event loop."""
        if not PYobjc_AVAILABLE:
            log.error("PyObjC not available, cannot create macOS tray")
            return

        self._running = True

        def run_app():
            pool = NSAutoreleasePool.alloc().init()

            # Create status item
            status_bar = NSStatusBar.systemStatusBar()
            self._status_item = status_bar.statusItemWithLength_(NSVariableStatusItemLength)

            # Set icon
            icon = self._create_icon_image()
            if icon:
                self._status_item.setImage_(icon)

            # Create menu
            self._menu = NSMenu.alloc().init()

            # Open Ultron item
            open_item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
                "Open Ultron", "onOpen:", ""
            )
            open_item.setTarget_(self)
            self._menu.addItem_(open_item)

            # Separator
            self._menu.addItem_(NSMenuItem.separatorItem())

            # Quit item
            quit_item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
                "Quit", "onQuit:", ""
            )
            quit_item.setTarget_(self)
            self._menu.addItem_(quit_item)

            self._status_item.setMenu_(self._menu)

            # Run loop
            NSRunLoop.currentRunLoop().run()

            pool.release()

        self._thread = threading.Thread(target=run_app, daemon=True)
        self._thread.start()

        # Wait for initialization
        time.sleep(0.5)

    def stop(self) -> None:
        """Stop the tray."""
        self._running = False
        if self._status_item:
            # Remove from status bar on main thread
            def remove():
                status_bar = NSStatusBar.systemStatusBar()
                status_bar.removeStatusItem_(self._status_item)
            self._perform_on_main_thread(remove)

    def _perform_on_main_thread(self, func: Callable) -> None:
        """Execute function on main thread."""
        if PYobjc_AVAILABLE:
            from Foundation import NSOperationQueue
            queue = NSOperationQueue.mainQueue()
            queue.addOperationWithBlock_(func)

    def onOpen_(self, sender):
        """Handle open menu item."""
        self.on_click()

    def onQuit_(self, sender):
        """Handle quit menu item."""
        self._running = False
        self.stop()
        self.on_quit()

    def set_icon(self, icon_path: str, tooltip: str) -> None:
        """Update tray icon and tooltip."""
        if self._status_item and PYobjc_AVAILABLE:
            def update():
                try:
                    img = NSImage.alloc().initWithContentsOfFile_(icon_path)
                    if img:
                        img.setTemplate_(True)
                        self._status_item.setImage_(img)
                    self._status_item.setToolTip_(tooltip)
                except Exception as e:
                    log.warning("Failed to update tray icon: %s", e)
            self._perform_on_main_thread(update)

    def set_menu(self, items: list[tuple[str, Callable[[], None], bool]]) -> None:
        """Update menu items."""
        if not self._menu or not PYobjc_AVAILABLE:
            return

        def update():
            self._menu.removeAllItems()
            for label, callback, enabled in items:
                if label == "SEPARATOR":
                    self._menu.addItem_(NSMenuItem.separatorItem())
                else:
                    item = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(
                        label, "onMenuItem:", ""
                    )
                    item.setTarget_(self)
                    item.setEnabled_(enabled)
                    # Store callback in a way we can retrieve it
                    item.setRepresentedObject_(callback)
                    self._menu.addItem_(item)

        self._perform_on_main_thread(update)

    def onMenuItem_(self, sender):
        """Handle dynamic menu items."""
        callback = sender.representedObject()
        if callable(callback):
            callback()

    def show_notification(self, title: str, message: str) -> None:
        """Show a system notification using UserNotifications."""
        if PYobjc_AVAILABLE:
            try:
                from Foundation import NSUserNotification, NSUserNotificationCenter
                notification = NSUserNotification.alloc().init()
                notification.setTitle_(title)
                notification.setInformativeText_(message)
                NSUserNotificationCenter.defaultUserNotificationCenter().deliverNotification_(notification)
            except Exception as e:
                log.warning("Failed to show notification: %s", e)


class MacOSOrbWidget(PlatformOrbWidget):
    """macOS floating orb widget using a borderless NSWindow."""

    def __init__(self, config: DesktopConfig, get_state: Callable[[], str]):
        self.config = config
        self.get_state = get_state
        self._window = None
        self._view = None
        self._running = False
        self._thread = None

    def show(self) -> None:
        """Show the orb widget."""
        if not PYobjc_AVAILABLE:
            log.error("PyObjC not available, cannot create orb widget")
            return

        if self._running:
            return

        def run_widget():
            pool = NSAutoreleasePool.alloc().init()

            size = self.config.orb_widget_size
            label_h = max(20, size // 4)

            # Create borderless window
            frame = NSMakeRect(0, 0, size, size + label_h)
            self._window = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
                frame,
                NSBorderlessWindowMask,
                2,  # NSBackingStoreBuffered
                False
            )
            self._window.setLevel_(NSFloatingWindowLevel)
            self._window.setOpaque_(False)
            self._window.setBackgroundColor_(NSColor.clearColor())
            self._window.setIgnoresMouseEvents_(False)
            self._window.setCollectionBehavior_(1 << 7)  # NSWindowCollectionBehaviorCanJoinAllSpaces

            # Position
            if self.config.orb_widget_position:
                x, y = self.config.orb_widget_position
            else:
                # Bottom right
                screen = self._window.screen()
                if screen:
                    frame = screen.frame()
                    x = frame.size.width - size - 24
                    y = 24
                else:
                    x, y = 100, 100
            self._window.setFrameOrigin_((x, y))

            # Custom view for drawing
            self._view = OrbView.alloc().initWithFrame_(NSMakeRect(0, 0, size, size + label_h))
            self._view.setOrbWidget_(self)
            self._window.setContentView_(self._view)

            self._window.makeKeyAndOrderFront_(None)

            self._running = True
            self._animate()

            NSRunLoop.currentRunLoop().run()

            pool.release()

        self._thread = threading.Thread(target=run_widget, daemon=True)
        self._thread.start()

    def hide(self) -> None:
        """Hide the orb widget."""
        self._running = False
        if self._window:
            def close():
                self._window.close()
                self._window = None
            self._perform_on_main_thread(close)

    def _perform_on_main_thread(self, func: Callable) -> None:
        if PYobjc_AVAILABLE:
            from Foundation import NSOperationQueue
            NSOperationQueue.mainQueue().addOperationWithBlock_(func)

    def set_position(self, x: int, y: int) -> None:
        if self._window:
            def move():
                self._window.setFrameOrigin_((x, y))
            self._perform_on_main_thread(move)

    def set_size(self, size: int) -> None:
        if self._window:
            def resize():
                label_h = max(20, size // 4)
                frame = self._window.frame()
                frame.size.width = size
                frame.size.height = size + label_h
                self._window.setFrame_display_(frame, True)
            self._perform_on_main_thread(resize)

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

    def _animate(self) -> None:
        """Animation loop."""
        if not self._running or not self._window:
            return

        def tick():
            if self._view:
                self._view.setNeedsDisplay_(True)
            if self._running:
                from Foundation import NSTimer
                NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
                    0.1, self, "_animate:", None, False
                )

        self._perform_on_main_thread(tick)

    def _animate_(self, timer):
        self._animate()


class MacOSVoiceIO(PlatformVoiceIO):
    """macOS voice I/O using SpeechRecognition and NSSpeechSynthesizer."""

    def __init__(self, config: DesktopConfig):
        self.config = config
        self._stt_model = None
        self._tts = None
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
        """Initialize macOS TTS."""
        if PYobjc_AVAILABLE:
            try:
                from AppKit import NSSpeechSynthesizer
                self._tts = NSSpeechSynthesizer.alloc().init()
                if self.config.tts_voice:
                    voices = NSSpeechSynthesizer.availableVoices()
                    for v in voices:
                        if self.config.tts_voice in v:
                            self._tts.setVoice_(v)
                            break
            except Exception as e:
                log.warning("macOS TTS initialization failed: %s", e)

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
        """Speak text using macOS TTS or neural voice."""
        if not text.strip():
            return

        if self.config.private_voice and self._tts:
            self._tts.startSpeakingString_(text)
            while self._tts.isSpeaking():
                time.sleep(0.1)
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
                log.warning("Neural voice failed, falling back to macOS TTS: %s", e)
                if self._tts:
                    self._tts.startSpeakingString_(text)
                    while self._tts.isSpeaking():
                        time.sleep(0.1)

    def stop_speaking(self) -> None:
        if self._tts:
            self._tts.stopSpeaking()
        try:
            import sounddevice as sd
            sd.stop()
        except Exception:
            pass


# Fallback using pystray if PyObjC not available
if not PYobjc_AVAILABLE and PYSTRAY_AVAILABLE:
    log.warning("PyObjC not available, falling back to pystray for macOS")
    from .windows import WindowsTray as MacOSTray
    from .windows import WindowsOrbWidget as MacOSOrbWidget
    from .windows import WindowsVoiceIO as MacOSVoiceIO