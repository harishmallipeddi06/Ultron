"""Voice I/O facade - uses platform-specific implementation."""

from __future__ import annotations

import logging
import queue
import threading
from typing import Callable, Optional

import numpy as np
import sounddevice as sd

from ultron.desktop.config import DesktopConfig
from ultron.desktop.platform import create_voice_io, PlatformVoiceIO

log = logging.getLogger("ultron.desktop.voice_io")


class VoiceIOManager:
    """High-level voice I/O manager that delegates to platform implementation."""

    def __init__(
        self,
        config: DesktopConfig,
        on_transcript: Callable[[str], None],
        on_error: Callable[[Exception], None] | None = None,
    ):
        self.config = config
        self._on_transcript = on_transcript
        self._on_error = on_error
        self._engine: PlatformVoiceIO | None = None
        self._stream: sd.InputStream | None = None
        self._audio_queue: queue.Queue[bytes] = queue.Queue()
        self._running = False
        self._process_thread: threading.Thread | None = None

    def start(self) -> None:
        """Start voice I/O (recording and transcription)."""
        if self._running:
            return

        self._engine = create_voice_io(self.config)
        self._running = True

        # Start audio input stream
        def audio_callback(indata, frames, time, status):
            if status:
                log.warning("Audio input status: %s", status)
            self._audio_queue.put(indata.copy())

        self._stream = sd.InputStream(
            samplerate=self.config.sample_rate,
            channels=self.config.channels,
            dtype='int16',
            callback=audio_callback,
            blocksize=self.config.chunk_size,
        )
        self._stream.start()

        # Start processing thread
        self._process_thread = threading.Thread(target=self._process_audio, daemon=True)
        self._process_thread.start()

        log.info("Voice I/O started (sample_rate=%d)", self.config.sample_rate)

    def stop(self) -> None:
        """Stop voice I/O."""
        self._running = False

        if self._stream:
            self._stream.stop()
            self._stream.close()
            self._stream = None

        if self._process_thread and self._process_thread.is_alive():
            self._process_thread.join(timeout=2)

        if self._engine:
            self._engine.stop_speaking()

        log.info("Voice I/O stopped")

    def _process_audio(self) -> None:
        """Process audio chunks for wake word + transcription."""
        silence_threshold = 500  # RMS threshold
        silence_frames = 0
        max_silence_frames = int(self.config.sample_rate / self.config.chunk_size * 2.0)  # 2 seconds
        recording = False
        audio_buffer = []

        while self._running:
            try:
                chunk = self._audio_queue.get(timeout=0.1)
            except queue.Empty:
                continue

            rms = np.sqrt(np.mean(chunk.astype(np.float32) ** 2))

            if rms > silence_threshold:
                silence_frames = 0
                if not recording:
                    recording = True
                    audio_buffer = []
            else:
                silence_frames += 1

            if recording:
                audio_buffer.append(chunk)

                if silence_frames >= max_silence_frames:
                    # End of utterance
                    audio_data = np.concatenate(audio_buffer).tobytes()
                    self._transcribe(audio_data)
                    recording = False
                    audio_buffer = []

    def _transcribe(self, audio_data: bytes) -> None:
        """Transcribe audio data."""
        if not self._engine:
            return

        try:
            text = self._engine.transcribe(audio_data)
            if text and self._on_transcript:
                self._on_transcript(text)
        except Exception as e:
            log.warning("Transcription error: %s", e)
            if self._on_error:
                self._on_error(e)

    def speak(self, text: str) -> None:
        """Speak text using TTS."""
        if self._engine:
            self._engine.speak(text)

    def stop_speaking(self) -> None:
        """Stop current TTS playback."""
        if self._engine:
            self._engine.stop_speaking()

    @property
    def is_running(self) -> bool:
        return self._running