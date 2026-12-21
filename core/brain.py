from datetime import datetime
from core.tts import speak
from tools.browser.intents import parse_browser_command
from tools.browser.manager import BrowserManager

_browser = BrowserManager()

def close_browser():
    _browser.close()


def prepare_voice_turn():
    return _browser.quiet_media()


def finish_voice_turn(command, token):
    intent = parse_browser_command(command or "")
    # A requested playback change overrides the temporary pause/resume cycle.
    changed_media = intent and intent.action in {
        "youtube_play", "select_result", "pause", "resume", "stop",
        "next_video", "previous_video", "close_tab", "close_browser",
    }
    if not changed_media:
        _browser.restore_media(token)


def handle_command(command: str) -> bool:
    if not command:
        speak("I didn't catch that, sir.")
        return True

    command = command.lower().strip().strip(" .?!,")

    intent = parse_browser_command(command)
    if intent and intent.action == "missing_media_query":
        speak("Please repeat the command with the song title and artist, sir.")

    elif intent:
        speak(_browser.execute(intent).message)

    elif command in ("hello", "hi", "hey"):
        speak("Hello sir. How can I help you?")

    elif "good morning" in command:
        speak("Good morning, sir. I hope you have a great day.")

    elif "good afternoon" in command:
        speak("Good afternoon, sir. How can I assist you?")

    elif "good evening" in command:
        speak("Good evening, sir. How can I help you?")

    elif "good night" in command:
        speak("Good night, sir. Have a peaceful night.")

    elif "how are you" in command:
        speak("I am doing great, sir.")

    elif "what is the date" in command or "today's date" in command or "tell me the date" in command:
        speak(datetime.now().strftime("Today is %A, %d %B %Y, sir."))

    elif (
        "thank you" in command
        or "thanks" in command
        or "thank u" in command
    ):
        speak("You're welcome, sir.")

    elif (
        "what time" in command
        or "what is the time" in command
        or "time is it" in command
        or "tell me the time" in command
    ):
        speak(datetime.now().strftime("The time is %I:%M %p, sir."))

    elif "who are you" in command or "what is your name" in command:
        speak("I am JARVIS, your personal AI assistant.")

    elif command in {"bye", "goodbye", "good bye", "bye bye", "exit jarvis", "stop jarvis"}:
        speak("Goodbye, sir. Standing by.")
        return False

    else:
        speak("I heard you, sir, but I don't know that command yet.")

    return True
