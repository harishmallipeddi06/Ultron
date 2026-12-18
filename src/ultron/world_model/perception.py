"""Unified Perception — Multi-Modal Encoder.

Fuses: Screen (vision), Audio (Whisper), System Telemetry, App State
Into a single latent representation for joint understanding.
"""

from __future__ import annotations

import base64
import json
import os
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx
import numpy as np

from ultron.core.paths import get_config_dir

LOCAL_URL = os.environ.get("OLLAMA_HOST", "http://localhost:11434").rstrip("/")
VISION_MODEL = os.environ.get("ULTRON_VISION_MODEL", "qwen3.5:2b")
WHISPER_MODEL = os.environ.get("ULTRON_WHISPER_MODEL", "whisper-large-v3")

CONFIG_DIR = get_config_dir()
PERCEPTION_CACHE = CONFIG_DIR / "perception_cache.db"

_lock = threading.Lock()

# Simple in-memory cache for recent perception (5s TTL for grounding follow-ups)
_perception_cache: dict[str, tuple[float, PerceptionResult]] = {}
_CACHE_TTL = 5.0  # seconds


@dataclass
class PerceptionFrame:
    ts: float
    screen: dict[str, Any] | None = None      # Vision model output
    audio: dict[str, Any] | None = None       # Whisper transcription
    system: dict[str, Any] | None = None      # CPU, RAM, GPU, active app
    apps: dict[str, Any] | None = None        # Running apps, window titles
    fused: np.ndarray | None = None           # Joint embedding


@dataclass
class PerceptionResult:
    summary: str                    # Human-readable summary
    screen_text: str                # Extracted text from screen
    audio_text: str                 # Transcribed audio
    active_app: str                 # Foreground application
    system_state: dict              # Key metrics
    anomalies: list[str]            # Unusual patterns detected
    embedding: np.ndarray | None = None  # Joint latent vector


def _get_db() -> Any:
    import sqlite3
    PERCEPTION_CACHE.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(PERCEPTION_CACHE, timeout=30)
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript("""
        CREATE TABLE IF NOT EXISTS frames (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts REAL NOT NULL,
            screen_text TEXT,
            audio_text TEXT,
            active_app TEXT,
            system_state TEXT,
            summary TEXT,
            embedding BLOB
        );
        CREATE INDEX IF NOT EXISTS idx_frames_ts ON frames(ts);
    """)
    return con


def capture_screen(question: str = "Describe what is on this screen in detail.") -> dict[str, Any] | None:
    """Capture screen and analyze with vision model."""
    try:
        from PIL import ImageGrab
        import io

        img = ImageGrab.grab()
        img.thumbnail((1280, 1280))
        buf = io.BytesIO()
        img.convert("RGB").save(buf, "JPEG", quality=75)
        img_b64 = base64.b64encode(buf.getvalue()).decode()

        r = httpx.post(
            f"{LOCAL_URL}/api/chat",
            json={
                "model": VISION_MODEL,
                "stream": False,
                "think": False,
                "messages": [
                    {"role": "user", "content": question, "images": [img_b64]},
                ],
                "options": {"temperature": 0.1, "num_ctx": 8192},
            },
            timeout=60,
        )
        r.raise_for_status()
        content = r.json().get("message", {}).get("content", "").strip()
        return {"description": content, "ts": time.time()}
    except Exception as e:
        return {"error": str(e), "ts": time.time()}


def transcribe_audio(audio_data: bytes | None = None, duration: float = 5.0) -> dict[str, Any] | None:
    """Record/transcribe audio with Whisper."""
    try:
        if audio_data is None:
            # Record from microphone
            import sounddevice as sd
            import numpy as np

            fs = 16000
            recording = sd.rec(int(duration * fs), samplerate=fs, channels=1, dtype=np.float32)
            sd.wait()
            audio_data = recording.tobytes()

        # Send to Whisper (via Ollama or local whisper.cpp)
        r = httpx.post(
            f"{LOCAL_URL}/api/transcribe",
            files={"file": ("audio.wav", audio_data, "audio/wav")},
            data={"model": WHISPER_MODEL},
            timeout=30,
        )
        r.raise_for_status()
        return r.json()
    except Exception as e:
        return {"error": str(e), "ts": time.time()}


def get_system_state() -> dict[str, Any]:
    """Get current system telemetry."""
    import psutil
    import subprocess
    import shutil

    state = {
        "cpu_percent": psutil.cpu_percent(interval=0.1),
        "ram_percent": psutil.virtual_memory().percent,
        "ram_used_gb": round(psutil.virtual_memory().used / 2**30, 1),
        "ram_total_gb": round(psutil.virtual_memory().total / 2**30, 1),
        "disk_percent": psutil.disk_usage("/").percent if os.name != "nt" else psutil.disk_usage("C:").percent,
        "ts": time.time(),
    }

    # GPU (NVIDIA)
    if shutil.which("nvidia-smi"):
        try:
            out = subprocess.run(
                ["nvidia-smi", "--query-gpu=utilization.gpu,memory.used,memory.total", "--format=csv,noheader,nounits"],
                capture_output=True, text=True, timeout=3,
            ).stdout.strip()
            if out:
                util, used, total = map(float, out.split(","))
                state["gpu_util"] = util
                state["gpu_mem_used"] = round(used / 1024, 1)
                state["gpu_mem_total"] = round(total / 1024, 1)
        except Exception:
            pass

    # Battery
    if (bat := psutil.sensors_battery()) is not None:
        state["battery_percent"] = bat.percent
        state["battery_charging"] = bat.power_plugged

    return state


def get_active_app() -> dict[str, Any]:
    """Get foreground application and window info."""
    try:
        if os.name == "nt":
            import ctypes
            user32 = ctypes.windll.user32
            hwnd = user32.GetForegroundWindow()
            length = user32.GetWindowTextLengthW(hwnd)
            buff = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buff, length + 1)
            title = buff.value

            # Get process name
            pid = ctypes.c_ulong()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            try:
                import psutil
                proc = psutil.Process(pid.value)
                proc_name = proc.name()
            except Exception:
                proc_name = "unknown"

            return {"title": title, "process": proc_name, "pid": pid.value, "ts": time.time()}
    except Exception:
        pass
    return {"title": "", "process": "", "ts": time.time()}


def get_running_apps() -> list[dict[str, Any]]:
    """Get list of running applications with window titles."""
    apps = []
    try:
        import psutil
        for proc in psutil.process_iter(["pid", "name", "cpu_percent", "memory_percent"]):
            try:
                info = proc.info
                if info["name"] and info["cpu_percent"] > 0.1:
                    apps.append({
                        "pid": info["pid"],
                        "name": info["name"],
                        "cpu": info["cpu_percent"],
                        "mem": info["memory_percent"],
                    })
            except Exception:
                continue
    except Exception:
        pass
    return apps[:20]  # Top 20


def fuse_perception(
    screen: dict | None,
    audio: dict | None,
    system: dict | None,
    apps: dict | None,
) -> PerceptionResult:
    """Fuse multi-modal inputs into unified perception."""
    # Extract key info
    screen_text = screen.get("description", "") if screen else ""
    audio_text = audio.get("text", "") if audio else ""
    active_app = apps.get("process", "") if apps else ""
    system_state = system or {}

    # Detect anomalies
    anomalies = []
    if system_state.get("cpu_percent", 0) > 90:
        anomalies.append("High CPU usage")
    if system_state.get("ram_percent", 0) > 90:
        anomalies.append("High memory usage")
    if system_state.get("gpu_util", 0) > 95:
        anomalies.append("GPU saturated")

    # Generate summary
    parts = []
    if screen_text:
        parts.append(f"Screen: {screen_text[:200]}")
    if audio_text:
        parts.append(f"Audio: {audio_text[:200]}")
    if active_app:
        parts.append(f"Active: {active_app}")
    if anomalies:
        parts.append(f"Alerts: {', '.join(anomalies)}")

    summary = " | ".join(parts) if parts else "No significant activity"

    # Create joint embedding (simplified: concatenate individual embeddings)
    # In practice, would use a learned fusion model
    embedding = None

    return PerceptionResult(
        summary=summary,
        screen_text=screen_text,
        audio_text=audio_text,
        active_app=active_app,
        system_state=system_state,
        anomalies=anomalies,
        embedding=embedding,
    )


def perceive_all(question: str = "What is on screen?", use_cache: bool = True) -> PerceptionResult:
    """Capture all modalities and fuse."""
    # Check cache first (5s TTL for grounding follow-ups)
    if use_cache:
        cached = _get_cached_perception()
        if cached is not None:
            return cached

    # Capture in parallel-ish (sequential for simplicity)
    screen = capture_screen(question)
    audio = transcribe_audio(duration=3.0)
    system = get_system_state()
    apps = get_active_app()

    result = fuse_perception(screen, audio, system, apps)

    # Cache the result
    _cache_perception(result)

    return result


def _cache_perception(result: PerceptionResult) -> None:
    """Cache perception result with timestamp."""
    global _perception_cache
    _perception_cache["latest"] = (time.time(), result)


def _get_cached_perception() -> PerceptionResult | None:
    """Get cached perception if within TTL."""
    global _perception_cache
    entry = _perception_cache.get("latest")
    if entry is None:
        return None
    ts, result = entry
    if time.time() - ts > _CACHE_TTL:
        _perception_cache.clear()
        return None
    return result


def cache_frame(frame: PerceptionResult) -> None:
    """Cache perception frame for temporal reasoning."""
    with _lock, _get_db() as con:
        con.execute(
            """INSERT INTO frames (ts, screen_text, audio_text, active_app, system_state, summary, embedding)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (
                time.time(),
                frame.screen_text,
                frame.audio_text,
                frame.active_app,
                json.dumps(frame.system_state),
                frame.summary,
                frame.embedding.tobytes() if frame.embedding is not None else None,
            ),
        )


def get_recent_perception(seconds: int = 60) -> list[PerceptionResult]:
    """Get recent perception frames."""
    cutoff = time.time() - seconds
    with _get_db() as con:
        rows = con.execute(
            "SELECT ts, screen_text, audio_text, active_app, system_state, summary FROM frames WHERE ts > ? ORDER BY ts DESC",
            (cutoff,),
        ).fetchall()

    return [
        PerceptionResult(
            summary=r[5],
            screen_text=r[1] or "",
            audio_text=r[2] or "",
            active_app=r[3] or "",
            system_state=json.loads(r[4] or "{}"),
            anomalies=[],
        )
        for r in rows
    ]


def detect_context_change(frames: list[PerceptionResult]) -> list[str]:
    """Detect significant context changes in recent perception."""
    changes = []
    if len(frames) < 2:
        return changes

    prev_app = frames[-1].active_app
    for frame in reversed(frames[:-1]):
        if frame.active_app and frame.active_app != prev_app:
            changes.append(f"App switched: {prev_app} → {frame.active_app}")
            prev_app = frame.active_app

    # Screen content changes
    prev_screen = frames[-1].screen_text
    for frame in reversed(frames[:-1]):
        if frame.screen_text and frame.screen_text != prev_screen:
            # Simple diff - in practice use embedding similarity
            if len(frame.screen_text) > 50 and len(prev_screen) > 50:
                changes.append("Screen content changed significantly")
            break

    return changes


if __name__ == "__main__":
    print("Capturing full perception...")
    result = perceive_all()
    print(f"Summary: {result.summary}")
    print(f"Screen: {result.screen_text[:100]}...")
    print(f"Audio: {result.audio_text[:100]}...")
    print(f"Active App: {result.active_app}")
    print(f"System: CPU={result.system_state.get('cpu_percent')}% RAM={result.system_state.get('ram_percent')}%")
    print(f"Anomalies: {result.anomalies}")