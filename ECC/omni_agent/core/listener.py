"""Real-time microphone listener, wake-word detector, and voice activity recorder.

Features:
- Low-latency audio streaming via sounddevice and numpy
- OpenWakeWord detection engine ("Hey Jarvis", "Alexa", etc.)
- Push-to-Talk hotkey trigger (default: Ctrl+Alt+Space)
- Energy-based Voice Activity Detection (VAD) fallback when wake-word engine is unavailable
- Manual programmatic trigger support for terminal integration
"""

from __future__ import annotations

import asyncio
import logging
import queue
import time
from typing import Any, List, Optional

try:
    import numpy as np
except ImportError:
    np = None

from omni_agent.config.settings import get_settings

logger = logging.getLogger("OmniDesk.Listener")


class AudioListener:
    """Manages audio capture stream, wake-word triggering, and speech buffer segmentation."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self._audio_queue: queue.Queue = queue.Queue()
        self._running = False
        self._stream = None
        self._wake_model = None
        self._hotkey_triggered = False
        self._manual_triggered = False
        self._pre_roll_buffer: List[Any] = []
        self.last_trigger_source = "none"
        self._consecutive_voice_chunks = 0
        self._init_wake_engine()
        self._init_hotkey()

    def _init_wake_engine(self) -> None:
        """Initializes openWakeWord model if installed."""
        try:
            import openwakeword
            from openwakeword.model import Model

            self._wake_model = Model(
                wakeword_models=[self.settings.WAKE_WORD_MODEL],
                inference_framework="onnx"
            )
            logger.info("openWakeWord engine loaded with model: %s", self.settings.WAKE_WORD_MODEL)
        except Exception as exc:
            logger.info(
                "openWakeWord not loaded (%s). Listener is using automatic Voice Activity Detection (VAD) & Push-to-Talk.",
                exc
            )
            self._wake_model = None

    def _init_hotkey(self) -> None:
        """Registers global push-to-talk hotkey."""
        try:
            import keyboard

            def _on_hotkey() -> None:
                logger.info("Push-to-talk hotkey '%s' pressed.", self.settings.PUSH_TO_TALK_HOTKEY)
                self._hotkey_triggered = True

            keyboard.add_hotkey(self.settings.PUSH_TO_TALK_HOTKEY, _on_hotkey)
            logger.info("Global hotkey '%s' active.", self.settings.PUSH_TO_TALK_HOTKEY)
        except Exception as exc:
            logger.debug("Keyboard hotkey listener skipped: %s", exc)

    def trigger_manual_listen(self) -> None:
        """Manually triggers speech recording (e.g. from terminal command or button)."""
        self._manual_triggered = True

    def _audio_callback(self, indata, frames, time_info, status) -> None:
        """Sounddevice stream callback running on high-priority audio thread."""
        if status:
            logger.debug("Audio stream status: %s", status)
        if self._running:
            self._audio_queue.put(indata.copy())

    def start_stream(self) -> None:
        """Starts the audio capture stream."""
        if self._stream is not None:
            return

        try:
            import sounddevice as sd

            self._running = True
            self._stream = sd.InputStream(
                samplerate=self.settings.AUDIO_SAMPLE_RATE,
                channels=self.settings.AUDIO_CHANNELS,
                dtype="float32",
                blocksize=self.settings.AUDIO_CHUNK_SIZE,
                device=self.settings.AUDIO_DEVICE_INDEX,
                callback=self._audio_callback,
            )
            self._stream.start()
            logger.info("Microphone stream started (Rate=%s Hz, Chunk=%s).",
                        self.settings.AUDIO_SAMPLE_RATE, self.settings.AUDIO_CHUNK_SIZE)
        except Exception as exc:
            logger.error("Failed to start sounddevice microphone stream: %s", exc)
            self._running = False

    def stop_stream(self) -> None:
        """Halts and disposes the audio stream."""
        self._running = False
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            except Exception:
                pass
            self._stream = None
        logger.info("Microphone stream stopped.")

    def _calculate_rms(self, chunk: Any) -> float:
        """Computes Root-Mean-Square energy of audio chunk in 16-bit PCM scale."""
        if np is None or chunk is None:
            return 0.0
        try:
            pcm16 = chunk * 32767.0
            return float(np.sqrt(np.mean(pcm16 ** 2)))
        except Exception:
            return 0.0

    async def wait_for_wake_word_or_hotkey(self) -> bool:
        """Polls audio stream for wake-word, hotkey, or voice activity detection."""
        if not self._running:
            self.start_stream()

        loop = asyncio.get_running_loop()

        while self._running:
            # 1. Manual trigger check
            if self._manual_triggered:
                self._manual_triggered = False
                self.last_trigger_source = "manual"
                return True

            # 2. Check hotkey trigger
            if self._hotkey_triggered:
                self._hotkey_triggered = False
                self.last_trigger_source = "hotkey"
                return True

            # 3. Get audio chunk from queue
            try:
                chunk = await loop.run_in_executor(None, lambda: self._audio_queue.get(timeout=0.1))
            except queue.Empty:
                await asyncio.sleep(0.01)
                continue

            # 4. If openWakeWord is active, evaluate predictions
            if self._wake_model is not None and np is not None:
                pcm16_chunk = (chunk * 32767.0).astype(np.int16).flatten()
                prediction = self._wake_model.predict(pcm16_chunk)
                for model_name, score in prediction.items():
                    if score >= self.settings.WAKE_WORD_SENSITIVITY:
                        logger.info("Wake word '%s' detected (Score=%.3f)!", model_name, score)
                        self._wake_model.reset()
                        self.last_trigger_source = "wakeword"
                        return True

            # 5. Energy-Based Voice Activity Detection (VAD) Fallback
            else:
                rms = self._calculate_rms(chunk)
                if rms >= self.settings.SILENCE_ENERGY_THRESHOLD:
                    self._consecutive_voice_chunks += 1
                    # 2 consecutive frames of voice energy (~160ms) triggers listening
                    if self._consecutive_voice_chunks >= 2:
                        self._consecutive_voice_chunks = 0
                        self.last_trigger_source = "vad_voice"
                        if np is not None:
                            self._pre_roll_buffer = [chunk.flatten()]
                        logger.info("Voice activity detected (RMS=%.1f). Activating listener...", rms)
                        return True
                else:
                    self._consecutive_voice_chunks = max(0, self._consecutive_voice_chunks - 1)

            await asyncio.sleep(0.001)

        return False

    async def record_user_speech(self) -> Any:
        """Records speech following wake-word or VAD until 1.2s silence is detected.

        Returns:
            Concatenated numpy array of float32 audio samples.
        """
        # Audible cue that assistant is recording
        try:
            import winsound
            winsound.Beep(950, 100)
        except Exception:
            pass

        logger.info("Recording speech (say your command)...")
        recorded_chunks: List[Any] = []

        # Include initial voice frame so beginning of sentence is not cut off
        if self._pre_roll_buffer:
            recorded_chunks.extend(self._pre_roll_buffer)
            self._pre_roll_buffer = []

        speech_started = (self.last_trigger_source == "vad_voice")
        silence_start_time: Optional[float] = None
        start_time = time.time()

        loop = asyncio.get_running_loop()

        while self._running:
            elapsed = time.time() - start_time
            if elapsed > self.settings.MAX_RECORDING_SEC:
                logger.info("Max recording duration reached (%.1fs). Ending capture.", elapsed)
                break

            try:
                chunk = await loop.run_in_executor(None, lambda: self._audio_queue.get(timeout=0.1))
            except queue.Empty:
                await asyncio.sleep(0.01)
                continue

            if np is not None:
                recorded_chunks.append(chunk.flatten())
            rms = self._calculate_rms(chunk)

            # Check if this chunk contains speech
            if rms >= self.settings.SILENCE_ENERGY_THRESHOLD:
                speech_started = True
                silence_start_time = None
            else:
                # Energy is below threshold (silence)
                if speech_started:
                    now = time.time()
                    if silence_start_time is None:
                        silence_start_time = now
                    elif (now - silence_start_time) >= self.settings.SILENCE_DURATION_SEC:
                        logger.info("1.2s silence detected after speech. Finished recording.")
                        break
                else:
                    # If user hasn't started speaking within 4 seconds, abort
                    if elapsed > 4.0:
                        logger.info("No speech detected within 4s timeout.")
                        break

            await asyncio.sleep(0.001)

        if not recorded_chunks or np is None:
            return np.array([], dtype=np.float32) if np is not None else None

        full_audio = np.concatenate(recorded_chunks, axis=0)
        logger.info("Recorded %.2f seconds of speech.", len(full_audio) / self.settings.AUDIO_SAMPLE_RATE)
        return full_audio
