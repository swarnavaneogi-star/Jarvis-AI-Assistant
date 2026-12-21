"""Local GPU transcription with speech-based command ending and startup warm-up."""
import os
import sys
import tempfile
from pathlib import Path
from time import perf_counter

import speech_recognition as sr
from core.audio_capture import capture_command
from core.audio_input import get_input_device, pcm_levels

_dll_handles=[]


def _configure_cuda_dlls():
    if os.name!="nt": return
    packages=Path(sys.prefix)/"Lib"/"site-packages"
    for name in ("cublas","cudnn","cuda_nvrtc"):
        directory=packages/"nvidia"/name/"bin"
        if directory.exists():
            _dll_handles.append(os.add_dll_directory(str(directory)))
            os.environ["PATH"]=str(directory)+os.pathsep+os.environ.get("PATH","")


class SpeechRecognizer:
    def __init__(self):
        self.pause_seconds=float(os.getenv("JARVIS_COMMAND_PAUSE","1.5"))
        if not 0.5<=self.pause_seconds<=5: raise ValueError("JARVIS_COMMAND_PAUSE must be between 0.5 and 5 seconds.")
        self.model_name=os.getenv("JARVIS_STT_MODEL","base")
        if "JARVIS_STT_MODEL" in os.environ:
            print(f"Speech model override: JARVIS_STT_MODEL={self.model_name} (default: base).",flush=True)
        self.calibrated=False
        self.warmed=False
        self.microphone=None
        _configure_cuda_dlls()
        from faster_whisper import WhisperModel
        try:
            import webrtcvad
        except ImportError as exc:
            raise RuntimeError("Install the new voice dependency using: .\\.venv\\Scripts\\python.exe -m pip install -r requirements-v5.txt") from exc
        self.vad_type=webrtcvad.Vad
        started=perf_counter()
        print(f"Loading Whisper {self.model_name} on CUDA...",flush=True)
        self.model=WhisperModel(self.model_name,device="cuda",compute_type="float16")
        print(f"Whisper model loaded in {perf_counter()-started:.2f}s.",flush=True)

    def warm_up(self):
        if self.warmed: return
        import numpy as np
        print("Warming up speech recognition before accepting commands...",flush=True)
        started=perf_counter()
        segments,_=self.model.transcribe(np.zeros(16000,dtype=np.float32),language="en",task="transcribe",beam_size=5,vad_filter=False,condition_on_previous_text=False)
        # The model does not execute decoding until its generator is consumed.
        for _ in segments: pass
        self.warmed=True
        print(f"Speech warm-up finished in {perf_counter()-started:.2f}s.",flush=True)

    def calibrate(self):
        # Retained as the prepare_speech interface; VAD no longer uses an energy threshold.
        if self.calibrated: return
        print("Checking the microphone for speech-based capture...",flush=True)
        device=get_input_device()
        self.microphone=sr.Microphone(device_index=device.index,sample_rate=16000,chunk_size=480)
        with self.microphone as source:
            if len(source.stream.read(480))!=960: raise OSError("The microphone returned an incomplete audio frame.")
        self.calibrated=True
        print("Microphone ready. Commands will end using speech detection.",flush=True)

    def _save_debug_audio(self,wav_data):
        if os.getenv("JARVIS_DEBUG_AUDIO")!="1": return
        directory=Path(__file__).resolve().parents[1]/".jarvis-debug"
        try:
            directory.mkdir(exist_ok=True)
            (directory/".gitignore").write_text("*\n",encoding="utf-8")
            path=directory/"last_command.wav"
            path.write_bytes(wav_data)
            print(f"Debug recording (overwritten each command): {path}",flush=True)
        except OSError as exc: print(f"Could not save debug recording: {exc}",flush=True)

    def listen(self):
        try:
            self.calibrate()
            with self.microphone as source:
                print("Listening... speak now.",flush=True)
                print(f"Command ends after {self.pause_seconds:.1f}s without detected speech.",flush=True)
                started=perf_counter()
                captured=capture_command(source,self.vad_type(2),silence_seconds=self.pause_seconds)
                elapsed=perf_counter()-started
        except (OSError,AttributeError,ValueError) as exc:
            print(f"Microphone error: {exc}",flush=True)
            return ""
        if not captured.pcm:
            print("No speech detected within the listening window.",flush=True)
            return ""
        audio=sr.AudioData(captured.pcm,16000,2)
        wav_data=audio.get_wav_data()
        self._save_debug_audio(wav_data)
        levels=pcm_levels(captured.pcm)
        print(f"Command audio: RMS {levels['rms_dbfs']:.1f} dBFS; peak {levels['peak_dbfs']:.1f} dBFS; clipped {levels['clipped_percent']:.2f}%.",flush=True)
        print(f"Capture wait + recording: {elapsed:.2f}s; audio: {captured.seconds:.2f}s.",flush=True)
        if captured.hit_limit:
            print("Command reached the 20-second recording limit; partial command will not execute. Try again with a shorter request.",flush=True)
            return ""
        temp_path=None
        try:
            with tempfile.NamedTemporaryFile(suffix=".wav",delete=False) as file:
                temp_path=file.name
                file.write(wav_data)
            print("[BUSY] Transcribing; wake-word listening is paused.",flush=True)
            started=perf_counter()
            segments,info=self.model.transcribe(temp_path,language="en",task="transcribe",beam_size=5,vad_filter=False,condition_on_previous_text=False)
            text=" ".join(segment.text.strip() for segment in segments).strip().lower()
            print(f"Whisper transcription: {perf_counter()-started:.2f}s.",flush=True)
            print("You said:",text or "[empty transcription]",flush=True)
            print("Language:",info.language,flush=True)
            return text
        except Exception as exc:
            print(f"Speech processing error: {type(exc).__name__}: {exc}",flush=True)
            return ""
        finally:
            if temp_path is not None:
                try: os.remove(temp_path)
                except OSError: pass


_speech=None


def _get_speech():
    global _speech
    if _speech is None: _speech=SpeechRecognizer()
    return _speech


def prepare_speech():
    speech=_get_speech()
    speech.warm_up()
    speech.calibrate()


def take_command():
    return _get_speech().listen()
