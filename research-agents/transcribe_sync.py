import whisper_timestamped as whisper
import json
import sys

AUDIO_PATH = "output/production/assets/audio/voiceover.mp3"
JSON_PATH = "output/production/assets/audio/timestamps.json"

print("Loading Whisper model (base)...")
audio = whisper.load_audio(AUDIO_PATH)
model = whisper.load_model("base", device="cpu")

print("Transcribing with word-level timestamps...")
result = whisper.transcribe(model, audio, beam_size=5, best_of=5, temperature=(0.0, 0.2, 0.4, 0.6, 0.8, 1.0))

# Save full output
with open(JSON_PATH, "w") as f:
    json.dump(result, f, indent=2)

print(f"Transcription complete! Saved to {JSON_PATH}")
