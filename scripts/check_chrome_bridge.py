"""Check Chrome connection without loading any voice/GPU models."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools.browser.bridge import ChromeBridge, BridgeUnavailable

if __name__ == "__main__":
    try:
        response = ChromeBridge().request("ping")
        print(response.get("message", "No message from Chrome."))
        sys.exit(0 if response.get("success") else 1)
    except BridgeUnavailable as exc:
        print(exc)
        sys.exit(1)
