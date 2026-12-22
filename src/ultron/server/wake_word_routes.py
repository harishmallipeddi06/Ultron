"""Wake word training API routes."""

from __future__ import annotations

import logging
import os
import tempfile
import threading
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, BackgroundTasks, HTTPException, UploadFile, File, Form
from pydantic import BaseModel

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/v1/wake-word", tags=["wake-word"])


# ---- Request/Response models ----

class TrainWakeWordRequest(BaseModel):
    wake_word: str = "ultron"
    epochs: int = 20
    batch_size: int = 32
    learning_rate: float = 1e-4
    generate_samples: int = 100
    tts_engine: str = "edge"


class TrainWakeWordResponse(BaseModel):
    success: bool
    model_path: Optional[str] = None
    error: Optional[str] = None
    job_id: Optional[str] = None


class TrainingStatusResponse(BaseModel):
    job_id: str
    status: str  # pending, running, completed, failed
    progress: float = 0.0
    message: str = ""
    model_path: Optional[str] = None


# In-memory job store (in production, use Redis or persistent storage)
_training_jobs: Dict[str, Dict[str, Any]] = {}


def _run_training_job(job_id: str, request: TrainWakeWordRequest) -> None:
    """Background training job."""
    _training_jobs[job_id] = {
        "status": "running",
        "progress": 0.0,
        "message": "Starting training...",
        "model_path": None,
    }

    try:
        import sys
        # Add src to path
        sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent / "src"))

        from scripts.train_wake_word import train_wake_word, generate_positive_samples

        wake_word = request.wake_word
        output_dir = Path.home() / ".ultron" / "wake_word" / wake_word
        output_dir.mkdir(parents=True, exist_ok=True)

        positive_dir = output_dir / "positive_samples"
        _training_jobs[job_id]["message"] = "Generating positive samples..."
        _training_jobs[job_id]["progress"] = 0.1

        generate_positive_samples(
            wake_word=wake_word,
            output_dir=str(positive_dir),
            num_samples=request.generate_samples,
            tts_engine=request.tts_engine,
        )

        _training_jobs[job_id]["message"] = "Training model..."
        _training_jobs[job_id]["progress"] = 0.3

        model_path = train_wake_word(
            wake_word=wake_word,
            output_dir=str(output_dir),
            positive_samples_dir=str(positive_dir),
            epochs=request.epochs,
            batch_size=request.batch_size,
            learning_rate=request.learning_rate,
        )

        _training_jobs[job_id] = {
            "status": "completed",
            "progress": 1.0,
            "message": "Training completed successfully",
            "model_path": str(model_path),
        }

        logger.info("Wake word training job %s completed: %s", job_id, model_path)

    except Exception as e:
        logger.error("Wake word training job %s failed: %s", job_id, e)
        _training_jobs[job_id] = {
            "status": "failed",
            "progress": 0.0,
            "message": f"Training failed: {str(e)}",
            "model_path": None,
        }


@router.post("/train", response_model=TrainWakeWordResponse)
async def train_wake_word_endpoint(
    request: TrainWakeWordRequest,
    background_tasks: BackgroundTasks,
) -> TrainWakeWordResponse:
    """Start wake word model training in background."""
    job_id = str(uuid.uuid4())[:8]

    # Start training in background
    background_tasks.add_task(_run_training_job, job_id, request)

    return TrainWakeWordResponse(
        success=True,
        job_id=job_id,
        message="Training started in background",
    )


@router.get("/train/status/{job_id}", response_model=TrainingStatusResponse)
async def get_training_status(job_id: str) -> TrainingStatusResponse:
    """Get status of a training job."""
    job = _training_jobs.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Training job not found")

    return TrainingStatusResponse(
        job_id=job_id,
        status=job["status"],
        progress=job["progress"],
        message=job["message"],
        model_path=job["model_path"],
    )


@router.post("/train/quick", response_model=TrainWakeWordResponse)
async def quick_train_wake_word(
    wake_word: str = Form(...),
    generate_samples: int = Form(100),
    tts_engine: str = Form("edge"),
) -> TrainWakeWordResponse:
    """Quick training endpoint using form data (for direct form submission)."""
    request = TrainWakeWordRequest(
        wake_word=wake_word,
        generate_samples=generate_samples,
        tts_engine=tts_engine,
    )

    job_id = str(uuid.uuid4())[:8]
    # We'll run this synchronously for quick endpoint
    try:
        import sys
        sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent / "src"))

        from scripts.train_wake_word import train_wake_word as train_fn, generate_positive_samples

        output_dir = Path.home() / ".ultron" / "wake_word" / wake_word
        output_dir.mkdir(parents=True, exist_ok=True)

        positive_dir = output_dir / "positive_samples"
        generate_positive_samples(wake_word, str(positive_dir), generate_samples, tts_engine)

        model_path = train_fn(
            wake_word=wake_word,
            output_dir=str(output_dir),
            positive_samples_dir=str(positive_dir),
        )

        return TrainWakeWordResponse(success=True, model_path=str(model_path))

    except Exception as e:
        logger.error("Quick wake word training failed: %s", e)
        return TrainWakeWordResponse(success=False, error=str(e))


@router.get("/models")
async def list_wake_word_models() -> Dict[str, List[Dict[str, Any]]]:
    """List available trained wake word models."""
    models_dir = Path.home() / ".ultron" / "wake_word"
    models = []

    if models_dir.exists():
        for model_dir in models_dir.iterdir():
            if model_dir.is_dir():
                # Find .onnx files
                for onnx_file in model_dir.glob("*.onnx"):
                    models.append({
                        "name": model_dir.name,
                        "path": str(onnx_file),
                        "wake_word": model_dir.name,
                        "size_mb": round(onnx_file.stat().st_size / (1024 * 1024), 2),
                    })

    return {"models": models}


@router.delete("/models/{model_name}")
async def delete_wake_word_model(model_name: str) -> Dict[str, str]:
    """Delete a trained wake word model."""
    models_dir = Path.home() / ".ultron" / "wake_word"
    model_dir = models_dir / model_name

    if not model_dir.exists():
        raise HTTPException(status_code=404, detail="Model not found")

    import shutil
    shutil.rmtree(model_dir)

    return {"message": f"Model {model_name} deleted"}


@router.post("/enroll")
async def enroll_wake_word(
    wake_word: str = Form(...),
    audio_files: List[UploadFile] = File(...),
    tts_engine: str = Form("edge"),
    generate_samples: int = Form(50),
) -> TrainWakeWordResponse:
    """Enroll a custom wake word with user-provided audio samples.

    This endpoint accepts user-recorded audio files and combines them with
    TTS-generated samples for training.
    """
    job_id = str(uuid.uuid4())[:8]

    try:
        import sys
        sys.path.insert(0, str(Path(__file__).parent.parent.parent.parent / "src"))

        from scripts.train_wake_word import train_wake_word as train_fn, generate_positive_samples

        output_dir = Path.home() / ".ultron" / "wake_word" / wake_word
        output_dir.mkdir(parents=True, exist_ok=True)

        # Save uploaded audio files
        positive_dir = output_dir / "positive_samples"
        positive_dir.mkdir(parents=True, exist_ok=True)

        for i, audio_file in enumerate(audio_files):
            content = await audio_file.read()
            (positive_dir / f"user_{i:04d}.wav").write_bytes(content)

        # Generate additional samples with TTS
        generate_positive_samples(wake_word, str(positive_dir), generate_samples, tts_engine)

        # Train
        model_path = train_fn(
            wake_word=wake_word,
            output_dir=str(output_dir),
            positive_samples_dir=str(positive_dir),
        )

        return TrainWakeWordResponse(success=True, model_path=str(model_path))

    except Exception as e:
        logger.error("Wake word enrollment failed: %s", e)
        return TrainWakeWordResponse(success=False, error=str(e))


@router.get("/test/{model_name}")
async def test_wake_word_model(model_name: str) -> Dict[str, Any]:
    """Test a trained wake word model with live microphone (returns test info)."""
    models_dir = Path.home() / ".ultron" / "wake_word"
    model_dir = models_dir / model_name

    if not model_dir.exists():
        raise HTTPException(status_code=404, detail="Model not found")

    onnx_files = list(model_dir.glob("*.onnx"))
    if not onnx_files:
        raise HTTPException(status_code=404, detail="No .onnx model found")

    return {
        "model_name": model_name,
        "model_path": str(onnx_files[0]),
        "test_endpoint": "/v1/wake-word/test/live",
        "message": "Use WebSocket /v1/wake-word/test/live for real-time testing",
    }


@router.post("/reload")
async def reload_wake_word_model(request: Request) -> Dict[str, Any]:
    """Trigger hot-reload of wake word model on desktop app."""
    try:
        # Get the desktop app instance from app state
        app = request.app
        # Try to access the desktop app if running
        if hasattr(app.state, "desktop_app") and app.state.desktop_app:
            desktop_app = app.state.desktop_app
            if hasattr(desktop_app, "_wake_word") and desktop_app._wake_word:
                desktop_app._wake_word.reload_model()
                return {"success": True, "message": "Wake word model reloaded"}

        # If not running as desktop app, just return success (frontend will handle)
        return {"success": True, "message": "Reload signal sent (desktop app may not be running)"}
    except Exception as e:
        logger.error("Failed to reload wake word model: %s", e)
        return {"success": False, "error": str(e)}
