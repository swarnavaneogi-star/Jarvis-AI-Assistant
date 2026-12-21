import os
import numpy as np
import pyaudio
from openwakeword.model import Model
from core.audio_input import get_input_device, pcm_levels, wake_threshold


class WakeWordDetector:
    def __init__(self):
        self.device = get_input_device()
        self.threshold = wake_threshold()
        self.model = Model(
            wakeword_models=["hey_jarvis"],
            inference_framework="onnx",
        )

        self.audio = pyaudio.PyAudio()
        self.stream = None
        self.closed = False

    def wait_for_wake_word(self) -> bool:
        if self.closed:
            raise RuntimeError("The wake-word detector has been closed.")

        # Each stream is a new listening session; discard previous model history.
        self.model.reset()
        self.stream = self.audio.open(
            format=pyaudio.paInt16,
            channels=1,
            rate=16000,
            input=True,
            input_device_index=self.device.index,
            frames_per_buffer=1280,
        )

        try:
            print(
                "[WAKE LISTENING] Say 'Hey Jarvis' once, "
                "then wait for 'Listening... speak now.'",
                flush=True,
            )
            print(f"Wake threshold: {self.threshold:.2f}; microphone: {self.device.label}", flush=True)
            report_frames = 0
            best_score = 0.0
            peak_dbfs = -120.0
            while True:
                audio_data = self.stream.read(
                    1280,
                    exception_on_overflow=False,
                )
                if len(audio_data) != 2560:
                    raise OSError("Incomplete wake microphone frame; listening stopped.")

                audio_array = np.frombuffer(
                    audio_data,
                    dtype=np.int16,
                )

                prediction = self.model.predict(audio_array)
                score = prediction["hey_jarvis"]
                report_frames += 1
                best_score = max(best_score, float(score))
                peak_dbfs = max(peak_dbfs, pcm_levels(audio_data)["peak_dbfs"])
                # Keep a visible heartbeat; logging does not gate model prediction.
                if os.getenv("JARVIS_WAKE_DEBUG") == "1" or report_frames >= 12:
                    print(f"Wake score (window max): {best_score:.2f} | mic peak: {peak_dbfs:.1f} dBFS   ", end="\r", flush=True)
                    report_frames, best_score, peak_dbfs = 0, 0.0, -120.0

                if score >= self.threshold:
                    print(f"\nWAKE WORD DETECTED | score: {score:.2f}")
                    self.model.reset()
                    return True

        finally:
            stream, self.stream = self.stream, None
            if stream is not None:
                try:
                    stream.stop_stream()
                finally:
                    stream.close()

    def close(self):
        if self.closed:
            return
        self.closed = True
        stream, self.stream = self.stream, None

        try:
            if stream is not None:
                try:
                    stream.stop_stream()
                finally:
                    stream.close()
        finally:
            self.audio.terminate()


_wake_word = WakeWordDetector()


def is_wake_word_detected() -> bool:
    return _wake_word.wait_for_wake_word()


def close_wake_word() -> None:
    _wake_word.close()
