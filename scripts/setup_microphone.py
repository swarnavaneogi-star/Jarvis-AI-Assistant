"""Choose one microphone for Jarvis and check the wake phrase at a normal distance."""
import argparse
import math
import os
from pathlib import Path
import sys
import wave

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from core.audio_input import (
    input_devices, pcm_levels, save_input_device, select_input,
    validate_input, wake_threshold,
)


def record_check(audio, device, seconds):
    import pyaudio
    stream = audio.open(
        format=pyaudio.paInt16, channels=1, rate=16000,
        input=True, input_device_index=device.index, frames_per_buffer=1280,
    )
    try:
        def record(count):
            frames = []
            for _ in range(count):
                # An overflow is reported instead of hiding dropped audio in this test.
                frame = stream.read(1280, exception_on_overflow=True)
                if len(frame) != 2560:
                    raise OSError("Incomplete microphone frame; check discarded.")
                frames.append(frame)
            return b"".join(frames)

        print("Stay quiet for 2 seconds to measure the room level...", flush=True)
        quiet = record(25)
        print(
            f"Recording for {seconds:g} seconds. Stay at your normal sitting distance. "
            "Say 'Hey Jarvis', pause, then 'Open YouTube and play Moho'. "
            "Use your normal voice.", flush=True,
        )
        spoken = record(math.ceil(seconds / 0.08))
        return quiet, spoken
    finally:
        try:
            stream.stop_stream()
        finally:
            stream.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list", action="store_true", help="List microphone numbers without recording")
    parser.add_argument("--device", type=int, help="Choose this microphone number without prompting")
    parser.add_argument("--seconds", type=float, default=8, help="Speech recording length (4 to 20 seconds)")
    args = parser.parse_args(argv)
    if not math.isfinite(args.seconds) or not 4 <= args.seconds <= 20:
        parser.error("--seconds must be between 4 and 20")
    import pyaudio
    audio = pyaudio.PyAudio()
    try:
        threshold = wake_threshold()
        devices = input_devices(audio)
        print("Available microphone inputs:", flush=True)
        for item in devices:
            print(f"  {item.index}: {item.name} [{item.host_api}]", flush=True)
        if args.list:
            return 0
        if not devices:
            raise ValueError("No microphone input is available.")
        if args.device is None:
            try:
                current = select_input(audio)
            except (ValueError, OSError):
                current = None
            print("Choose the microphone you use in Chrome/ChatGPT, if listed.", flush=True)
            prompt = f"Input number [Enter for {current.index}: {current.name}]: " if current else "Input number: "
            choice = input(prompt).strip()
            number = current.index if not choice and current else int(choice)
        else:
            number = args.device
        matches = [item for item in devices if item.index == number]
        if len(matches) != 1:
            raise ValueError("Choose one of the listed microphone input numbers.")
        device = validate_input(audio, matches[0])
        override = os.getenv("JARVIS_MIC_DEVICE")
        if override is not None and int(override) != device.index:
            raise ValueError(
                "JARVIS_MIC_DEVICE overrides your selection. Remove it first with "
                "Remove-Item Env:JARVIS_MIC_DEVICE, then repeat setup."
            )
        print(f"Checking: {device.label}", flush=True)
        print("Loading wake detector before recording; no browser actions will run.", flush=True)
        from openwakeword.model import Model
        model = Model(wakeword_models=["hey_jarvis"], inference_framework="onnx")
        quiet, spoken = record_check(audio, device, args.seconds)
    except (ValueError, OSError, EOFError) as exc:
        print(f"Microphone setup failed: {exc}", file=sys.stderr, flush=True)
        return 1
    finally:
        audio.terminate()

    model.reset()
    scores = []
    import numpy as np
    # Include the quiet lead-in so the model receives the same temporal context.
    recording = quiet + spoken
    for offset in range(0, len(recording), 2560):
        scores.append(float(model.predict(np.frombuffer(recording[offset:offset + 2560], dtype="<i2"))["hey_jarvis"]))
    quiet_frames = len(quiet) // 2560
    quiet_maximum = max(scores[:quiet_frames], default=0.0)
    maximum = max(scores[quiet_frames:], default=0.0)
    room = pcm_levels(quiet)
    voice = pcm_levels(spoken)
    directory = ROOT / ".jarvis-debug"
    directory.mkdir(exist_ok=True)
    (directory / ".gitignore").write_text("*\n", encoding="utf-8")
    path = directory / "microphone_check.wav"
    with wave.open(str(path), "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(16000)
        writer.writeframes(recording)
    save_input_device(device)
    print(f"Saved microphone for both wake detection and commands: {device.label}", flush=True)
    print(f"Quiet RMS: {room['rms_dbfs']:.1f} dBFS", flush=True)
    print(f"Speech recording RMS: {voice['rms_dbfs']:.1f} dBFS; peak: {voice['peak_dbfs']:.1f} dBFS; clipped: {voice['clipped_percent']:.2f}%", flush=True)
    print(f"Maximum wake score during speech: {maximum:.2f}; threshold: {threshold:.2f}; detected: {maximum >= threshold}", flush=True)
    print(f"Maximum wake score during quiet sample: {quiet_maximum:.2f}", flush=True)
    if quiet_maximum >= threshold:
        print("The detector also triggered during the quiet sample; this is false-wake evidence, not a successful distance calibration.", flush=True)
    print(f"Distance-test recording: {path} (last_command.wav was not changed)", flush=True)
    print("Levels alone do not prove that the words are clear. Replay this file if detection failed.", flush=True)
    print("Setup is saved; you do not need to repeat it for every launch.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
