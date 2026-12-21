"""Hardware-free command endpointing and voice-loop regression tests."""
from array import array
import importlib.util
import io
import os
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import MagicMock, patch

import speech_recognition as sr
from core.audio_capture import capture_command
from core.audio_input import InputDevice

ROOT=Path(__file__).resolve().parents[1]


def load_module(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class PCMSource(sr.AudioSource):
    SAMPLE_RATE=16000
    SAMPLE_WIDTH=2
    CHUNK=480
    def __init__(self,data):
        self.data=io.BytesIO(data);self.stream=self
    def read(self,frames): return self.data.read(frames*2)
    def __enter__(self): return self
    def __exit__(self,*args): self.data.close();self.stream=None


class SequenceVAD:
    def __init__(self,flags): self.flags=iter(flags)
    def is_speech(self,frame,rate): return next(self.flags,False)


class CaptureTests(unittest.TestCase):
    def test_model_default_and_terminal_override_are_reported(self):
        module=load_module('candidate_speech_model',ROOT/'core/speech.py')
        whisper=types.ModuleType('faster_whisper');whisper.WhisperModel=MagicMock()
        vad=types.ModuleType('webrtcvad');vad.Vad=MagicMock()
        with patch.dict(sys.modules,{'faster_whisper':whisper,'webrtcvad':vad}),patch.dict(os.environ,{},clear=True),patch.object(module,'_configure_cuda_dlls'),patch('builtins.print') as output:
            module.SpeechRecognizer()
            whisper.WhisperModel.assert_called_with('base',device='cuda',compute_type='float16')
            with patch.dict(os.environ,{'JARVIS_STT_MODEL':'tiny'}): module.SpeechRecognizer()
            whisper.WhisperModel.assert_called_with('tiny',device='cuda',compute_type='float16')
            output.assert_any_call('Speech model override: JARVIS_STT_MODEL=tiny (default: base).',flush=True)

    def test_long_command_keeps_both_parts_across_thinking_pause(self):
        flags=[False]*8+[True]*20+[False]*43+[True]*25+[False]*70
        frames=b''.join(bytes([i%255])*960 for i in range(len(flags)))
        with PCMSource(frames) as source:
            captured=capture_command(source,SequenceVAD(flags),silence_seconds=1.5)
        self.assertFalse(captured.hit_limit)
        self.assertIn(bytes([90])*960,captured.pcm)
        self.assertGreater(captured.seconds,3.5)
        self.assertLess(captured.seconds,6)

    def test_non_speech_does_not_wait_for_twenty_second_limit(self):
        with PCMSource(bytes(960*200)) as source:
            captured=capture_command(source,SequenceVAD([False]*200))
        self.assertEqual(captured.pcm,b'')

    def test_continuous_speech_is_marked_incomplete(self):
        with PCMSource(bytes(960*800)) as source:
            captured=capture_command(source,SequenceVAD([True]*800))
        self.assertTrue(captured.hit_limit)

    def test_invalid_format_is_rejected(self):
        source=PCMSource(bytes(960));source.SAMPLE_RATE=44100
        with self.assertRaises(ValueError): capture_command(source,SequenceVAD([]))

    def test_microphone_failure_does_not_return_a_partial_command(self):
        with PCMSource(bytes(960*6)) as source:
            with self.assertRaises(OSError): capture_command(source,SequenceVAD([True]*6))

    def test_installed_vad_accepts_the_capture_frame_format(self):
        import webrtcvad
        self.assertFalse(webrtcvad.Vad(2).is_speech(bytes(960),16000))

    def test_microphone_check_runs_once(self):
        module=load_module('candidate_speech',ROOT/'core/speech.py')
        obj=object.__new__(module.SpeechRecognizer);obj.calibrated=False
        mic=MagicMock();mic.__enter__.return_value.stream.read.return_value=bytes(960)
        with patch.object(module,'get_input_device',return_value=InputDevice(7,'Array','MME')),patch.object(module.sr,'Microphone',return_value=mic) as factory,patch('builtins.print'):
            obj.calibrate();obj.calibrate()
        factory.assert_called_once_with(device_index=7,sample_rate=16000,chunk_size=480)

    def test_incomplete_command_is_not_transcribed(self):
        module=load_module('candidate_speech',ROOT/'core/speech.py')
        obj=object.__new__(module.SpeechRecognizer)
        obj.calibrated=True;obj.pause_seconds=1.5;obj.vad_type=MagicMock();obj.microphone=MagicMock();obj.model=MagicMock()
        obj._save_debug_audio=MagicMock()
        capture=types.SimpleNamespace(pcm=bytes(960),seconds=20.0,hit_limit=True)
        with patch.object(module,'capture_command',return_value=capture),patch('builtins.print'):
            self.assertEqual(obj.listen(),'')
        obj.model.transcribe.assert_not_called()

    def test_gpu_warm_up_runs_only_once(self):
        module=load_module('candidate_speech',ROOT/'core/speech.py')
        obj=object.__new__(module.SpeechRecognizer);obj.warmed=False;obj.model=MagicMock()
        obj.model.transcribe.return_value=(iter([]),None)
        with patch('builtins.print'): obj.warm_up();obj.warm_up()
        obj.model.transcribe.assert_called_once()


class VoiceLoopTests(unittest.TestCase):
    def test_media_quieting_wraps_command_and_listening_returns_after_handling(self):
        events=[]
        tts=types.ModuleType('core.tts');tts.speak=lambda text:None
        speech=types.ModuleType('core.speech');speech.prepare_speech=lambda:events.append('prepared')
        speech.take_command=lambda:events.append('capture') or 'open youtube'
        wake=types.ModuleType('core.wake_word');wake.is_wake_word_detected=lambda:events.append('wake') or True
        wake.close_wake_word=lambda:events.append('close_wake')
        brain=types.ModuleType('core.brain')
        brain.prepare_voice_turn=lambda:events.append('quiet') or {'was_playing':True}
        brain.finish_voice_turn=lambda command,token:events.append('finish')
        brain.close_browser=lambda:events.append('close_browser')
        handled=[]
        def handle(command): events.append('handle');handled.append(command);return len(handled)<2
        brain.handle_command=handle
        with patch.dict(sys.modules,{'core.tts':tts,'core.speech':speech,'core.wake_word':wake,'core.brain':brain}),patch('builtins.print'):
            load_module('candidate_main',ROOT/'main.py').main()
        self.assertEqual(events,['prepared','wake','quiet','capture','handle','finish','wake','quiet','capture','handle','finish','close_wake','close_browser'])


class WakeLifecycleTests(unittest.TestCase):
    def check_threshold(self,threshold,scores):
        audio_module=types.ModuleType('pyaudio');audio_module.paInt16=8
        audio=MagicMock();audio.open.return_value.read.return_value=bytes(2560)
        audio_module.PyAudio=MagicMock(return_value=audio)
        model_module=types.ModuleType('openwakeword.model');model=MagicMock()
        model.predict.side_effect=[{'hey_jarvis':score} for score in scores]
        model_module.Model=MagicMock(return_value=model)
        with patch('core.audio_input.get_input_device',return_value=InputDevice(7,'Array','MME')),patch('core.audio_input.wake_threshold',return_value=threshold),patch.dict(sys.modules,{'pyaudio':audio_module,'openwakeword.model':model_module}),patch('builtins.print'):
            wake=load_module('candidate_wake',ROOT/'core/wake_word.py')
            self.assertTrue(wake.is_wake_word_detected())
            self.assertEqual(audio.open.return_value.read.call_count,len(scores))
            self.assertEqual(audio.open.call_args.kwargs['input_device_index'],7)
            wake.close_wake_word();wake.close_wake_word()
            audio.terminate.assert_called_once()

    def test_default_threshold_accepts_a_half_score_and_releases_audio(self):
        self.check_threshold(0.5,[0.49,0.5])

    def test_higher_configured_threshold_is_respected(self):
        self.check_threshold(0.7,[0.65,0.8])

    def test_broken_wake_stream_is_closed_instead_of_spinning(self):
        audio_module=types.ModuleType('pyaudio');audio_module.paInt16=8
        audio=MagicMock();audio.open.return_value.read.return_value=bytes(100)
        audio_module.PyAudio=MagicMock(return_value=audio)
        model_module=types.ModuleType('openwakeword.model');model_module.Model=MagicMock()
        with patch('core.audio_input.get_input_device',return_value=InputDevice(7,'Array','MME')),patch.dict(sys.modules,{'pyaudio':audio_module,'openwakeword.model':model_module}),patch('builtins.print'):
            wake=load_module('candidate_wake_eof',ROOT/'core/wake_word.py')
            with self.assertRaises(OSError): wake.is_wake_word_detected()
            audio.open.return_value.close.assert_called_once()
            wake.close_wake_word()


if __name__=='__main__': unittest.main()
