"""Speech-To-Text (STT) Engine for OmniDesk.

Multi-Tier Transcription Pipeline:
1. Faster-Whisper: Fast, local GPU/CPU neural STT (default offline model).
2. SpeechRecognition: Lightweight fallback STT engine (offline Sphinx or free Web STT).
3. Audio Capture Buffer: Auto-saves last_command.wav in data/ for inspection.
"""

from __future__ import annotations

import logging
import time
import wave
from pathlib import Path
from typing import Any, Optional

try:
    import numpy as np
except ImportError:
    np = None

from omni_agent.config.settings import get_settings

logger = logging.getLogger("OmniDesk.Transcriber")


class WhisperTranscriber:
    """Multi-tiered speech recognition engine."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self._model = None
        self._sr_recognizer = None
        self._device = "cpu"
        self._compute_type = "int8"
        self.engine_name = "None"
        self.is_available = False
        self._init_engine()

    def _init_engine(self) -> None:
        """Attempts to load Faster-Whisper, then SpeechRecognition fallback."""
        # 1. Try Faster-Whisper
        try:
            from faster_whisper import WhisperModel

            device = self.settings.WHISPER_DEVICE
            compute_type = self.settings.WHISPER_COMPUTE_TYPE

            if device == "auto":
                try:
                    import torch
                    if torch.cuda.is_available():
                        device = "cuda"
                        compute_type = "float16" if compute_type == "auto" else compute_type
                    else:
                        device = "cpu"
                        compute_type = "int8" if compute_type == "auto" else compute_type
                except ImportError:
                    device = "cpu"
                    compute_type = "int8" if compute_type == "auto" else compute_type

            if compute_type == "auto":
                compute_type = "float16" if device == "cuda" else "int8"

            self._device = device
            self._compute_type = compute_type

            logger.info("Loading Faster-Whisper '%s' on %s (%s)...",
                        self.settings.WHISPER_MODEL_SIZE, self._device, self._compute_type)

            self._model = WhisperModel(
                self.settings.WHISPER_MODEL_SIZE,
                device=self._device,
                compute_type=self._compute_type,
            )
            self.engine_name = f"Faster-Whisper ({self.settings.WHISPER_MODEL_SIZE})"
            self.is_available = True
            logger.info("Faster-Whisper model ready.")
            return

        except Exception as exc:
            logger.debug("Faster-Whisper not loaded: %s", exc)

        # 2. Try SpeechRecognition fallback
        try:
            import speech_recognition as sr
            self._sr_recognizer = sr.Recognizer()
            self.engine_name = "SpeechRecognition"
            self.is_available = True
            logger.info("SpeechRecognition fallback engine initialized.")
            return
        except Exception as exc:
            logger.debug("SpeechRecognition not loaded: %s", exc)

        self.engine_name = "None (Text Mode Active)"
        self.is_available = False
        logger.info("No speech recognizer installed. Run 'pip install faster-whisper' or 'pip install SpeechRecognition'.")

    def _save_last_audio_wav(self, audio: Any) -> Optional[Path]:
        """Saves audio array to a standard 16kHz WAV file in data/ for playback or analysis."""
        if np is None or audio is None or len(audio) == 0:
            return None
        try:
            wav_path = self.settings.DATA_DIR / "last_command.wav"
            self.settings.DATA_DIR.mkdir(parents=True, exist_ok=True)
            pcm16 = (audio * 32767.0).astype(np.int16).tobytes()
            with wave.open(str(wav_path), "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(self.settings.AUDIO_SAMPLE_RATE)
                wf.writeframes(pcm16)
            return wav_path
        except Exception as exc:
            logger.debug("Failed saving audio debug wav: %s", exc)
            return None

    def transcribe(self, audio: Any) -> str:
        """Transcribes a 16kHz float32 mono numpy audio array into English text."""
        if np is None:
            logger.warning("numpy is not installed. Unable to process audio.")
            return ""

        if audio is None or len(audio) == 0:
            return ""

        # Save buffer to WAV
        saved_wav = self._save_last_audio_wav(audio)

        # Tier 1: Faster-Whisper
        if self._model is not None:
            try:
                start_time = time.perf_counter()
                if audio.dtype != np.float32:
                    audio = audio.astype(np.float32)

                segments, info = self._model.transcribe(
                    audio,
                    beam_size=1,
                    language="en",
                    temperature=0.0,
                    vad_filter=True,
                    vad_parameters=dict(min_silence_duration_ms=400),
                )
                text = " ".join(seg.text.strip() for seg in segments if seg.text.strip()).strip()
                elapsed = time.perf_counter() - start_time
                logger.info("Whisper transcribed in %.2fs: '%s'", elapsed, text)
                return text
            except Exception as exc:
                logger.error("Whisper transcription error: %s", exc)

        # Tier 2: SpeechRecognition fallback
        if self._sr_recognizer is not None and saved_wav is not None:
            try:
                import speech_recognition as sr
                with sr.AudioFile(str(saved_wav)) as source:
                    audio_data = self._sr_recognizer.record(source)
                    text = self._sr_recognizer.recognize_google(audio_data)
                    logger.info("SpeechRecognition transcribed: '%s'", text)
                    return text.strip()
            except Exception as sr_err:
                logger.debug("SpeechRecognition error: %s", sr_err)

        return "[WHISPER_NOT_INSTALLED]"
