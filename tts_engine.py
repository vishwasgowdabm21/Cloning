"""
TTS Engine — Free text-to-speech for test runs.
Produces voiceover MP3 without ElevenLabs.

Engines (in quality order):
  edge     — Best free option. Uses Microsoft Edge cloud voices. Sounds professional.
             No API key. Needs internet. pip install edge-tts   ← DEFAULT
  kokoro   — Best offline quality (~500MB model, needs Python 3.10+). pip install kokoro-onnx soundfile
  coqui    — Good offline quality. pip install TTS
  pyttsx3  — Basic, fully offline, zero setup. pip install pyttsx3

Usage:
  python tts_engine.py "Your script text here" --out voiceover.mp3
  python tts_engine.py --file script.txt --out voiceover.mp3 --engine edge

In run_video.py:
  python run_video.py "FTX collapse" --audio voiceover.mp3   # use your own file
  python run_video.py "FTX collapse" --tts                   # auto-generate with edge-tts
"""

from __future__ import annotations

import argparse
import os
import re
import sys
import tempfile
from pathlib import Path

TTS_ENGINE = os.getenv("TTS_ENGINE", "edge")


async def tts_edge(text: str, output_path: str, voice: str = "en-US-AndrewMultilingualNeural") -> bool:
    """
    edge-tts — Microsoft Edge cloud voices. Free, no API key, excellent quality.
    Voices: en-US-AndrewMultilingualNeural (male, documentary tone)
            en-US-JennyNeural (female, clear)
            en-GB-RyanNeural (British male)
            en-AU-WilliamNeural (Australian male)
    List all: edge-tts --list-voices
    Install: pip install edge-tts
    """
    try:
        import edge_tts
    except ImportError:
        print("[TTS] edge-tts not installed. Run: pip install edge-tts")
        return False

    try:
        print(f"[TTS] edge-tts generating speech (voice: {voice})...")
        communicate = edge_tts.Communicate(text, voice)
        mp3_path = output_path if output_path.endswith(".mp3") else output_path + ".mp3"
        await communicate.save(mp3_path)
        if not output_path.endswith(".mp3"):
            import shutil
            shutil.move(mp3_path, output_path)
        print(f"[TTS] ✅ Saved: {output_path}")
        return True
    except Exception as e:
        print(f"[TTS] edge-tts failed: {e}")
        return False


def clean_script_for_tts(text: str) -> str:
    """Strip [VISUAL:] cues and [BEAT] markers — TTS only needs spoken words."""
    text = re.sub(r"\[VISUAL:[^\]]+\]", "", text)
    text = re.sub(r"\[BEAT\]", "...", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def tts_kokoro(text: str, output_path: str, voice: str = "af_heart") -> bool:
    """
    Kokoro — highest quality open-source TTS. Sounds close to ElevenLabs.
    Install: pip install kokoro-onnx soundfile
    Models download automatically on first use (~500MB).
    Voices: af_heart, af_bella, am_adam, bf_emma, bm_george (+ more)
    """
    try:
        from kokoro_onnx import Kokoro
        import soundfile as sf
        import numpy as np
    except ImportError:
        print("[TTS] kokoro-onnx not installed.")
        print("  Install: pip install kokoro-onnx soundfile")
        return False

    try:
        print(f"[TTS] Kokoro generating speech (voice: {voice})...")
        kokoro = Kokoro("kokoro-v0_19.onnx", "voices.bin")
        samples, sample_rate = kokoro.create(text, voice=voice, speed=1.0, lang="en-us")
        sf.write(output_path, samples, sample_rate)

        # Convert to MP3 if output is .mp3
        if output_path.endswith(".mp3"):
            _wav_to_mp3(output_path.replace(".mp3", ".wav"), output_path)

        print(f"[TTS] ✅ Saved: {output_path}")
        return True
    except Exception as e:
        print(f"[TTS] Kokoro failed: {e}")
        return False


def tts_coqui(text: str, output_path: str, model: str = "tts_models/en/ljspeech/tacotron2-DDC") -> bool:
    """
    Coqui TTS — good quality, many voices and models.
    Install: pip install TTS
    Models download automatically on first use.
    """
    try:
        from TTS.api import TTS
    except ImportError:
        print("[TTS] Coqui TTS not installed.")
        print("  Install: pip install TTS")
        return False

    try:
        print(f"[TTS] Coqui generating speech (model: {model})...")
        wav_path = output_path.replace(".mp3", ".wav") if output_path.endswith(".mp3") else output_path
        tts = TTS(model_name=model, progress_bar=False)
        tts.tts_to_file(text=text, file_path=wav_path)

        if output_path.endswith(".mp3"):
            _wav_to_mp3(wav_path, output_path)

        print(f"[TTS] ✅ Saved: {output_path}")
        return True
    except Exception as e:
        print(f"[TTS] Coqui failed: {e}")
        return False


def tts_pyttsx3(text: str, output_path: str) -> bool:
    """
    pyttsx3 — basic offline TTS using system voices. Zero quality, but zero setup.
    Install: pip install pyttsx3
    Good for quick pipeline testing — just checks timing, not quality.
    """
    try:
        import pyttsx3
    except ImportError:
        print("[TTS] pyttsx3 not installed.")
        print("  Install: pip install pyttsx3")
        return False

    try:
        print("[TTS] pyttsx3 generating speech (system voice)...")
        engine = pyttsx3.init()
        engine.setProperty("rate", 150)  # words per minute
        engine.setProperty("volume", 0.9)

        # pyttsx3 saves as wav, then we convert
        wav_path = output_path.replace(".mp3", ".wav") if output_path.endswith(".mp3") else output_path
        engine.save_to_file(text, wav_path)
        engine.runAndWait()

        if output_path.endswith(".mp3"):
            _wav_to_mp3(wav_path, output_path)

        print(f"[TTS] ✅ Saved: {output_path}")
        return True
    except Exception as e:
        print(f"[TTS] pyttsx3 failed: {e}")
        return False


def _wav_to_mp3(wav_path: str, mp3_path: str):
    """Convert WAV to MP3 using ffmpeg."""
    import subprocess
    subprocess.run(
        ["ffmpeg", "-i", wav_path, "-q:a", "2", mp3_path, "-y", "-loglevel", "error"],
        check=True,
    )
    Path(wav_path).unlink(missing_ok=True)


async def generate_async(text: str, output_path: str, engine: str = None) -> bool:
    """
    Async version — use this when calling from within an async context (e.g. run_video.py).
    Falls back through: edge → kokoro → coqui → pyttsx3.
    """
    clean = clean_script_for_tts(text)
    engine = engine or TTS_ENGINE

    print(f"[TTS] Engine: {engine} | Words: {len(clean.split())}")

    if engine == "edge":
        result = await tts_edge(clean, output_path)
        if result:
            return True
        print("[TTS] Falling back to pyttsx3...")
        return tts_pyttsx3(clean, output_path)

    elif engine == "kokoro":
        if tts_kokoro(clean, output_path):
            return True
        print("[TTS] Falling back to edge...")
        result = await tts_edge(clean, output_path)
        if result:
            return True
        print("[TTS] Falling back to pyttsx3...")
        return tts_pyttsx3(clean, output_path)

    elif engine == "coqui":
        if tts_coqui(clean, output_path):
            return True
        print("[TTS] Falling back to pyttsx3...")
        return tts_pyttsx3(clean, output_path)

    elif engine == "pyttsx3":
        return tts_pyttsx3(clean, output_path)

    else:
        print(f"[TTS] Unknown engine '{engine}'. Options: edge, kokoro, coqui, pyttsx3")
        return False


def generate(text: str, output_path: str, engine: str = None) -> bool:
    """Sync wrapper — use when NOT inside an async event loop."""
    import asyncio
    return asyncio.run(generate_async(text, output_path, engine))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Open-source TTS for Claw Bot test runs")
    parser.add_argument("text", nargs="?", help="Text to speak")
    parser.add_argument("--file", help="Read text from script file")
    parser.add_argument("--out", default="voiceover.mp3", help="Output MP3 path")
    parser.add_argument("--engine", default=TTS_ENGINE, choices=["kokoro", "coqui", "pyttsx3"])
    args = parser.parse_args()

    if args.file:
        text = Path(args.file).read_text(encoding="utf-8")
    elif args.text:
        text = args.text
    else:
        parser.print_help()
        sys.exit(1)

    success = generate(text, args.out, engine=args.engine)
    sys.exit(0 if success else 1)
