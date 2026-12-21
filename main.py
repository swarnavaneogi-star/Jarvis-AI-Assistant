from core.tts import speak


def main() -> None:
    speak("Initialising JARVIS...")
    print("Loading voice components. Please wait...", flush=True)

    from core.brain import (
        close_browser, handle_command, prepare_voice_turn, finish_voice_turn,
    )

    wake_cleanup = None
    try:
        from core.speech import prepare_speech, take_command
        from core.wake_word import close_wake_word, is_wake_word_detected

        wake_cleanup = close_wake_word

        prepare_speech()

        speak("Ready, sir.")
        print(
            "Say 'Hey Jarvis', then wait for "
            "'Listening... speak now.'",
            flush=True,
        )

        while True:
            if not is_wake_word_detected():
                continue

            print("[BUSY] Preparing to hear your command.", flush=True)
            token = prepare_voice_turn()
            command = ""
            try:
                speak("Yes sir")
                command = take_command()
                if not command:
                    speak("Sorry sir, I couldn't understand you.")
                    continue
                print("[BUSY] Handling command; wake-word listening is paused.", flush=True)
                if not handle_command(command):
                    break
            finally:
                finish_voice_turn(command, token)

    except KeyboardInterrupt:
        print("\nStopping JARVIS...", flush=True)

    finally:
        try:
            if wake_cleanup is not None:
                wake_cleanup()
        finally:
            close_browser()


if __name__ == "__main__":
    main()
