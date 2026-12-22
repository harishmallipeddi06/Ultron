#!/usr/bin/env python3
"""Train custom wake word model for openWakeWord.

Usage:
    python scripts/train_wake_word.py --wake-word "ultron" --output-dir models/wake_word
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("train_wake_word")


def install_dependencies() -> None:
    """Install required packages for training."""
    import subprocess
    pkgs = [
        "openwakeword[training]",
        "torch",
        "torchaudio",
    ]
    for pkg in pkgs:
        subprocess.run([sys.executable, "-m", "pip", "install", pkg], check=True)


def train_wake_word(
    wake_word: str,
    output_dir: str,
    positive_samples_dir: str | None = None,
    negative_samples_dir: str | None = None,
    epochs: int = 20,
    batch_size: int = 32,
    learning_rate: float = 1e-4,
) -> str:
    """Train a custom wake word model.

    Args:
        wake_word: The wake word phrase (e.g., "ultron", "hey ultron")
        output_dir: Directory to save the trained model
        positive_samples_dir: Directory with positive audio samples (optional, uses TTS if not provided)
        negative_samples_dir: Directory with negative audio samples (optional)
        epochs: Training epochs
        batch_size: Batch size
        learning_rate: Learning rate

    Returns:
        Path to the trained .onnx model
    """
    os.makedirs(output_dir, exist_ok=True)

    try:
        from openwakeword.training import train_model
        from openwakeword.utils import download_pretrained_models
    except ImportError:
        log.error("openWakeWord training dependencies not installed. Run with --install-deps")
        raise

    log.info("Training wake word: '%s'", wake_word)

    # Train the model
    model_path = train_model(
        target_phrase=wake_word,
        output_dir=output_dir,
        positive_samples_dir=positive_samples_dir,
        negative_samples_dir=negative_samples_dir,
        epochs=epochs,
        batch_size=batch_size,
        learning_rate=learning_rate,
    )

    log.info("Training complete. Model saved to: %s", model_path)
    return model_path


def generate_positive_samples(
    wake_word: str,
    output_dir: str,
    num_samples: int = 100,
    tts_engine: str = "edge",
) -> None:
    """Generate positive samples using TTS.

    Args:
        wake_word: The wake word phrase
        output_dir: Directory to save samples
        num_samples: Number of samples to generate
        tts_engine: TTS engine to use (edge, kokoro, espeak)
    """
    os.makedirs(output_dir, exist_ok=True)

    try:
        if tts_engine == "edge":
            import edge_tts
            import asyncio

            async def generate():
                for i in range(num_samples):
                    # Vary voice and speed
                    voices = ["en-US-AriaNeural", "en-US-GuyNeural", "en-GB-SoniaNeural", "en-AU-NatashaNeural"]
                    voice = voices[i % len(voices)]
                    rate = "+0%" if i % 3 == 0 else ("+10%" if i % 3 == 1 else "-10%")

                    communicate = edge_tts.Communicate(wake_word, voice, rate=rate)
                    await communicate.save(f"{output_dir}/positive_{i:04d}.wav")

            asyncio.run(generate())

        elif tts_engine == "kokoro":
            from kokoro import KPipeline
            import soundfile as sf
            import numpy as np

            pipeline = KPipeline(lang_code='a')
            for i in range(num_samples):
                audio_segments = list(pipeline(wake_word, voice='af_heart'))
                audio = np.concatenate([seg[2] for seg in audio_segments])
                sf.write(f"{output_dir}/positive_{i:04d}.wav", audio, 24000)

        elif tts_engine == "espeak":
            import subprocess
            for i in range(num_samples):
                subprocess.run([
                    "espeak-ng", "-v", "en-us", "-w",
                    f"{output_dir}/positive_{i:04d}.wav", wake_word
                ], check=True)

        log.info("Generated %d positive samples in %s", num_samples, output_dir)

    except Exception as e:
        log.error("Failed to generate samples: %s", e)
        raise


def main():
    parser = argparse.ArgumentParser(description="Train custom wake word for Ultron")
    parser.add_argument("--wake-word", default="ultron", help="Wake word phrase")
    parser.add_argument("--output-dir", default="models/wake_word", help="Output directory for model")
    parser.add_argument("--positive-dir", help="Directory with positive samples (optional)")
    parser.add_argument("--negative-dir", help="Directory with negative samples (optional)")
    parser.add_argument("--epochs", type=int, default=20, help="Training epochs")
    parser.add_argument("--batch-size", type=int, default=32, help="Batch size")
    parser.add_argument("--learning-rate", type=float, default=1e-4, help="Learning rate")
    parser.add_argument("--generate-samples", type=int, help="Generate N positive samples using TTS")
    parser.add_argument("--tts-engine", choices=["edge", "kokoro", "espeak"], default="edge", help="TTS engine for sample generation")
    parser.add_argument("--install-deps", action="store_true", help="Install training dependencies")

    args = parser.parse_args()

    if args.install_deps:
        install_dependencies()
        return

    if args.generate_samples:
        if not args.positive_dir:
            args.positive_dir = f"{args.output_dir}/positive_samples"
        generate_positive_samples(args.wake_word, args.positive_dir, args.generate_samples, args.tts_engine)

    model_path = train_wake_word(
        wake_word=args.wake_word,
        output_dir=args.output_dir,
        positive_samples_dir=args.positive_dir,
        negative_samples_dir=args.negative_dir,
        epochs=args.epochs,
        batch_size=args.batch_size,
        learning_rate=args.learning_rate,
    )

    print(f"\n✅ Model trained successfully!")
    print(f"   Model path: {model_path}")
    print(f"\nTo use with Ultron, set in config:")
    print(f"   wake_word_model_path: {model_path}")
    print(f"   wake_word_engine: openwakeword")


if __name__ == "__main__":
    main()