"""Authenticated local IPC with Chrome's user-installed native messaging host."""
import getpass
import json
import os
from pathlib import Path
import re
from multiprocessing.connection import Client
from multiprocessing import AuthenticationError

HOST_NAME = "com.jarvis.browser"
MAX_MESSAGE = 65536
ACTIONS = {
    "ping", "open_site", "google_search", "youtube_search", "youtube_play",
    "back", "forward", "refresh", "new_tab", "close_tab", "switch_tab",
    "scroll_up", "scroll_down", "pause", "resume", "stop", "mute", "unmute",
    "volume", "volume_up", "volume_down", "seek_forward", "seek_backward", "next_video", "previous_video",
    "select_result", "quiet_media", "restore_media", "get_state", "close_browser",
}


def state_dir():
    custom = os.environ.get("JARVIS_STATE_DIR")
    if custom:
        return Path(custom)
    return Path(os.environ.get("LOCALAPPDATA", str(Path.home() / ".local" / "share"))) / "JarvisAI"


def address():
    if os.name == "nt":
        user = re.sub(r"[^a-zA-Z0-9_-]", "_", getpass.getuser())
        return rf"\\.\pipe\jarvis-browser-{user}", "AF_PIPE"
    return str(state_dir() / "browser.sock"), "AF_UNIX"


def installed():
    return (state_dir() / "bridge.key").is_file() and (state_dir() / "native_host.json").is_file()


def validate_request(request):
    if not isinstance(request, dict) or request.get("action") not in ACTIONS:
        raise ValueError("Unsupported browser action.")
    if set(request) - {"action", "query", "index", "value", "site", "video_id", "expected_query", "token"}:
        raise ValueError("Unknown browser request fields.")
    if len(json.dumps(request).encode("utf-8")) > 8192:
        raise ValueError("Browser request is too large.")
    if "query" in request and (not isinstance(request["query"], str) or len(request["query"]) > 500):
        raise ValueError("Search queries must contain at most 500 characters.")
    if request["action"] in {"google_search", "youtube_search", "youtube_play"} and not request.get("query", "").strip():
        raise ValueError("A search query is required.")
    if request["action"] == "open_site" and request.get("site") not in {"youtube", "google", "instagram", "github", "gmail"}:
        raise ValueError("Unsupported website.")
    if "index" in request and (type(request["index"]) is not int or not 1 <= request["index"] <= 50):
        raise ValueError("Choose a tab or result number between 1 and 50.")
    if "value" in request:
        limit = 100 if request["action"] == "volume" else 600
        if type(request["value"]) is not int or not 0 <= request["value"] <= limit:
            raise ValueError("Invalid media control value.")
    return request


class BridgeUnavailable(RuntimeError):
    pass


class ChromeBridge:
    def request(self, action, **parameters):
        request = validate_request({"action": action, **parameters})
        try:
            key = (state_dir() / "bridge.key").read_bytes()
            if len(key) != 32:
                raise ValueError("Invalid bridge key; run the installer again.")
            target, family = address()
            with Client(target, family=family, authkey=key) as connection:
                # JSON bytes only: never unpickle messages from the pipe.
                connection.send_bytes(json.dumps(request).encode("utf-8"))
                if not connection.poll(45):
                    raise TimeoutError("Chrome did not finish the browser action in time.")
                reply = json.loads(connection.recv_bytes(MAX_MESSAGE).decode("utf-8"))
            if not isinstance(reply, dict):
                raise ValueError("Invalid Chrome response.")
            return reply
        except (OSError, EOFError, ValueError, TimeoutError, AuthenticationError) as exc:
            raise BridgeUnavailable(
                "The personal Chrome connection isn't ready. Open Chrome and click "
                "the Jarvis Browser extension's Connect button."
            ) from exc
