# V5 browser control — first implementation

This is a development build on `v5-browser-control`. Continue in your existing `Jarvis_V1` folder and `.venv`. Speech startup now calibrates once before wake listening and reports recording/transcription timings. Test before merging into `main`.

1. Activate your existing Python 3.13 virtual environment in VS Code.
2. Install only the new dependency: `python -m pip install -r requirements-v5.txt`
3. Run offline tests: `python -m unittest discover -s tests -v`
4. Run `.\.venv\Scripts\python.exe main.py` in PowerShell. Wait for `[WAKE LISTENING]`, say the wake word once, then wait for `Listening... speak now.` before speaking the entire command. Try `open google`, `search google for Python`, `now open youtube`, or `open YouTube and play Tose Naina by Arijit Singh`.

Jarvis currently listens for wake words only while waiting for a new request. Wake listening pauses during command capture, transcription, browser actions and spoken replies. `[BUSY]` identifies those periods; wait for the next `[WAKE LISTENING]` before waking it again. This build does not support interrupting a running task by voice.

Command capture now waits for two seconds of silence before ending a phrase (up to a 20-second phrase limit). This accommodates pauses within a longer request at the cost of about one extra second after you finish speaking. To change the silence allowance without editing code, set `$env:JARVIS_COMMAND_PAUSE = "2.5"` before launching; supported values are 0.5–5 seconds.

For a failed-command recording, set `$env:JARVIS_DEBUG_AUDIO = "1"` before launching. Each captured command overwrites `.jarvis-debug/last_command.wav`; copy a failed recording before making another request. Remove the variable or set it to `"0"` to stop saving recordings. Longer capture does not guarantee correct Whisper transcription, especially for song titles and names.

Chrome is the default. Before starting Jarvis, PowerShell users can choose Edge with `$env:JARVIS_BROWSER = "edge"` or Firefox with `$env:JARVIS_BROWSER = "firefox"`; choose Chrome with `$env:JARVIS_BROWSER = "chrome"`. Install the selected browser first. Selenium Manager may need internet to obtain a matching driver.

Jarvis controls a separate automated browser session, not your existing signed-in browser. Website consent, sign-in, ads, changing page layouts, and autoplay may prevent playback. Jarvis reports when it cannot verify playback. It selects the first search result, which may not be the exact requested track, and playback verification may detect an ad. Back/forward/refresh report that the command was sent, not that a page change was verified. Closing Jarvis closes its controlled browser.

