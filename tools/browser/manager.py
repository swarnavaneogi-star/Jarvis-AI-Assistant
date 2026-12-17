"""Own one Selenium session and return evidence-based results."""
import os
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import quote_plus, urlparse

@dataclass
class ToolResult:
    success: bool
    action: str
    message: str
    verified: bool = False
    data: dict[str, Any] = field(default_factory=dict)

class BrowserManager:
    def __init__(self, browser=None, timeout=15):
        self.browser = (browser or os.getenv("JARVIS_BROWSER", "chrome")).lower()
        self.timeout = timeout
        self.driver = None

    def start(self):
        if self.driver is not None:
            try:
                self.driver.current_window_handle
                return self.driver
            except Exception:
                self.close()
        if self.browser not in {"chrome", "edge", "firefox"}:
            raise ValueError("Choose chrome, edge, or firefox for JARVIS_BROWSER.")
        from selenium import webdriver
        factory = {"chrome": webdriver.Chrome, "edge": webdriver.Edge, "firefox": webdriver.Firefox}
        self.driver = factory[self.browser]()
        self.driver.set_page_load_timeout(30)
        return self.driver

    def close(self):
        driver, self.driver = self.driver, None
        if driver is not None:
            try:
                driver.quit()
            except Exception:
                pass

    def execute(self, intent):
        action, query = intent.action, intent.query
        if action == "close_browser":
            if self.driver is None:
                return ToolResult(False, action, "There is no Jarvis browser open, sir.")
            self.close()
            return ToolResult(True, action, "I closed the Jarvis browser, sir.", True)
        if action in {"back", "forward", "refresh", "new_tab", "close_tab"} and self.driver is None:
            return ToolResult(False, action, "Please open the Jarvis browser first, sir.")
        try:
            driver = self.start()
            if action in {"open_youtube", "open_google", "youtube_search", "google_search", "youtube_play"}:
                return self._navigate(driver, action, query)
            if action in {"back", "forward", "refresh"}:
                getattr(driver, action)()
                return ToolResult(True, action, "I sent the browser command, sir.", False, {"url": driver.current_url})
            if action == "new_tab":
                before = set(driver.window_handles)
                driver.switch_to.new_window("tab")
                verified = len(set(driver.window_handles) - before) == 1
                return ToolResult(verified, action, "New tab opened, sir." if verified else "I couldn't verify the new tab, sir.", verified)
            if action == "close_tab":
                handles = driver.window_handles
                if len(handles) <= 1:
                    return ToolResult(False, action, "That's the last tab. Say close browser to close it, sir.")
                current = driver.current_window_handle
                driver.close()
                driver.switch_to.window(driver.window_handles[-1])
                verified = current not in driver.window_handles
                return ToolResult(verified, action, "Tab closed, sir." if verified else "I couldn't verify the tab closed, sir.", verified)
            return ToolResult(False, action, "I don't support that browser action yet, sir.")
        except Exception as exc:
            print(f"Browser error ({action}): {type(exc).__name__}: {exc}")
            return ToolResult(False, action, "I couldn't complete the browser action, sir. Please check the terminal.", data={"error": str(exc)})

    def _navigate(self, driver, action, query):
        youtube = action.startswith("youtube") or action == "open_youtube"
        if action in {"youtube_search", "youtube_play"}:
            url = "https://www.youtube.com/results?search_query=" + quote_plus(query)
        elif action == "google_search":
            url = "https://www.google.com/search?q=" + quote_plus(query)
        else:
            url = "https://www.youtube.com/" if youtube else "https://www.google.com/"
        driver.get(url)
        host = (urlparse(driver.current_url).hostname or "").lower()
        expected = "youtube.com" if youtube else "google.com"
        verified = host == expected or host.endswith("." + expected)
        if not verified:
            return ToolResult(False, action, "The browser opened an unexpected page, sir.", data={"url": driver.current_url})
        if action == "youtube_play":
            return self._play_first(driver, query)
        message = "YouTube is open, sir." if action == "open_youtube" else "Google is open, sir." if action == "open_google" else f"I opened search results for {query}, sir."
        return ToolResult(True, action, message, True, {"url": driver.current_url})

    def _play_first(self, driver, query):
        from selenium.webdriver.common.by import By
        from selenium.webdriver.support.ui import WebDriverWait
        from selenium.webdriver.support import expected_conditions as EC
        wait = WebDriverWait(driver, self.timeout)
        result = wait.until(EC.element_to_be_clickable((By.CSS_SELECTOR, "ytd-video-renderer a#video-title")))
        title = result.get_attribute("title") or result.text or "the first result"
        result.click()
        wait.until(lambda d: urlparse(d.current_url).path == "/watch")
        try:
            wait.until(lambda d: d.execute_script("const v=document.querySelector('video'); return !!v && !v.paused && v.currentTime > 0;"))
            return ToolResult(True, "youtube_play", f"Playback has started for {title}, sir.", True, {"title": title, "url": driver.current_url})
        except Exception:
            return ToolResult(True, "youtube_play", f"I opened {title}, sir, but I couldn't verify playback.", False, {"title": title, "url": driver.current_url})
