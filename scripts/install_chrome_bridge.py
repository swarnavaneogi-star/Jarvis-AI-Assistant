"""Register a user-scoped Chrome native host after loading the unpacked extension."""
import argparse
import json
import os
from pathlib import Path
import re
import secrets
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.browser.bridge import HOST_NAME, state_dir


def install(extension_id):
    if os.name != "nt":
        raise RuntimeError("This installer currently supports Windows only.")
    if not re.fullmatch(r"[a-p]{32}", extension_id):
        raise ValueError("Paste the 32-letter extension ID from chrome://extensions.")
    python = ROOT / ".venv" / "Scripts" / "python.exe"
    if not python.is_file():
        raise FileNotFoundError("The existing Jarvis_V1 .venv was not found.")
    folder = state_dir()
    folder.mkdir(parents=True, exist_ok=True)
    key_file = folder / "bridge.key"
    if not key_file.exists():
        key_file.write_bytes(secrets.token_bytes(32))
    launcher = folder / "jarvis_browser.bat"
    # Escape percent signs because cmd.exe expands them even inside quotes.
    executable = str(python).replace("%", "%%")
    host = str(ROOT / "tools" / "browser" / "native_host.py").replace("%", "%%")
    launcher.write_text(f'@echo off\n"{executable}" "{host}" %*\n', encoding="utf-8")
    manifest = folder / "native_host.json"
    manifest.write_text(json.dumps({
        "name": HOST_NAME,
        "description": "Jarvis Browser connection for your existing Chrome profile",
        "path": str(launcher),
        "type": "stdio",
        "allowed_origins": [f"chrome-extension://{extension_id}/"],
    }, indent=2), encoding="utf-8")
    import winreg
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, rf"Software\Google\Chrome\NativeMessagingHosts\{HOST_NAME}") as key:
        winreg.SetValueEx(key, "", 0, winreg.REG_SZ, str(manifest))
    print("Personal Chrome connection registered for your Windows account.")
    print("In your normal Chrome profile, click Jarvis Browser, then Connect.")
    print("Jarvis will reuse that profile's tabs and signed-in YouTube session.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("extension_id")
    args = parser.parse_args()
    try:
        install(args.extension_id.strip())
    except Exception as exc:
        parser.exit(1, f"Setup error: {exc}\n")
