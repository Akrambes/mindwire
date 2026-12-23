# verify_pipeline.py
# Checks the whole text path without a microphone: a Windows voice reads known
# sentences, the speech model transcribes them, and the cleaned result is compared.
# Run from the project folder:  scripts\python.cmd scripts\verify_pipeline.py

import os
import subprocess
import sys
import time
import wave

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))

from whisper_key.config_manager import ConfigManager
from whisper_key.model_registry import ModelRegistry
from whisper_key.voice_activity_detection import VadManager
from whisper_key.whisper_engine import WhisperEngine
from whisper_key.text_postprocess import postprocess

SCRATCH = os.path.join(os.environ.get('TEMP', '.'), 'mindwire-verify')
os.makedirs(SCRATCH, exist_ok=True)

TEST_CASES = [
    # (spoken text fed to TTS, phrases that MUST appear in cleaned output, phrases that must NOT)
    ("Hello world, this is a test of the local dictation system.",
     ["hello world", "test", "local dictation system"], []),
    ("Um, I think, uh, we should meet tomorrow at three PM to, um, discuss the quarterly report.",
     ["meet tomorrow", "discuss the quarterly report"], [" um", " uh"]),
    ("The quick brown fox jumps over the lazy dog.",
     ["quick brown fox", "lazy dog"], []),
]


def tts_to_wav(text: str, path: str):
    ps = (
        "Add-Type -AssemblyName System.Speech; "
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        f"$s.SetOutputToWaveFile('{path}', (New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000,[System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen,[System.Speech.AudioFormat.AudioChannel]::Mono))); "
        f"$s.Speak('{text}'); $s.Dispose()"
    )
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True, capture_output=True)


def load_wav_float32(path: str) -> np.ndarray:
    with wave.open(path, 'rb') as w:
        assert w.getframerate() == 16000, f"expected 16kHz, got {w.getframerate()}"
        frames = w.readframes(w.getnframes())
    audio = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
    return audio


def gpu_vram_mb() -> int:
    try:
        out = subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, check=True)
        return int(out.stdout.strip().splitlines()[0])
    except Exception:
        return -1


def main():
    cm = ConfigManager(quiet=True)
    wcfg = cm.get_whisper_config()
    pcfg = cm.get_postprocess_config()
    print(f"Config: model={wcfg['model']} device={wcfg['device']} compute={wcfg['compute_type']} "
          f"lang={wcfg.get('language')} ollama={'ON:' + (pcfg.get('ollama') or {}).get('model', '?') if (pcfg.get('ollama') or {}).get('enabled') else 'OFF'}")

    vram_before = gpu_vram_mb()
    registry = ModelRegistry(whisper_models_config=wcfg.get('models', {}), streaming_models_config={})
    vad = VadManager(vad_precheck_enabled=False, vad_realtime_enabled=False,
                     vad_onset_threshold=0.7, vad_offset_threshold=0.55,
                     vad_min_speech_duration=0.1, vad_silence_timeout_seconds=999.0)

    t0 = time.time()
    engine = WhisperEngine(
        model_key=wcfg['model'], device=wcfg['device'], compute_type=wcfg['compute_type'],
        language=wcfg.get('language') if wcfg.get('language') != 'auto' else 'en',
        beam_size=wcfg.get('beam_size', 5), initial_prompt='', hotwords=[],
        task='transcribe', vad_manager=vad, model_registry=registry)
    # warmup: force model load with a short silence
    _ = engine.transcribe_audio(np.zeros(16000, dtype=np.float32))
    load_s = time.time() - t0
    vram_model = gpu_vram_mb()
    print(f"Model loaded + warmed in {load_s:.1f}s | VRAM: {vram_before} -> {vram_model} MB (+{vram_model - vram_before})")

    failures = 0
    for i, (text, must_have, must_not) in enumerate(TEST_CASES, 1):
        wav = os.path.join(SCRATCH, f"case{i}.wav")
        if not os.path.exists(wav):
            tts_to_wav(text, wav)
        audio = load_wav_float32(wav)

        t_asr = time.time()
        result = engine.transcribe_audio(audio)
        asr_s = time.time() - t_asr
        raw = result[0] if isinstance(result, tuple) else result
        raw = raw or ''

        t_post = time.time()
        cleaned = postprocess(raw, pcfg)
        post_s = time.time() - t_post

        low = ' ' + cleaned.lower() + ' '
        missing = [m for m in must_have if m not in low]
        present = [m for m in must_not if m in low.replace('.', ' ').replace(',', ' ')]
        ok = not missing and not present
        failures += 0 if ok else 1
        status = 'PASS' if ok else 'FAIL'
        print(f"\n[{status}] case {i} ({len(audio)/16000:.1f}s audio) ASR={asr_s:.2f}s cleanup={post_s:.2f}s total={asr_s + post_s:.2f}s")
        print(f"   raw:     {raw.strip()}")
        print(f"   cleaned: {cleaned.strip()}")
        if missing:
            print(f"   MISSING: {missing}")
        if present:
            print(f"   FILLERS REMAIN: {present}")

    vram_peak = gpu_vram_mb()
    print(f"\nVRAM now: {vram_peak} MB used")
    print("RESULT:", "ALL PASS" if failures == 0 else f"{failures} FAILURES")
    return 0 if failures == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
