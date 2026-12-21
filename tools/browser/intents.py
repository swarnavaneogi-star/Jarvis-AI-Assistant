"""Deterministic browser/media intents; tools never parse human language."""
import re
from dataclasses import dataclass

@dataclass(frozen=True)
class Intent:
    action: str
    query: str = ""
    value: int | None = None

ORDINALS = {"first":1,"second":2,"third":3,"fourth":4,"fifth":5,"sixth":6,"seventh":7,"eighth":8,"ninth":9,"tenth":10}


def parse_browser_command(command: str) -> Intent | None:
    text = re.sub(r"\s+", " ", command.lower().strip()).strip(" .?!")
    prefix = r"^(?:hey jarvis|jarvis|please|now|could you|can you|would you)\b[\s,]+"
    while re.match(prefix, text):
        text = re.sub(prefix, "", text, count=1)
    commands = {
        "go back":"back", "browser back":"back", "go forward":"forward", "browser forward":"forward",
        "refresh":"refresh", "refresh page":"refresh", "reload page":"refresh",
        "new tab":"new_tab", "open new tab":"new_tab", "close tab":"close_tab", "close this tab":"close_tab",
        "close browser":"close_browser", "scroll down":"scroll_down", "scroll up":"scroll_up",
        "pause":"pause", "pause it":"pause", "pause video":"pause", "pause the video":"pause", "pause music":"pause",
        "resume":"resume", "resume it":"resume", "resume the video":"resume", "continue playing":"resume",
        "stop":"stop", "stop it":"stop", "stop playback":"stop", "stop music":"stop", "stop the video":"stop",
        "mute":"mute", "mute it":"mute", "mute youtube":"mute", "unmute":"unmute", "unmute it":"unmute",
        "increase volume":"volume_up", "volume up":"volume_up", "decrease volume":"volume_down", "volume down":"volume_down",
        "next video":"next_video", "next song":"next_video", "previous video":"previous_video", "previous song":"previous_video",
        "what page is open":"get_state", "what tab is open":"get_state",
    }
    if text in commands:
        return Intent(commands[text])
    if text in {"open youtube and play", "open you tube and play", "play on youtube", "play on you tube"}:
        return Intent("missing_media_query")
    match = re.fullmatch(r"(?:open|go to|launch) (youtube|you tube|google|instagram|github|gmail)(?: for me)?", text)
    if match:
        site = match.group(1).replace(" ", "")
        return Intent("open_"+site)
    match = re.fullmatch(r"(?:play|open) (?:the )?(first|second|third|fourth|fifth|\d+)(?: (?:one|result|video))", text)
    if match:
        number = match.group(1)
        return Intent("select_result", value=ORDINALS.get(number, int(number) if number.isdigit() else 0))
    match = re.fullmatch(r"(?:switch to|open) (?:the )?(first|second|third|fourth|fifth|\d+) tab", text) or re.fullmatch(r"switch to tab (\d+)", text)
    if match:
        number=match.group(1)
        return Intent("switch_tab", value=ORDINALS.get(number,int(number) if number.isdigit() else 0))
    match = re.fullmatch(r"(?:set )?(?:youtube )?volume(?: to)? (\d+)(?: percent|%)?", text)
    if match:
        value=int(match.group(1))
        return Intent("volume",value=value) if 0<=value<=100 else None
    match = re.fullmatch(r"(?:skip|seek|go) (forward|back|backward)(?: (\d+) seconds)?",text)
    if match:
        value=int(match.group(2) or 10)
        return Intent("seek_forward" if match.group(1)=="forward" else "seek_backward",value=value) if 1<=value<=600 else None
    patterns = (
        (r"(?:open (?:youtube|you tube) and )?play (.+?) (?:on|in) (?:youtube|you tube)","youtube_play"),
        (r"open (?:youtube|you tube) and play (.+)","youtube_play"),
        (r"(?:search|look) (?:youtube|you tube) for (.+)","youtube_search"),
        (r"search for (.+) on (?:youtube|you tube)","youtube_search"),
        (r"(?:search|look) (?:google|the web) for (.+)","google_search"),
        (r"search for (.+) on (?:google|the web)","google_search"),
        (r"(?:go to|open) (?:chrome|the browser|browser) and search(?: for)? (.+)","google_search"),
        (r"search(?: for)? (.+)","google_search"),
        (r"play (.+)","youtube_play"),
    )
    for pattern, action in patterns:
        match = re.fullmatch(pattern,text)
        if match and match.group(1).strip():
            return Intent(action,match.group(1).strip())
    return None
