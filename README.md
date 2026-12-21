# Jarvis AI Assistant

A modular, local-first Windows voice assistant. Python 3.13, openWakeWord, Faster-Whisper/CUDA, pyttsx3 and browser tools.

V1–V4 established voice capture, speech output, wake detection and basic commands. **V5 is in development**: Google/YouTube opening has passed a live voice test; the latest browser and voice changes need validation on the target Windows laptop.

The V5 branch includes:

- Speech-based command ending, a startup GPU warm-up, capture/transcription timing and optional local debug recordings.
- Whisper base by default, one saved microphone for wake detection and commands, visible input levels and a seated-distance microphone check.
- Structured browser/media intents: sites, searches, tabs, navigation, scrolling, YouTube playback, numbered results, pause/resume, volume and seeking.
- A title/artist relevance gate and playback/ad verification rather than selecting any first result.
- A Chrome extension/native messaging bridge for using the user's existing signed-in Chrome profile.
- An isolated Selenium backend for Chrome, Edge and Firefox.
- Hardware-free Python tests and mocked Chrome API tests.

Use the original `Jarvis_V1` folder and `.venv`. Read **[V5_SETUP.md](V5_SETUP.md)** for dependency installation, one-time personal Chrome setup, supported commands and limitations. The extension uses the profile where it is installed and connected; it does not transfer login credentials or copy another profile.

After setup, start with:

```powershell
.\.venv\Scripts\python.exe main.py
```

Or double-click `run_jarvis.bat`, which always uses this project's existing `.venv`.

Wake words are accepted while waiting for a new request. Interrupting active tasks, general Windows application control, arbitrary website workflows, messaging and purchases are not implemented in V5.
