import os
import sys
import tempfile
from pathlib import Path
from time import perf_counter

import speech_recognition as sr


_dll_handles = []


def _configure_cuda_dlls() -> None:
    if os.name != "nt":
        return

    site_packages = Path(sys.prefix) / "Lib" / "site-packages"

    for package in ("cublas", "cudnn", "cuda_nvrtc"):
        dll_dir = site_packages / "nvidia" / package / "bin"

        if dll_dir.exists():
            _dll_handles.append(
                os.add_dll_directory(str(dll_dir))
            )
            os.environ["PATH"] = (
                str(dll_dir)
                + os.pathsep
                + os.environ.get("PATH", "")
            )


class SpeechRecognizer:
    def __init__(self):
        started = perf_counter()
        print("Loading Whisper tiny on CUDA...", flush=True)

        _configure_cuda_dlls()

        from faster_whisper import WhisperModel

        self.model = WhisperModel(
            "tiny",
            device="cuda",
            compute_type="float16",
        )

        print(
            f"Whisper model loaded in "
            f"{perf_counter() - started:.2f}s.",
            flush=True,
        )

        self.recognizer = sr.Recognizer()
        self.recognizer.energy_threshold = 300
        self.recognizer.dynamic_energy_threshold = True
        # Allow a natural pause between opening a site and naming a song.
        # This adds end-of-command latency, but avoids ending at a one-second pause.
        pause_seconds = float(os.environ.get("JARVIS_COMMAND_PAUSE", "2.0"))
        if not 0.5 <= pause_seconds <= 5.0:
            raise ValueError("JARVIS_COMMAND_PAUSE must be between 0.5 and 5 seconds.")
        self.recognizer.pause_threshold = pause_seconds
        self.recognizer.phrase_threshold = 0.3
        self.recognizer.non_speaking_duration = 0.5

        self.calibrated = False

    def calibrate(self) -> None:
        if self.calibrated:
            return

        print(
            "Calibrating microphone: "
            "please stay quiet for one second.",
            flush=True,
        )

        with sr.Microphone() as source:
            self.recognizer.adjust_for_ambient_noise(
                source,
                duration=1.0,
            )

        self.calibrated = True

        print(
            "Microphone calibrated. Energy threshold: "
            f"{self.recognizer.energy_threshold:.0f}",
            flush=True,
        )

    def _save_debug_audio(self, wav_data: bytes) -> None:
        if os.environ.get("JARVIS_DEBUG_AUDIO") != "1":
            return

        debug_dir = (
            Path(__file__).resolve().parents[1]
            / ".jarvis-debug"
        )

        try:
            debug_dir.mkdir(exist_ok=True)

            (debug_dir / ".gitignore").write_text(
                "*\n",
                encoding="utf-8",
            )

            destination = debug_dir / "last_command.wav"
            destination.write_bytes(wav_data)

            print(
                "Debug recording "
                "(overwritten each command): "
                f"{destination}",
                flush=True,
            )

        except OSError as exc:
            print(
                f"Could not save debug recording: {exc}",
                flush=True,
            )

    def listen(self) -> str:
        try:
            self.calibrate()

            with sr.Microphone() as source:
                print("Listening... speak now.", flush=True)

                print(
                    "Energy threshold: "
                    f"{self.recognizer.energy_threshold:.0f}",
                    flush=True,
                )
                print(
                    "Finish your whole command; recording ends after "
                    f"{self.recognizer.pause_threshold:.1f}s of silence.",
                    flush=True,
                )

                started = perf_counter()

                audio = self.recognizer.listen(
                    source,
                    timeout=5,
                    phrase_time_limit=20,
                )

                capture_seconds = perf_counter() - started

        except sr.WaitTimeoutError:
            print(
                "No speech crossed the microphone "
                "threshold within 5 seconds.",
                flush=True,
            )
            return ""

        except (OSError, AttributeError) as exc:
            print(f"Microphone error: {exc}", flush=True)
            return ""

        temp_audio_path = None

        try:
            audio_seconds = len(audio.frame_data) / (
                audio.sample_rate * audio.sample_width
            )

            print(
                "Capture wait + recording: "
                f"{capture_seconds:.2f}s; "
                f"audio: {audio_seconds:.2f}s.",
                flush=True,
            )

            wav_data = audio.get_wav_data()
            self._save_debug_audio(wav_data)

            with tempfile.NamedTemporaryFile(
                suffix=".wav",
                delete=False,
            ) as temp_file:
                temp_audio_path = temp_file.name
                temp_file.write(wav_data)

            print(
                "[BUSY] Processing with Whisper; "
                "wake-word listening is paused.",
                flush=True,
            )
            started = perf_counter()

            segments, info = self.model.transcribe(
                temp_audio_path,
                language="en",
                task="transcribe",
                beam_size=5,
                vad_filter=True,
                condition_on_previous_text=False,
            )

            # Iterating consumes the transcription generator.
            text = " ".join(
                segment.text.strip()
                for segment in segments
            ).strip().lower()

            print(
                "Whisper transcription: "
                f"{perf_counter() - started:.2f}s.",
                flush=True,
            )

            retained = getattr(
                info,
                "duration_after_vad",
                None,
            )

            if retained is not None:
                print(
                    "Audio retained after VAD: "
                    f"{retained:.2f}s.",
                    flush=True,
                )

            print(
                "You said:",
                text or "[empty transcription]",
                flush=True,
            )
            print("Language:", info.language, flush=True)

            return text

        except Exception as exc:
            print(
                "Speech processing error: "
                f"{type(exc).__name__}: {exc}",
                flush=True,
            )
            return ""

        finally:
            if temp_audio_path is not None:
                try:
                    os.remove(temp_audio_path)
                except OSError:
                    pass


_speech: SpeechRecognizer | None = None


def _get_speech() -> SpeechRecognizer:
    global _speech

    if _speech is None:
        _speech = SpeechRecognizer()

    return _speech


def prepare_speech() -> None:
    _get_speech().calibrate()


def take_command() -> str:
    return _get_speech().listen()
