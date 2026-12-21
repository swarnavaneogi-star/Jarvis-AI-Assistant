"""Capture complete commands using voiced/unvoiced 30 ms PCM frames."""
from collections import deque
from dataclasses import dataclass
import math


@dataclass
class Capture:
    pcm: bytes
    seconds: float
    hit_limit: bool = False


def capture_command(source, vad, silence_seconds=1.5, start_timeout=5.0, limit_seconds=20.0):
    if source.SAMPLE_RATE != 16000 or source.SAMPLE_WIDTH != 2:
        raise ValueError("Command capture requires 16 kHz, 16-bit mono input.")
    if not 0.5 <= silence_seconds <= 5.0:
        raise ValueError("The command pause must be between 0.5 and 5 seconds.")
    frame_samples = 480
    frame_seconds = 0.03
    pre_roll = deque(maxlen=10)
    onset = deque(maxlen=5)
    frames = []
    silence_frames = 0
    waited = 0
    max_wait = math.ceil(start_timeout / frame_seconds)
    max_frames = math.ceil(limit_seconds / frame_seconds)
    end_frames = math.ceil(silence_seconds / frame_seconds)
    started = False
    while True:
        frame = source.stream.read(frame_samples)
        if len(frame) != frame_samples * 2:
            raise OSError("The microphone stopped mid-frame; incomplete command discarded.")
        voiced = bool(vad.is_speech(frame, 16000))
        if not started:
            waited += 1
            pre_roll.append(frame)
            onset.append(voiced)
            if sum(onset) >= 3:
                started = True
                frames.extend(pre_roll)
            elif waited >= max_wait:
                return Capture(b"", 0.0)
            continue
        frames.append(frame)
        silence_frames = 0 if voiced else silence_frames + 1
        if silence_frames >= end_frames:
            break
        if len(frames) >= max_frames:
            return Capture(b"".join(frames), len(frames) * frame_seconds, True)
    return Capture(b"".join(frames), len(frames) * frame_seconds)
