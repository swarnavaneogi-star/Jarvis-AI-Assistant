"""Small deterministic parser; advanced language understanding is a later phase."""
import re
from dataclasses import dataclass

@dataclass(frozen=True)
class Intent:
    action: str
    query: str = ""


def parse_browser_command(command: str) -> Intent | None:
    text = re.sub(r"\s+", " ", command.lower().strip()).strip(" .?!")
    # Strip only leading request wrappers, never words inside a song/search query.
    prefix = r"^(?:please|now|could you|can you|would you)\b[\s,]+"
    while re.match(prefix, text):
        text = re.sub(prefix, "", text, count=1)
    patterns = (
        (r"(?:open (?:youtube|you tube) and )?play (.+?) (?:on|in) (?:youtube|you tube)", "youtube_play"),
        (r"open (?:youtube|you tube) and play (.+)", "youtube_play"),
        (r"(?:search|look) (?:youtube|you tube) for (.+)", "youtube_search"),
        (r"(?:search|look) (?:google|the web) for (.+)", "google_search"),
        (r"search for (.+) on (?:google|the web)", "google_search"),
    )
    for pattern, action in patterns:
        match = re.fullmatch(pattern, text)
        if match and match.group(1).strip():
            return Intent(action, match.group(1).strip())
    commands = {
        "open youtube": "open_youtube", "open you tube": "open_youtube",
        "open google": "open_google", "go back": "back", "browser back": "back",
        "go forward": "forward", "browser forward": "forward",
        "refresh": "refresh", "refresh page": "refresh", "reload page": "refresh",
        "new tab": "new_tab", "open new tab": "new_tab",
        "close tab": "close_tab", "close browser": "close_browser",
    }
    action = commands.get(text)
    return Intent(action) if action else None

