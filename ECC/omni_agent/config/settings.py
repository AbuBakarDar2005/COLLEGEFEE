"""Settings and environment configuration for OmniDesk Assistant.

Provides strong defaults, environment variable overrides (.env),
whitelisted safety directories, and audio/LLM hardware parameters.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional


def _load_env_file(env_path: Path) -> None:
    """Lightweight .env parser that does not require external dependencies."""
    if not env_path.is_file():
        return
    with open(env_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip()
            val = val.strip().strip("\"'")
            if key not in os.environ:
                os.environ[key] = val


@dataclass
class Settings:
    """Master configuration for the OmniDesk voice assistant."""

    # ---------------- Application Identity ----------------
    APP_NAME: str = "OmniDesk"
    VERSION: str = "1.0.0"
    DEBUG: bool = False

    # ---------------- Paths ----------------
    BASE_DIR: Path = field(default_factory=lambda: Path(__file__).resolve().parent.parent)
    EXPORTS_DIR: Path = field(init=False)
    SCREENSHOTS_DIR: Path = field(init=False)
    DATA_DIR: Path = field(init=False)
    LOG_FILE: Path = field(init=False)
    WHATSAPP_SESSION_DIR: Path = field(init=False)

    # ---------------- Audio & Wake Word ----------------
    AUDIO_SAMPLE_RATE: int = 16000
    AUDIO_CHANNELS: int = 1
    AUDIO_CHUNK_SIZE: int = 1280  # 80ms chunk at 16kHz
    SILENCE_DURATION_SEC: float = 1.2
    SILENCE_ENERGY_THRESHOLD: float = 450.0  # RMS threshold for silence
    MAX_RECORDING_SEC: float = 15.0
    WAKE_WORD_MODEL: str = "hey_jarvis"
    WAKE_WORDS: List[str] = field(
        default_factory=lambda: ["hey jarvis", "jarvis", "omni", "hey agent", "alexa"]
    )
    WAKE_WORD_SENSITIVITY: float = 0.5
    PUSH_TO_TALK_HOTKEY: str = "ctrl+alt+space"
    AUDIO_DEVICE_INDEX: Optional[int] = 0

    # ---------------- Faster Whisper STT ----------------
    WHISPER_MODEL_SIZE: str = "base.en"  # tiny.en, base.en, small.en
    WHISPER_DEVICE: str = "auto"  # 'auto', 'cuda', or 'cpu'
    WHISPER_COMPUTE_TYPE: str = "auto"  # 'float16' for cuda, 'int8' for cpu

    # ---------------- Local LLM / Ollama ----------------
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "llama3.2"  # or 'mistral'
    OLLAMA_TIMEOUT_SEC: float = 30.0

    # ---------------- Voice Feedback (pyttsx3) ----------------
    TTS_RATE: int = 185
    TTS_VOLUME: float = 1.0
    TTS_VOICE_ID: Optional[str] = None  # None selects default Windows SAPI5 voice

    # ---------------- Safety & Security Constraints ----------------
    STRICT_PATH_VALIDATION: bool = True
    CONFIRM_DESTRUCTIVE_ACTIONS: bool = True
    ALLOWED_BASE_DIRECTORIES: List[Path] = field(init=False)

    def __post_init__(self) -> None:
        # Load local .env if present
        env_file = self.BASE_DIR / ".env"
        _load_env_file(env_file)

        # Derive folder paths
        self.EXPORTS_DIR = self.BASE_DIR / "exports"
        self.SCREENSHOTS_DIR = self.EXPORTS_DIR / "screenshots"
        self.DATA_DIR = self.BASE_DIR / "data"
        self.LOG_FILE = self.BASE_DIR / "agent.log"
        self.WHATSAPP_SESSION_DIR = self.DATA_DIR / "whatsapp_profile"

        # Ensure essential directories exist
        self.SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
        self.DATA_DIR.mkdir(parents=True, exist_ok=True)

        # Overrides from environment
        self.DEBUG = os.getenv("OMNI_DEBUG", "false").lower() in ("true", "1", "yes")
        self.WAKE_WORD_MODEL = os.getenv("OMNI_WAKE_WORD_MODEL", self.WAKE_WORD_MODEL)
        self.PUSH_TO_TALK_HOTKEY = os.getenv("OMNI_PUSH_TO_TALK_HOTKEY", self.PUSH_TO_TALK_HOTKEY)
        self.WHISPER_MODEL_SIZE = os.getenv("OMNI_WHISPER_MODEL", self.WHISPER_MODEL_SIZE)
        self.WHISPER_DEVICE = os.getenv("OMNI_WHISPER_DEVICE", self.WHISPER_DEVICE)
        self.WHISPER_COMPUTE_TYPE = os.getenv("OMNI_WHISPER_COMPUTE_TYPE", self.WHISPER_COMPUTE_TYPE)
        self.OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", self.OLLAMA_BASE_URL)
        self.OLLAMA_MODEL = os.getenv("OLLAMA_MODEL", self.OLLAMA_MODEL)
        self.TTS_RATE = int(os.getenv("OMNI_TTS_RATE", str(self.TTS_RATE)))
        self.TTS_VOLUME = float(os.getenv("OMNI_TTS_VOLUME", str(self.TTS_VOLUME)))

        # Define safe user directory whitelists
        user_home = Path.home()
        self.ALLOWED_BASE_DIRECTORIES = [
            user_home / "Desktop",
            user_home / "Documents",
            user_home / "Downloads",
            user_home / "Music",
            user_home / "Pictures",
            user_home / "Videos",
            self.BASE_DIR,
            self.EXPORTS_DIR,
        ]


_SETTINGS_INSTANCE: Optional[Settings] = None


def get_settings() -> Settings:
    """Singleton getter for application settings."""
    global _SETTINGS_INSTANCE
    if _SETTINGS_INSTANCE is None:
        _SETTINGS_INSTANCE = Settings()
    return _SETTINGS_INSTANCE

