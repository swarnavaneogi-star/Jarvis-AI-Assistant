"""Hardware-free endpointing and voice-loop regression tests."""
from array import array
import importlib.util
import io
import math
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import MagicMock, patch
import wave

import speech_recognition as sr

ROOT = Path(__file__).resolve().parents[1]


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class PCMSource(sr.AudioSource):
    """Supply prerecorded synthetic samples to the real Recognizer.listen()."""
    SAMPLE_RATE = 16000
    SAMPLE_WIDTH = 2
    CHUNK = 1024

    def __init__(self, data):
        self.data = io.BytesIO(data)
        self.stream = self

    def read(self, frames):
        return self.data.read(frames * self.SAMPLE_WIDTH)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.data.close()
        self.stream = None


def synthetic_command():
    def quiet(seconds):
        return bytes(int(16000 * seconds) * 2)

    tone = array("h", (
        int(10000 * math.sin(2 * math.pi * 440 * i / 16000))
        for i in range(int(16000 * 0.7))
    )).tobytes()
    # Two speech-like bursts separated by a thinking pause.
    return quiet(0.2) + tone + quiet(1.3) + tone + quiet(3.0)


class CaptureTests(unittest.TestCase):
    def setUp(self):
        self.speech = load_module("candidate_speech", ROOT / "core/speech.py")
        self.model = MagicMock()
        fake_whisper = types.ModuleType("faster_whisper")
        fake_whisper.WhisperModel = MagicMock(return_value=self.model)
        self.fake_modules = patch.dict(sys.modules, {"faster_whisper": fake_whisper})
        self.fake_modules.start()
        self.env = patch.dict("os.environ", {
            "JARVIS_COMMAND_PAUSE": "2.0", "JARVIS_DEBUG_AUDIO": "0",
        })
        self.env.start()
        self.dlls = patch.object(self.speech, "_configure_cuda_dlls")
        self.dlls.start()
        self.output = patch("builtins.print")
        self.output.start()

    def tearDown(self):
        self.output.stop()
        self.dlls.stop()
        self.env.stop()
        self.fake_modules.stop()

    def capture(self, pause):
        recognizer = self.speech.SpeechRecognizer()
        recognizer.calibrated = True
        recognizer.recognizer.dynamic_energy_threshold = False
        recognizer.recognizer.pause_threshold = pause
        recordings = []

        def decode(path, **kwargs):
            with wave.open(path, "rb") as reader:
                recordings.append(reader.readframes(reader.getnframes()))
            return iter([]), types.SimpleNamespace(language="en")

        self.model.transcribe.side_effect = decode
        with patch.object(self.speech.sr, "Microphone", return_value=PCMSource(synthetic_command())):
            recognizer.listen()
        return recordings[0]

    def test_both_bursts_survive_a_1_3_second_pause(self):
        old_audio = array("h", self.capture(1.0))
        new_audio = array("h", self.capture(2.0))
        old_loud = sum(abs(value) > 1000 for value in old_audio)
        new_loud = sum(abs(value) > 1000 for value in new_audio)
        self.assertGreater(new_loud, 1.8 * old_loud)

    def test_calibration_is_not_repeated_for_each_command(self):
        recognizer = self.speech.SpeechRecognizer()
        with patch.object(self.speech.sr, "Microphone"), patch.object(
            recognizer.recognizer, "adjust_for_ambient_noise"
        ) as calibrate:
            recognizer.calibrate()
            recognizer.calibrate()
            calibrate.assert_called_once()

    def test_invalid_pause_is_rejected(self):
        for value in ("0.1", "6", "nan", "inf", "invalid"):
            with self.subTest(value=value), patch.dict("os.environ", {"JARVIS_COMMAND_PAUSE": value}):
                with self.assertRaises(ValueError):
                    self.speech.SpeechRecognizer()


class VoiceLoopTests(unittest.TestCase):
    def test_waits_until_command_finishes_before_waking_again(self):
        events = []
        tts = types.ModuleType("core.tts")
        tts.speak = lambda text: None
        speech = types.ModuleType("core.speech")
        speech.prepare_speech = lambda: events.append("prepared")
        speech.take_command = lambda: events.append("capture") or "open youtube"
        wake = types.ModuleType("core.wake_word")
        wake.is_wake_word_detected = lambda: events.append("wake") or True
        wake.close_wake_word = lambda: events.append("close_wake")
        brain = types.ModuleType("core.brain")
        handled = []

        def handle(command):
            events.append("handle")
            handled.append(command)
            return len(handled) < 2

        brain.handle_command = handle
        brain.close_browser = lambda: events.append("close_browser")
        with patch.dict(sys.modules, {
            "core.tts": tts, "core.speech": speech,
            "core.wake_word": wake, "core.brain": brain,
        }), patch("builtins.print") as output:
            app = load_module("candidate_main", ROOT / "main.py")
            app.main()
        self.assertEqual(events, [
            "prepared", "wake", "capture", "handle",
            "wake", "capture", "handle", "close_wake", "close_browser",
        ])
        self.assertTrue(any("[BUSY] Handling command" in str(call) for call in output.call_args_list))


class WakeLifecycleTests(unittest.TestCase):
    def test_resets_session_and_releases_audio_without_lowering_threshold(self):
        fake_audio = types.ModuleType("pyaudio")
        fake_audio.paInt16 = 8
        audio = MagicMock()
        stream = audio.open.return_value
        stream.read.return_value = bytes(2560)
        fake_audio.PyAudio = MagicMock(return_value=audio)
        fake_model_module = types.ModuleType("openwakeword.model")
        model = MagicMock()
        model.predict.side_effect = [{"hey_jarvis": 0.65}, {"hey_jarvis": 0.8}]
        fake_model_module.Model = MagicMock(return_value=model)
        with patch.dict(sys.modules, {
            "pyaudio": fake_audio, "openwakeword.model": fake_model_module,
        }), patch("builtins.print"):
            wake = load_module("candidate_wake", ROOT / "core/wake_word.py")
            self.assertTrue(wake.is_wake_word_detected())
            self.assertEqual(stream.read.call_count, 2)
            self.assertEqual(model.reset.call_count, 2)
            stream.stop_stream.assert_called_once()
            stream.close.assert_called_once()
            wake.close_wake_word()
            wake.close_wake_word()
            audio.terminate.assert_called_once()


if __name__ == "__main__":
    unittest.main()
