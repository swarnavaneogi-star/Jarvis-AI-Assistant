import os
import numpy as np
import pyaudio
from openwakeword.model import Model


class WakeWordDetector:
    def __init__(self):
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
            frames_per_buffer=1280,
        )

        try:
            print(
                "[WAKE LISTENING] Say 'Hey Jarvis' once, "
                "then wait for 'Listening... speak now.'",
                flush=True,
            )
            while True:
                audio_data = self.stream.read(
                    1280,
                    exception_on_overflow=False,
                )

                audio_array = np.frombuffer(
                    audio_data,
                    dtype=np.int16,
                )

                prediction = self.model.predict(audio_array)
                score = prediction["hey_jarvis"]

                if os.getenv("JARVIS_WAKE_DEBUG") == "1":
                    print(f"Wake score: {score:.2f}", end="\r", flush=True)

                if score >= 0.7:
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
