"""OmniDesk Voice Assistant - Master Asynchronous Orchestrator.

Coordinates microphone capture, wake-word triggering, Whisper STT,
Ollama LLM intent parsing, skill execution, and SAPI5 voice synthesis.
Supports concurrent voice listening and terminal keyboard command input.
"""

from __future__ import annotations

import asyncio
import logging
import signal
import sys
from pathlib import Path

# Add project root to sys.path to allow absolute imports
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from omni_agent.config.settings import get_settings
from omni_agent.core.brain import CommandIntent, IntentRouter
from omni_agent.core.listener import AudioListener
from omni_agent.core.speaker import Speaker
from omni_agent.core.transcriber import WhisperTranscriber
from omni_agent.skills.app_launcher import launch_app
from omni_agent.skills.file_ops import create_folder, explore_directory, move_file, rename_file
from omni_agent.skills.messaging import send_whatsapp_message
from omni_agent.skills.system_ops import capture_screenshot, system_control
from omni_agent.skills.web_media import play_youtube


def setup_logging() -> logging.Logger:
    """Configures dual logging to console and agent.log file."""
    settings = get_settings()

    logger = logging.getLogger("OmniDesk")
    logger.setLevel(logging.DEBUG if settings.DEBUG else logging.INFO)

    formatter = logging.Formatter(
        "[%(asctime)s] [%(levelname)s] [%(name)s]: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )

    # 1. Console Stream Handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    # 2. Persistent File Handler (agent.log)
    try:
        file_handler = logging.FileHandler(settings.LOG_FILE, encoding="utf-8")
        file_handler.setLevel(logging.DEBUG)
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)
    except Exception as exc:
        print(f"Warning: Could not initialize file logger: {exc}")

    return logger


class OmniDeskAgent:
    """Main Orchestrator tying listener, brain, skills, and speaker together."""

    def __init__(self, logger: logging.Logger) -> None:
        self.logger = logger
        self.settings = get_settings()
        self.speaker = Speaker()
        self.transcriber = WhisperTranscriber()
        self.brain = IntentRouter()
        self.listener = AudioListener()
        self._is_running = True

    def display_banner(self) -> None:
        """Prints startup banner and active configuration to terminal."""
        banner = f"""
======================================================================
  OmniDesk - 100% Free Open-Source Windows Desktop Voice Assistant
======================================================================
  - Version:        {self.settings.VERSION}
  - Wake Word:      {self.settings.WAKE_WORD_MODEL} (or VAD Voice Activity)
  - Push-To-Talk:   [{self.settings.PUSH_TO_TALK_HOTKEY.upper()}]
  - Speech-To-Text: {self.transcriber.engine_name}
  - LLM Brain:      {self.settings.OLLAMA_MODEL} ({self.settings.OLLAMA_BASE_URL})
  - Text-To-Speech: {self.speaker.engine_type}
  - Audit Log:      {self.settings.LOG_FILE}
  - Dual Mode:      Speak via mic OR type directly in terminal prompt!
======================================================================
"""
        print(banner)

    def print_help(self) -> None:
        """Displays command examples."""
        help_text = """
--- Available Voice & Terminal Commands ---
  - screenshot            : Capture full screen to exports/screenshots/
  - open [app]            : Launch Antigravity, Word, Photos, Explorer, Notepad, etc.
  - play [song/query]     : Search and play video/music on YouTube
  - volume up / down      : Increase or decrease system volume
  - mute / unmute         : Toggle volume mute
  - lock screen           : Lock Windows workstation
  - make folder [name]    : Create folder in Desktop or Documents
  - move [file] to [dir]  : Move file to destination folder
  - send whatsapp to [X]  : Automate WhatsApp Web messaging
  - listen / mic          : Trigger microphone recording
  - help                  : Show this cheat sheet
  - exit / quit           : Shut down OmniDesk
-------------------------------------------
"""
        print(help_text)

    async def execute_intent(self, intent: CommandIntent) -> str:
        """Dispatches validated intent to the corresponding automation skill."""
        self.logger.info("Executing intent: action='%s', target='%s'", intent.action, intent.target)

        # 1. Screenshot capture
        if intent.action == "screenshot":
            result = capture_screenshot()
            return result.get("message", "Screenshot captured.")

        # 2. Desktop Application Launcher
        elif intent.action == "open_app":
            result = launch_app(intent.target)
            return result.get("message", f"Opened {intent.target}")

        # 3. YouTube Search & Playback
        elif intent.action == "youtube_play":
            query = intent.parameters.query or intent.target
            result = await play_youtube(query)
            return result.get("message", f"Playing {query} on YouTube")

        # 4. Folder Creation
        elif intent.action == "file_create":
            folder_name = intent.target
            dest = intent.parameters.destination
            result = create_folder(folder_name, dest)
            return result.get("message", f"Created folder {folder_name}")

        # 5. File Movement
        elif intent.action == "file_move":
            src = intent.target
            dest = intent.parameters.destination
            result = move_file(src, dest)
            return result.get("message", f"Moved {src} to {dest}")

        # 6. File Renaming
        elif intent.action == "file_rename":
            src = intent.target
            new_name = intent.parameters.destination
            result = rename_file(src, new_name)
            return result.get("message", f"Renamed {src}")

        # 7. WhatsApp Messaging
        elif intent.action == "send_whatsapp":
            recipient = intent.parameters.recipient or intent.target
            message = intent.parameters.message
            if not message:
                return f"Could not determine message text for {recipient}."
            result = await send_whatsapp_message(recipient, message)
            return result.get("message", f"WhatsApp message sent to {recipient}")

        # 8. System Controls (Volume, Media, Workstation Lock)
        elif intent.action == "system_control":
            result = system_control(intent.target)
            return result.get("message", f"System control {intent.target} executed")

        # Unrecognized Command
        else:
            return "I am not sure how to handle that request yet. Type 'help' for examples."

    async def voice_loop(self) -> None:
        """Background loop handling microphone wake detection and STT processing."""
        while self._is_running:
            try:
                # 1. Wait for wake-word, hotkey, or voice activity
                activated = await self.listener.wait_for_wake_word_or_hotkey()
                if not activated or not self._is_running:
                    continue

                self.logger.info("Wake trigger activated! Capturing speech...")

                # 2. Record speech until 1.2s silence
                audio_buffer = await self.listener.record_user_speech()
                if audio_buffer is None or len(audio_buffer) == 0:
                    continue

                # 3. Transcribe audio locally using Faster-Whisper
                transcript = self.transcriber.transcribe(audio_buffer)
                if transcript == "[WHISPER_NOT_INSTALLED]":
                    msg = "Voice audio detected! However, Faster-Whisper is not installed. Run 'pip install faster-whisper' or type commands below."
                    print(f"\n[OmniDesk]: {msg}\nOmniDesk > ", end="", flush=True)
                    self.speaker.say(msg, wait=False)
                    continue

                if not transcript:
                    continue

                print(f"\n[USER (Voice)]: \"{transcript}\"")
                self.logger.info("USER (Voice): \"%s\"", transcript)

                # 4. Parse intent via Ollama / strict Pydantic JSON schema
                intent = await self.brain.parse_intent(transcript)
                self.logger.info("PARSED INTENT: %s", intent.model_dump_json())

                # 5. Execute mapped skill and collect feedback
                response_message = await self.execute_intent(intent)
                print(f"[OMNIDESK]: {response_message}\nOmniDesk > ", end="", flush=True)
                self.logger.info("RESPONSE: %s", response_message)

                # 6. Announce outcome to user via pyttsx3
                await self.speaker.speak(response_message)

            except asyncio.CancelledError:
                break
            except Exception as loop_err:
                self.logger.error("Unhandled error in voice loop: %s", loop_err, exc_info=True)
                await asyncio.sleep(0.5)

    async def terminal_input_loop(self) -> None:
        """Concurrent terminal keyboard input loop for zero-friction interaction."""
        loop = asyncio.get_running_loop()

        while self._is_running:
            try:
                # Non-blocking terminal input
                user_input = await loop.run_in_executor(None, input, "OmniDesk > ")
                user_text = user_input.strip()
                if not user_text:
                    continue

                if user_text.lower() in ("exit", "quit", "q"):
                    print("Exiting OmniDesk...")
                    self._is_running = False
                    break

                if user_text.lower() in ("help", "?"):
                    self.print_help()
                    continue

                if user_text.lower() in ("listen", "mic", "record", "speak"):
                    print("[OmniDesk]: Listening to microphone now... Speak your command!")
                    self.listener.trigger_manual_listen()
                    continue

                # Execute typed command through Brain & Skills
                print(f"\n[USER (Terminal)]: \"{user_text}\"")
                self.logger.info("USER (Terminal): \"%s\"", user_text)

                intent = await self.brain.parse_intent(user_text)
                self.logger.info("PARSED INTENT: %s", intent.model_dump_json())

                response_message = await self.execute_intent(intent)
                print(f"[OMNIDESK]: {response_message}\n")
                self.logger.info("RESPONSE: %s", response_message)

                self.speaker.say(response_message, wait=False)

            except (EOFError, KeyboardInterrupt):
                self._is_running = False
                break
            except Exception as exc:
                self.logger.error("Terminal input loop error: %s", exc)

    async def run(self) -> None:
        """Main orchestrator running concurrent voice and terminal listeners."""
        self.display_banner()
        self.listener.start_stream()

        # Announce readiness
        self.speaker.say("OmniDesk ready. Listening.", wait=False)
        print("\n[OmniDesk Ready] Speak into your mic or type a command below and press Enter (type 'help' for examples):\n")

        # Run Voice Loop and Terminal Input Loop concurrently
        await asyncio.gather(
            self.voice_loop(),
            self.terminal_input_loop(),
            return_exceptions=True
        )

        self.shutdown()

    def shutdown(self) -> None:
        """Cleanly releases audio devices, workers, and background threads."""
        self.logger.info("Initiating OmniDesk shutdown...")
        self._is_running = False
        self.listener.stop_stream()
        self.speaker.stop()
        self.logger.info("OmniDesk terminated cleanly.")


def main() -> None:
    """Application entry point with graceful signal interceptors."""
    logger = setup_logging()
    agent = OmniDeskAgent(logger)

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    def handle_signal(*args) -> None:
        print("\nShutdown requested (Ctrl+C). Terminating OmniDesk...")
        agent._is_running = False
        for task in asyncio.all_tasks(loop):
            task.cancel()

    signal.signal(signal.SIGINT, handle_signal)

    try:
        loop.run_until_complete(agent.run())
    except (KeyboardInterrupt, SystemExit):
        agent.shutdown()
    finally:
        loop.close()


if __name__ == "__main__":
    main()
