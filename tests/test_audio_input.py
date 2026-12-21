"""Check microphone persistence, routing and signal measurements without hardware."""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import MagicMock, patch

import numpy as np
from core import audio_input


class FakeAudio:
    def __init__(self):
        self.infos = [
            {"index":0,"name":"Speaker","hostApi":0,"maxInputChannels":0},
            {"index":1,"name":"Microphone Array","hostApi":0,"maxInputChannels":2},
            {"index":2,"name":"Headset","hostApi":0,"maxInputChannels":1},
            {"index":3,"name":"Microphone Array","hostApi":1,"maxInputChannels":2},
        ]
        self.default = 1
        self.terminated = False
        self.supported = True
        self.open = MagicMock()
    def get_device_count(self): return len(self.infos)
    def get_device_info_by_index(self,index): return self.infos[index]
    def get_host_api_info_by_index(self,index): return {"name":["MME","WASAPI"][index]}
    def get_default_input_device_info(self): return self.infos[self.default]
    def is_format_supported(self,*args,**kwargs): return self.supported
    def terminate(self): self.terminated = True


class InputTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name)/"voice.json"
        self.environment = patch.dict(os.environ,{},clear=True)
        self.environment.start(); self.addCleanup(self.environment.stop)
        self.preferences = patch.object(audio_input,"CONFIG_PATH",self.path)
        self.preferences.start(); self.addCleanup(self.preferences.stop)
        self.pyaudio = types.ModuleType("pyaudio"); self.pyaudio.paInt16 = 8
        self.module_patch = patch.dict(sys.modules,{"pyaudio":self.pyaudio})
        self.module_patch.start(); self.addCleanup(self.module_patch.stop)
        audio_input.get_input_device.cache_clear()
        self.addCleanup(audio_input.get_input_device.cache_clear)
        self.audio = FakeAudio()

    def test_output_devices_are_not_offered_as_microphones(self):
        self.assertEqual([item.index for item in audio_input.input_devices(self.audio)],[1,2,3])

    def test_saved_device_uses_name_and_host_after_indices_change(self):
        audio_input.save_input_device(audio_input.InputDevice(1,"Microphone Array","MME"))
        self.audio.infos[1]["name"] = "Headset"
        self.audio.infos[2]["name"] = "Microphone Array"
        self.assertEqual(audio_input.select_input(self.audio).index,2)

    def test_missing_saved_device_never_silently_falls_back(self):
        audio_input.save_input_device(audio_input.InputDevice(99,"Removed USB mic","MME"))
        with self.assertRaisesRegex(ValueError,"unavailable"):
            audio_input.select_input(self.audio)

    def test_device_override_is_shared_and_validated(self):
        with patch.dict(os.environ,{"JARVIS_MIC_DEVICE":"2"}):
            self.assertEqual(audio_input.select_input(self.audio).name,"Headset")
        with patch.dict(os.environ,{"JARVIS_MIC_DEVICE":"0"}):
            with self.assertRaises(ValueError): audio_input.select_input(self.audio)

    def test_unsupported_recording_format_is_rejected(self):
        self.audio.supported = False
        with self.assertRaisesRegex(ValueError,"16 kHz"):
            audio_input.select_input(self.audio)

    def test_selection_is_frozen_for_both_voice_stages_and_manager_is_released(self):
        self.pyaudio.PyAudio = MagicMock(return_value=self.audio)
        with contextlib.redirect_stdout(io.StringIO()):
            first = audio_input.get_input_device()
            self.audio.default = 2
            second = audio_input.get_input_device()
        self.assertIs(first,second)
        self.assertEqual(first.index,1)
        self.assertTrue(self.audio.terminated)
        self.pyaudio.PyAudio.assert_called_once()

    def test_failed_selection_also_releases_manager(self):
        self.audio.supported = False
        self.pyaudio.PyAudio = MagicMock(return_value=self.audio)
        with self.assertRaises(ValueError): audio_input.get_input_device()
        self.assertTrue(self.audio.terminated)

    def test_preferences_preserve_other_values_and_do_not_save_unstable_index(self):
        self.path.write_text(json.dumps({"other":"preserved"}),encoding="utf-8")
        audio_input.save_input_device(audio_input.InputDevice(2,"Headset","MME"))
        saved = json.loads(self.path.read_text(encoding="utf-8"))
        self.assertEqual(saved,{"other":"preserved","microphone":{"name":"Headset","host_api":"MME"}})
        self.assertEqual(list(Path(self.directory.name).glob("*.tmp")),[])

    def test_threshold_defaults_to_half_and_checks_invalid_overrides(self):
        self.assertEqual(audio_input.wake_threshold(),0.5)
        for value in ("0","-1","1.1","nan","inf","text"):
            with self.subTest(value=value),patch.dict(os.environ,{"JARVIS_WAKE_THRESHOLD":value}):
                with self.assertRaises(ValueError): audio_input.wake_threshold()

    def test_pcm_measurements_handle_silence_and_negative_full_scale(self):
        self.assertEqual(audio_input.pcm_levels(bytes(2560))["peak_dbfs"],-120)
        clipped = audio_input.pcm_levels(np.array([-32768,32767],dtype="<i2").tobytes())
        self.assertEqual(clipped["peak_dbfs"],0)
        self.assertEqual(clipped["clipped_percent"],100)

    def test_microphone_check_does_not_overwrite_failed_command(self):
        script = Path(__file__).resolve().parents[1]/"scripts/setup_microphone.py"
        spec = importlib.util.spec_from_file_location("setup_microphone",script)
        module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
        root = Path(self.directory.name)
        debug = root/".jarvis-debug"; debug.mkdir()
        failed = debug/"last_command.wav"; failed.write_bytes(b"preserve failed command")
        self.pyaudio.PyAudio = MagicMock(return_value=self.audio)
        model_module = types.ModuleType("openwakeword.model")
        model = MagicMock(); model.predict.return_value={"hey_jarvis":0.6}
        model_module.Model = MagicMock(return_value=model)
        with patch.object(module,"ROOT",root),patch.object(module,"record_check",return_value=(bytes(2560),bytes(2560))),patch.dict(sys.modules,{"openwakeword.model":model_module}),contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(module.main(["--device","1"]),0)
        self.assertTrue(self.audio.terminated)
        self.assertEqual(failed.read_bytes(),b"preserve failed command")
        self.assertTrue((debug/"microphone_check.wav").is_file())
        self.assertIn("detected: True",output.getvalue())
        self.assertEqual(audio_input.select_input(self.audio).name,"Microphone Array")

    def test_room_noise_activation_is_not_reported_as_spoken_wake_detection(self):
        script = Path(__file__).resolve().parents[1]/"scripts/setup_microphone.py"
        spec = importlib.util.spec_from_file_location("setup_microphone_noise",script)
        module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
        self.pyaudio.PyAudio = MagicMock(return_value=self.audio)
        model_module = types.ModuleType("openwakeword.model")
        model = MagicMock()
        model.predict.side_effect = [{"hey_jarvis":0.9},{"hey_jarvis":0.1}]
        model_module.Model = MagicMock(return_value=model)
        with patch.object(module,"ROOT",Path(self.directory.name)),patch.object(module,"record_check",return_value=(bytes(2560),bytes(2560))),patch.dict(sys.modules,{"openwakeword.model":model_module}),contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(module.main(["--device","1"]),0)
        self.assertIn("detected: False",output.getvalue())
        self.assertIn("false-wake evidence",output.getvalue())

    def test_incomplete_diagnostic_frame_closes_stream(self):
        script = Path(__file__).resolve().parents[1]/"scripts/setup_microphone.py"
        spec = importlib.util.spec_from_file_location("setup_microphone_eof",script)
        module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
        stream = self.audio.open.return_value
        stream.read.return_value = bytes(100)
        with contextlib.redirect_stdout(io.StringIO()),self.assertRaises(OSError):
            module.record_check(self.audio,audio_input.InputDevice(2,"Headset","MME"),8)
        stream.close.assert_called_once()


if __name__ == "__main__": unittest.main()
