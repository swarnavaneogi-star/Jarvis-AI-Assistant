# V5 browser and voice update

Continue in the original `Jarvis_V1` folder and existing Python 3.13 `.venv` on branch `v5-browser-control`.

## Update and install

```powershell
git pull --ff-only origin v5-browser-control
.\.venv\Scripts\python.exe -m pip install -r requirements-v5.txt
```

The only new voice dependency is `webrtcvad-wheels`, used to detect speech in microphone frames. Selenium remains available for isolated Chrome, Edge and Firefox sessions.

## Use your current signed-in Chrome profile

Selenium cannot attach to an arbitrary normal Chrome window. This build provides a local Chrome extension and native messaging bridge, using Chrome's supported extension APIs. It does not copy profiles, read cookies, export passwords, or enable a debugging port.

1. Open **your usual Chrome profile**, where you are signed into YouTube.
2. Go to `chrome://extensions`, enable **Developer mode**, click **Load unpacked**, and select the `chrome_extension` directory inside your existing `Jarvis_V1` folder.
3. Copy the 32-letter **ID** shown for **Jarvis Browser**.
4. In your existing project terminal, register the bridge using that ID:

```powershell
.\.venv\Scripts\python.exe scripts/install_chrome_bridge.py YOUR_EXTENSION_ID
```

5. Open the Jarvis Browser extension's popup in Chrome and click **Connect**. Its badge should show **ON**. If it says Connecting, wait a moment and reopen the popup.
6. Check the connection before loading the voice models:

```powershell
.\.venv\Scripts\python.exe scripts/check_chrome_bridge.py
```

The installer registers the native host only for your current Windows account under `HKCU\Software\Google\Chrome\NativeMessagingHosts\com.jarvis.browser`. Its launcher and local IPC key are stored under `%LOCALAPPDATA%\JarvisAI`; the original project and `.venv` stay in place. The connection uses authenticated local named-pipe messages, not a web server or arbitrary script executor.

Install/connect in one Chrome profile at a time. The profile you choose determines the YouTube account. If another profile has the extension connected, disconnect it before connecting the desired profile. Chrome must remain open for personal-session control.

The extension requests `tabs` (to identify and switch tabs), `scripting` plus host access to YouTube, Google and Instagram (for approved page/player operations), `storage` (the connection preference), and `nativeMessaging` (local communication with Jarvis). You can disconnect in its popup or remove the extension in Chrome at any time.

After successful registration, Jarvis selects **personal** mode automatically. It reuses existing service tabs when available. Exiting Jarvis leaves your personal Chrome session open. The `close browser` command closes only tabs created by this Jarvis extension; `close tab` closes the active tab you explicitly selected.

For the original isolated Selenium mode instead:

```powershell
$env:JARVIS_BROWSER_MODE = "selenium"
$env:JARVIS_BROWSER = "chrome"  # edge and firefox also supported in this mode
```

To return to your connected Chrome profile:

```powershell
$env:JARVIS_BROWSER_MODE = "personal"
```

Jarvis never silently falls back to another browser when personal mode is disconnected.

## Voice behaviour

Choose the microphone once before testing from your normal sitting position:

```powershell
.\.venv\Scripts\python.exe scripts/setup_microphone.py
```

The setup lists input numbers and their Windows audio interfaces. Choose the same microphone used in Chrome/ChatGPT; press Enter if the shown default is correct. Stay quiet during its 2-second room sample, then say the requested wake phrase and command at a normal volume during its 8-second recording. It prints the microphone levels and maximum wake score, saves `.jarvis-debug/microphone_check.wav`, and leaves `last_command.wav` untouched. This checks microphone input and wake detection without loading Whisper or executing browser actions. Digital levels alone do not prove that words are intelligible.

The choice is saved locally in `.jarvis-voice.json` and excluded from Git. Both wake detection and command capture use the same device throughout each run. Setup is not needed on every launch. Saved devices are matched by name and audio interface because input numbers can change; a missing or ambiguous saved input produces an error instead of silently selecting another microphone. Repeat setup after changing microphones. To list inputs without recording, use `scripts/setup_microphone.py --list`. `JARVIS_MIC_DEVICE` can override the saved selection for a terminal session.

```powershell
$env:JARVIS_DEBUG_AUDIO = "1"  # optional, for this diagnostic session
.\.venv\Scripts\python.exe main.py
```

Wait for **Ready** and **[WAKE LISTENING]**. Say **Hey Jarvis** once. After **Listening... speak now.**, speak the complete command. The wake threshold now defaults to **0.5**, openWakeWord's documented starting point, instead of the previous 0.7. This accepts weaker model scores but can cause more accidental activations; it does not amplify the microphone or guarantee detection at a given distance. To restore the previous threshold, use `$env:JARVIS_WAKE_THRESHOLD = "0.7"` before launch. See the [openWakeWord threshold guidance](https://github.com/dscripka/openWakeWord#threshold-scores-for-activation).

While waiting, Jarvis prints the maximum wake score and raw microphone peak about once per second so a quiet input is distinguishable from a stopped program. `$env:JARVIS_WAKE_DEBUG = "1"` enables per-frame reports. Command recordings also report RMS, peak and clipping levels. These measurements do not add gain or change the audio sent to the models.

Command capture now uses 16 kHz, 30 ms speech-detection frames instead of the microphone energy threshold to decide when to finish. It ends after 1.5 seconds without detected speech, with a 5-second wait for speech onset. A command that reaches the 20-second hard limit is rejected instead of executing an incomplete request. Background speech/music can still confuse VAD; Jarvis temporarily pauses its current YouTube video while recording, then restores playback after ordinary requests. An explicit pause, stop or new-playback request overrides restoration.

Whisper `base` on CUDA is the default. Confirm **Loading Whisper base on CUDA...** at startup. A `JARVIS_STT_MODEL` environment override takes precedence and is now printed explicitly; if it still selects `tiny`, use `$env:JARVIS_STT_MODEL = "base"` or remove the override. A silent startup warm-up moves initial inference work before **Ready**; it is not a guarantee of any particular runtime. An uncached model needs a one-time download; model choice can affect GPU memory use and loading/transcription time. English transcription still may mishear song titles, names and background audio.

To allow a different intra-command pause: `$env:JARVIS_COMMAND_PAUSE = "2.0"` (0.5–5 seconds). Increasing it trades a longer end-of-command wait for more tolerance of thinking pauses.

With debug audio enabled, each captured command overwrites `.jarvis-debug/last_command.wav`. Copy a failed recording before making another request. Disable with `$env:JARVIS_DEBUG_AUDIO = "0"`.

Wake listening is paused during speech capture, transcription, browser work and spoken replies. Voice interruption of an active task is not implemented in this build.

## Supported commands

| Capability | Examples |
|---|---|
| Websites | Open YouTube / Google / Instagram / GitHub / Gmail |
| Web search | Search Google for Python; go to Chrome and search Instagram |
| YouTube search | Search YouTube for Arijit Singh |
| Playback | Open YouTube and play Tose Naina by Arijit Singh; play Ilahi on YouTube |
| Choose a visible result | Play the second one |
| Player controls | Pause it; resume; stop the video; next video; previous video |
| Volume | Mute; unmute; volume up; volume down; set volume to 40 percent |
| Seek | Skip forward 10 seconds; skip back 10 seconds |
| Navigation | Go back; go forward; refresh page; scroll down; scroll up |
| Tabs | New tab; close tab; switch to third tab; what page is open |
| Conversation | Greetings, name, thanks, how are you, time, date, goodbye |

These are the implemented browser/media actions, not unrestricted control of every website or application. Sending messages, posting, purchases, account changes, downloads and Windows application control are not included.

Tab switching/navigation can operate across normal Chrome tabs. Scripted scrolling/page-player operations currently have host access only to YouTube, Google and Instagram; opening GitHub/Gmail does not grant access to their page contents.

YouTube autoplay now requires a title match, plus artist evidence when an artist is specified. Unrelated results are not played. Small spelling differences may match; badly misheard titles may need repeating. Playback is verified from the target watch page and progressing video time; ads are reported separately rather than claimed as the requested song. Website redesigns, consent/sign-in/verification pages, ads and autoplay rules may still require manual interaction.

## Validation

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Development additionally runs JavaScript tests with `node --test tests/js/browser.test.mjs`; Node is not required to use Jarvis or the Chrome extension.

Unit tests and mocked Chrome API tests do not verify your Windows microphone, CUDA runtime, native-host installation or live YouTube page. Those require the live steps above. The Unix IPC integration test is skipped where this development environment forbids opening local listeners.
