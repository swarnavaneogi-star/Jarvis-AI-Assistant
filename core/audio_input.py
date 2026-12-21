"""Shared microphone selection and raw PCM measurements for both voice stages."""
from dataclasses import dataclass
from functools import lru_cache
import json
import math
import os
from pathlib import Path
import tempfile

import numpy as np

CONFIG_PATH = Path(__file__).resolve().parents[1] / ".jarvis-voice.json"


@dataclass(frozen=True)
class InputDevice:
    index: int
    name: str
    host_api: str

    @property
    def label(self):
        return f"{self.name} [{self.host_api}; input {self.index}]"


def read_preferences():
    try:
        preferences = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        raise ValueError(f"Cannot read {CONFIG_PATH.name}: {exc}") from exc
    if not isinstance(preferences, dict):
        raise ValueError(f"{CONFIG_PATH.name} must contain a JSON object.")
    return preferences


def wake_threshold():
    # openWakeWord's pretrained models use 0.5 as their documented starting point.
    value = float(os.getenv("JARVIS_WAKE_THRESHOLD", "0.5"))
    if not math.isfinite(value) or not 0 < value <= 1:
        raise ValueError("JARVIS_WAKE_THRESHOLD must be above 0 and at most 1.")
    return value


def _device(audio, info):
    return InputDevice(
        int(info["index"]), str(info["name"]),
        str(audio.get_host_api_info_by_index(int(info["hostApi"]))["name"]),
    )


def input_devices(audio):
    return [
        _device(audio, info)
        for index in range(audio.get_device_count())
        if (info := audio.get_device_info_by_index(index))["maxInputChannels"] > 0
    ]


def validate_input(audio, device):
    import pyaudio
    try:
        supported = audio.is_format_supported(
            16000, input_device=device.index, input_channels=1,
            input_format=pyaudio.paInt16,
        )
    except (ValueError, OSError) as exc:
        raise ValueError(f"{device.label} cannot record 16 kHz mono: {exc}") from exc
    if not supported:
        raise ValueError(f"{device.label} cannot record 16 kHz mono.")
    return device


def select_input(audio):
    devices = input_devices(audio)
    override = os.getenv("JARVIS_MIC_DEVICE")
    saved = read_preferences().get("microphone")
    if override is not None:
        try:
            index = int(override)
        except ValueError as exc:
            raise ValueError("JARVIS_MIC_DEVICE must be an input device number.") from exc
        matches = [item for item in devices if item.index == index]
    elif saved is not None:
        if not isinstance(saved, dict) or not all(
            isinstance(saved.get(key), str) for key in ("name", "host_api")
        ):
            raise ValueError("Invalid saved microphone; run scripts/setup_microphone.py again.")
        # Device numbers can change after a reboot or plugging in a headset.
        matches = [item for item in devices
                   if item.name == saved["name"] and item.host_api == saved["host_api"]]
    else:
        index = int(audio.get_default_input_device_info()["index"])
        matches = [item for item in devices if item.index == index]
    if len(matches) != 1:
        raise ValueError(
            "The selected microphone is unavailable or ambiguous. "
            "Run .\\.venv\\Scripts\\python.exe scripts/setup_microphone.py "
            "to choose it again."
        )
    return validate_input(audio, matches[0])


@lru_cache(maxsize=1)
def get_input_device():
    """Freeze the selected device for this process, shared by wake and commands."""
    import pyaudio
    audio = pyaudio.PyAudio()
    try:
        device = select_input(audio)
    finally:
        audio.terminate()
    print(f"Microphone for wake and commands: {device.label}", flush=True)
    return device


def save_input_device(device):
    preferences = read_preferences()
    preferences["microphone"] = {"name": device.name, "host_api": device.host_api}
    destination = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=CONFIG_PATH.parent,
            prefix=".jarvis-voice-", suffix=".tmp", delete=False,
        ) as file:
            destination = Path(file.name)
            json.dump(preferences, file, indent=2)
            file.write("\n")
        os.replace(destination, CONFIG_PATH)
    finally:
        if destination is not None:
            destination.unlink(missing_ok=True)
    get_input_device.cache_clear()


def pcm_levels(pcm):
    """Report digital levels, not speech intelligibility or microphone distance."""
    samples = np.frombuffer(pcm, dtype="<i2").astype(np.float32)
    if not samples.size:
        return {"rms_dbfs": -120.0, "peak_dbfs": -120.0, "clipped_percent": 0.0}
    absolute = np.abs(samples)
    rms = float(np.sqrt(np.mean(samples * samples))) / 32768
    peak = float(np.max(absolute)) / 32768
    return {
        "rms_dbfs": 20 * math.log10(max(rms, 1e-6)),
        "peak_dbfs": 20 * math.log10(max(peak, 1e-6)),
        "clipped_percent": float(np.mean(absolute >= 32760) * 100),
    }
