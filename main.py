from core.tts import speak


def main() -> None:
    speak("Initialising JARVIS...")
    print("Loading voice components. Please wait...", flush=True)

    from core.brain import close_browser, handle_command

    try:
        from core.speech import prepare_speech, take_command
        from core.wake_word import is_wake_word_detected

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

            speak("Yes sir")

            command = take_command()

            if not command:
                speak("Sorry sir, I couldn't understand you.")
                continue

            if not handle_command(command):
                break

    except KeyboardInterrupt:
        print("\nStopping JARVIS...", flush=True)

    finally:
        close_browser()


if __name__ == "__main__":
    main()