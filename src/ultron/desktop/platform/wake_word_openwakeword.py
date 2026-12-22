"""Cross-platform wake word detection using openWakeWord."""

from __future__ import annotations

import logging
import os
import threading
from typing import Callable, Optional

import numpy as np

from ultron.desktop.config import DesktopConfig
from ultron.desktop.platform import PlatformWakeWord

log = logging.getLogger("ultron.desktop.platform.wake_word_openwakeword")

try:
    from openwakeword.model import Model
    OPENWAKEWORD_AVAILABLE = True
except ImportError:
    OPENWAKEWORD_AVAILABLE = False
    log.warning("openWakeWord not available. Install with: pip install openwakeword")


class OpenWakeWordEngine(PlatformWakeWord):
    """Wake word detection using openWakeWord (cross-platform)."""

    def __init__(self, config: DesktopConfig):
        self.config = config
        self._model: Optional[Model] = None
        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._on_wake: Optional[Callable[[], None]] = None
        self._audio_stream = None
        self._sensitivity = config.wake_word_sensitivity
        self._init_model()

    def _init_model(self) -> None:
        """Initialize openWakeWord model."""
        if not OPENWAKEWORD_AVAILABLE:
            log.error("openWakeWord not installed")
            return

        try:
            # Model path - can be custom trained model or built-in
            model_path = self.config.wake_word_model_path
            if model_path and os.path.exists(model_path):
                self._model = Model(
                    wakeword_models=[model_path],
                    inference_framework="onnx",
                    enable_speex_noise_suppression=True,
                )
                log.info("Loaded custom wake word model: %s", model_path)
            else:
                # Use built-in models
                self._model = Model(
                    inference_framework="onnx",
                    enable_speex_noise_suppression=True,
                )
                log.info("Loaded built-in openWakeWord models")
        except Exception as e:
            log.error("Failed to load wake word model: %s", e)

    def start(self, on_wake: Callable[[], None]) -> None:
        """Start listening for wake word."""
        if not self._model:
            log.error("No wake word model loaded")
            return

        self._on_wake = on_wake
        self._running = True

        import sounddevice as sd

        def audio_callback(indata, frames, time, status):
            if status:
                log.warning("Wake word audio status: %s", status)
            if self._running and self._model:
                # openWakeWord expects float32 mono
                audio = indata[:, 0].astype(np.float32)
                prediction = self._model.predict(audio)

                # Check all models for wake word
                for mdl_name, score in prediction.items():
                    if score >= self._sensitivity:
                        log.info("Wake word detected: %s (score=%.3f)", mdl_name, score)
                        if self._on_wake:
                            self._on_wake()
                        break

        try:
            self._audio_stream = sd.InputStream(
                samplerate=16000,  # openWakeWord requires 16kHz
                channels=1,
                dtype='float32',
                callback=audio_callback,
                blocksize=1280,  # 80ms at 16kHz
            )
            self._audio_stream.start()
            log.info("Wake word detection started (sensitivity=%.2f)", self._sensitivity)
        except Exception as e:
            log.error("Failed to start audio stream: %s", e)
            self._running = False

    def stop(self) -> None:
        """Stop listening for wake word."""
        self._running = False
        if self._audio_stream:
            self._audio_stream.stop()
            self._audio_stream.close()
            self._audio_stream = None
        log.info("Wake word detection stopped")

    def reload_model(self) -> None:
        """Hot-reload model after training."""
        was_running = self._running
        if was_running:
            self.stop()
        self._init_model()
        if was_running and self._on_wake:
            self.start(self._on_wake)

    def set_sensitivity(self, sensitivity: float) -> None:
        """Update detection sensitivity."""
        self._sensitivity = max(0.1, min(1.0, sensitivity))
        log.info("Wake word sensitivity set to %.2f", self._sensitivity)

    @property
    def is_running(self) -> bool:
        return self._running