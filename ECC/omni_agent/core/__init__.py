"""Core audio, recognition, speech, and intent engines for OmniDesk.
"""
from omni_agent.core.speaker import Speaker
from omni_agent.core.transcriber import WhisperTranscriber
from omni_agent.core.brain import IntentRouter, CommandIntent
from omni_agent.core.listener import AudioListener

__all__ = [
    "Speaker",
    "WhisperTranscriber",
    "IntentRouter",
    "CommandIntent",
    "AudioListener",
]

