"""Offline Text-To-Speech (TTS) Feedback Engine for Windows 10/11.

Architecture:
1. Primary: Windows SAPI5 via pyttsx3 in an isolated COM worker thread.
2. Native Fallback: Modern Windows 10/11 WinRT Speech Synthesizer (Windows.Media.SpeechSynthesis)
   with zero extra Python packages or paid APIs.
3. Fallback: Clean console feedback.
"""

from __future__ import annotations

import asyncio
import logging
import queue
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Optional

from omni_agent.config.settings import get_settings

logger = logging.getLogger("OmniDesk.Speaker")


def _play_speech_winrt(text: str) -> bool:
    """Synthesizes and plays speech using native Windows 10/11 WinRT Speech API."""
    if not text:
        return False
    try:
        import winsound

        clean_text = text.replace('"', '`"').replace('$', '`$')
        temp_wav = Path(tempfile.gettempdir()) / f"omni_tts_{int(time.time() * 1000)}.wav"
        ps_code = f"""
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | ? {{ $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' }})[0]
Function Await($WinRtTask, $ResultType) {{
    $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
    $netTask = $asTask.Invoke($null, @($WinRtTask))
    $netTask.Wait(-1) | Out-Null
    $netTask.Result
}}

[Windows.Media.SpeechSynthesis.SpeechSynthesizer, Windows.Media, ContentType = WindowsRuntime] | Out-Null
$synth = New-Object Windows.Media.SpeechSynthesis.SpeechSynthesizer
$stream = Await ($synth.SynthesizeTextToStreamAsync("{clean_text}")) ([Windows.Media.SpeechSynthesis.SpeechSynthesisStream])

$reader = New-Object Windows.Storage.Streams.DataReader($stream)
Await ($reader.LoadAsync($stream.Size)) ([uint32]) | Out-Null
$bytes = New-Object byte[] $stream.Size
$reader.ReadBytes($bytes)

[System.IO.File]::WriteAllBytes("{str(temp_wav).replace('\\', '/')}", $bytes)
"""
        flags = 0
        if hasattr(subprocess, "CREATE_NO_WINDOW"):
            flags = subprocess.CREATE_NO_WINDOW

        res = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_code],
            capture_output=True,
            creationflags=flags,
            timeout=10,
        )
        if res.returncode == 0 and temp_wav.exists() and temp_wav.stat().st_size > 0:
            winsound.PlaySound(str(temp_wav), winsound.SND_FILENAME)
            try:
                temp_wav.unlink(missing_ok=True)
            except Exception:
                pass
            return True
    except Exception as exc:
        logger.debug("WinRT speech synthesis error: %s", exc)
    return False


class Speaker:
    """Thread-safe, non-blocking offline speech synthesizer for Windows."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self._queue: queue.Queue = queue.Queue()
        self._thread: Optional[threading.Thread] = None
        self._running = False
        self._is_ready = threading.Event()
        self.engine_type = "unknown"
        self._start_worker()

    def _start_worker(self) -> None:
        """Starts the dedicated TTS worker thread."""
        self._running = True
        self._thread = threading.Thread(target=self._tts_worker_loop, daemon=True, name="TTS-Worker")
        self._thread.start()
        self._is_ready.wait(timeout=3.0)

    def _tts_worker_loop(self) -> None:
        """Isolated worker managing pyttsx3 or WinRT native fallback."""
        engine = None
        try:
            try:
                import pythoncom
                pythoncom.CoInitialize()
            except ImportError:
                pass

            import pyttsx3

            engine = pyttsx3.init("sapi5")
            engine.setProperty("rate", self.settings.TTS_RATE)
            engine.setProperty("volume", self.settings.TTS_VOLUME)

            if self.settings.TTS_VOICE_ID:
                engine.setProperty("voice", self.settings.TTS_VOICE_ID)

            self.engine_type = "pyttsx3 (SAPI5)"
            logger.info("pyttsx3 SAPI5 voice engine successfully initialized.")
        except Exception as exc:
            logger.info("pyttsx3 not loaded (%s). Using native Windows 10/11 WinRT voice synthesizer.", exc)
            engine = None
            self.engine_type = "Windows WinRT Native"
        finally:
            self._is_ready.set()

        while self._running:
            try:
                item = self._queue.get(timeout=0.2)
            except queue.Empty:
                continue

            if item is None:
                break

            text, done_event = item
            if not text:
                if done_event:
                    done_event.set()
                self._queue.task_done()
                continue

            try:
                if engine is not None:
                    engine.say(text)
                    engine.runAndWait()
                else:
                    # Native Windows modern WinRT voice playback
                    spoken = _play_speech_winrt(text)
                    if not spoken:
                        print(f"[OmniDesk Voice]: {text}")
            except Exception as run_err:
                logger.debug("TTS playback exception: %s. Using console output.", run_err)
                print(f"[OmniDesk Voice]: {text}")
            finally:
                if done_event:
                    done_event.set()
                self._queue.task_done()

        if engine is not None:
            try:
                engine.stop()
            except Exception:
                pass

        try:
            import pythoncom
            pythoncom.CoUninitialize()
        except (ImportError, Exception):
            pass

    def say(self, text: str, wait: bool = False) -> None:
        """Enqueues text for spoken feedback synchronously."""
        if not text:
            return
        done_event = threading.Event() if wait else None
        self._queue.put((text, done_event))
        if wait and done_event:
            done_event.wait(timeout=15.0)

    async def speak(self, text: str) -> None:
        """Asynchronously awaits completion of spoken feedback."""
        if not text:
            return
        done_event = threading.Event()
        self._queue.put((text, done_event))
        loop = asyncio.get_running_loop()
        await loop.run_in_executor(None, done_event.wait, 20.0)

    def stop(self) -> None:
        """Gracefully terminates background TTS worker."""
        if self._running:
            self._running = False
            self._queue.put(None)
            if self._thread and self._thread.is_alive():
                self._thread.join(timeout=1.0)
            logger.info("Speaker engine terminated.")
