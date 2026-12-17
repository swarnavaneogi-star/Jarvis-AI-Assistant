# V5 browser control — first implementation

This is a development build. Your tested voice files remain unchanged except for connecting the browser and closing it on exit. Use a separate branch or copy and test before merging.

1. Activate your existing Python 3.13 virtual environment in VS Code.
2. Install only the new dependency: `python -m pip install -r requirements-v5.txt`
3. Run offline tests: `python -m unittest discover -s tests -v`
4. Run `python main.py`, say the wake word, then try `open google`, `search google for Python`, `open youtube`, or `open YouTube and play Tose Naina by Arijit Singh`.

Chrome is the default. Before starting Jarvis, PowerShell users can choose Edge with `$env:JARVIS_BROWSER = "edge"` or Firefox with `$env:JARVIS_BROWSER = "firefox"`; choose Chrome with `$env:JARVIS_BROWSER = "chrome"`. Install the selected browser first. Selenium Manager may need internet to obtain a matching driver.

Jarvis controls a separate automated browser session, not your existing signed-in browser. Website consent, sign-in, ads, changing page layouts, and autoplay may prevent playback. Jarvis reports when it cannot verify playback. It selects the first search result, which may not be the exact requested track, and playback verification may detect an ad. Back/forward/refresh report that the command was sent, not that a page change was verified. Closing Jarvis closes its controlled browser.
