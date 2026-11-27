"""Intent Parser and Router using local Ollama LLM and strict Pydantic JSON schema.

Translates natural language voice transcripts into structured, executable function calls:
- screenshot
- file_create
- file_move
- open_app
- youtube_play
- send_whatsapp
- system_control
- unknown
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any, Dict, Literal, Optional

try:
    from pydantic import BaseModel, Field
except ImportError:
    # Lightweight fallback shim when pydantic is not yet installed in environment
    from dataclasses import dataclass, field as Field, asdict

    class BaseModel:
        def __init__(self, **kwargs):
            for k, v in kwargs.items():
                setattr(self, k, v)

        @classmethod
        def model_validate(cls, data: Dict[str, Any]):
            params = data.get("parameters", {})
            if isinstance(params, dict):
                params_obj = IntentParameters(**params)
            else:
                params_obj = params
            return cls(
                action=data.get("action", "unknown"),
                target=data.get("target", ""),
                parameters=params_obj,
                raw_transcript=data.get("raw_transcript", ""),
                confidence=float(data.get("confidence", 1.0)),
            )

        def model_dump(self) -> Dict[str, Any]:
            res = {}
            for k, v in self.__dict__.items():
                if hasattr(v, "model_dump"):
                    res[k] = v.model_dump()
                else:
                    res[k] = v
            return res

        def model_dump_json(self) -> str:
            return json.dumps(self.model_dump())

from omni_agent.config.settings import get_settings

logger = logging.getLogger("OmniDesk.Brain")

ActionType = Literal[
    "screenshot",
    "file_create",
    "file_move",
    "file_rename",
    "open_app",
    "youtube_play",
    "send_whatsapp",
    "system_control",
    "unknown",
]


class IntentParameters(BaseModel):
    """Schema for action parameters parsed from user intent."""
    destination: Optional[str] = ""
    message: Optional[str] = ""
    recipient: Optional[str] = ""
    query: Optional[str] = ""


class CommandIntent(BaseModel):
    """Strict JSON schema required by OmniDesk functional specifications."""
    action: ActionType
    target: str = ""
    parameters: IntentParameters = Field(default_factory=IntentParameters)
    raw_transcript: str = ""
    confidence: float = 1.0


SYSTEM_PROMPT = """You are the local JSON intent parser for OmniDesk Windows Voice Assistant.
Analyze the user's spoken command and map it to an exact JSON action schema.

Allowed actions:
- "screenshot": capture the screen (target: "fullscreen")
- "file_create": create folder or file (target: folder/file name, parameters.destination: optional parent dir)
- "file_move": move file to destination (target: source file, parameters.destination: destination folder)
- "open_app": launch desktop application (target: app name e.g. "antigravity", "word", "photos", "explorer", "notepad")
- "youtube_play": search and play on YouTube (parameters.query: song/video title or artist)
- "send_whatsapp": dispatch WhatsApp message (parameters.recipient: contact name or phone, parameters.message: message body)
- "system_control": volume/media/lock control (target: "volume_up" | "volume_down" | "mute" | "lock_screen" | "play_pause" | "next_track")
- "unknown": unrecognized request

Return ONLY valid JSON with this exact structure:
{
  "action": "screenshot | file_create | file_move | open_app | youtube_play | send_whatsapp | system_control | unknown",
  "target": "string",
  "parameters": {
    "destination": "string",
    "message": "string",
    "recipient": "string",
    "query": "string"
  }
}
"""


class IntentRouter:
    """Parses spoken natural language commands using Ollama with strict JSON enforcement."""

    def __init__(self) -> None:
        self.settings = get_settings()

    async def parse_intent(self, transcript: str) -> CommandIntent:
        """Processes voice transcript through Ollama or fallback heuristic engine."""
        clean_text = transcript.strip()
        if not clean_text:
            return CommandIntent(action="unknown", raw_transcript=transcript)

        logger.info("Parsing intent for transcript: '%s'", clean_text)

        # 1. Try local Ollama inference
        try:
            intent = await self._call_ollama(clean_text)
            if intent and intent.action != "unknown":
                intent.raw_transcript = clean_text
                return intent
        except Exception as exc:
            logger.warning("Ollama LLM call failed or timed out (%s). Falling back to rule parser.", exc)

        # 2. Resilient Rule-Based Parser Fallback
        fallback_intent = self._fallback_rule_parser(clean_text)
        fallback_intent.raw_transcript = clean_text
        return fallback_intent

    async def _call_ollama(self, transcript: str) -> Optional[CommandIntent]:
        """Calls local Ollama API with format='json' using AsyncClient or requests."""
        import httpx

        url = f"{self.settings.OLLAMA_BASE_URL.rstrip('/')}/api/generate"
        payload = {
            "model": self.settings.OLLAMA_MODEL,
            "system": SYSTEM_PROMPT,
            "prompt": f"User Command: \"{transcript}\"\nJSON Output:",
            "stream": False,
            "format": "json",
            "options": {
                "temperature": 0.0,
                "top_p": 0.1,
            },
        }

        async with httpx.AsyncClient(timeout=self.settings.OLLAMA_TIMEOUT_SEC) as client:
            response = await client.post(url, json=payload)
            if response.status_code != 200:
                logger.error("Ollama HTTP %s: %s", response.status_code, response.text)
                return None

            data = response.json()
            raw_response = data.get("response", "{}")
            logger.debug("Ollama Raw Response: %s", raw_response)

            # Parse JSON and validate against Pydantic model
            parsed_dict = json.loads(raw_response)
            return CommandIntent.model_validate(parsed_dict)

    def _fallback_rule_parser(self, text: str) -> CommandIntent:
        """Deterministic regex and keyword parser ensuring zero-failure operation."""
        lower = text.lower()

        # Screenshot
        if any(w in lower for w in ["screenshot", "screen capture", "capture screen", "snapshot"]):
            return CommandIntent(
                action="screenshot",
                target="fullscreen",
                parameters=IntentParameters(),
                confidence=0.95,
            )

        # System / Media / Volume / Lock
        if "lock screen" in lower or "lock the screen" in lower or "lock workstation" in lower:
            return CommandIntent(
                action="system_control",
                target="lock_screen",
                parameters=IntentParameters(),
                confidence=0.99,
            )
        if "volume up" in lower or "increase volume" in lower or "louder" in lower:
            return CommandIntent(
                action="system_control",
                target="volume_up",
                parameters=IntentParameters(),
                confidence=0.95,
            )
        if "volume down" in lower or "decrease volume" in lower or "quieter" in lower:
            return CommandIntent(
                action="system_control",
                target="volume_down",
                parameters=IntentParameters(),
                confidence=0.95,
            )
        if "mute" in lower or "unmute" in lower:
            return CommandIntent(
                action="system_control",
                target="mute",
                parameters=IntentParameters(),
                confidence=0.95,
            )
        if any(w in lower for w in ["pause music", "pause video", "resume music", "play pause"]):
            return CommandIntent(
                action="system_control",
                target="play_pause",
                parameters=IntentParameters(),
                confidence=0.95,
            )
        if "next song" in lower or "next track" in lower or "skip song" in lower:
            return CommandIntent(
                action="system_control",
                target="next_track",
                parameters=IntentParameters(),
                confidence=0.95,
            )

        # YouTube playback: "play [query] on youtube" or "open youtube and play [query]"
        yt_match = re.search(r"(?:open\s+youtube\s+and\s+)?play\s+(.+?)(?:\s+on\s+youtube)?$", lower)
        if yt_match or "youtube" in lower:
            query = yt_match.group(1).strip() if yt_match else lower.replace("youtube", "").replace("open", "").replace("play", "").strip()
            return CommandIntent(
                action="youtube_play",
                target="youtube",
                parameters=IntentParameters(query=query),
                confidence=0.9,
            )

        # WhatsApp: "send whatsapp message to [contact] saying [message]"
        wa_match = re.search(
            r"send\s+(?:a\s+)?whatsapp(?:\s+message)?\s+to\s+(.+?)\s+saying\s+(.+)$",
            lower
        )
        if wa_match:
            recipient = wa_match.group(1).strip()
            message = wa_match.group(2).strip()
            return CommandIntent(
                action="send_whatsapp",
                target=recipient,
                parameters=IntentParameters(recipient=recipient, message=message),
                confidence=0.95,
            )

        # File Move: "move [file] to [destination]"
        move_match = re.search(r"move\s+(?:file\s+)?(.+?)\s+(?:in)?to\s+(.+)$", lower)
        if move_match:
            source = move_match.group(1).strip()
            dest = move_match.group(2).strip()
            return CommandIntent(
                action="file_move",
                target=source,
                parameters=IntentParameters(destination=dest),
                confidence=0.9,
            )

        # File/Folder Create: "make a folder named X" or "create folder X"
        folder_match = re.search(r"(?:make|create)\s+(?:a\s+)?(?:folder|directory)\s+(?:named\s+|called\s+)?([^\s]+)", lower)
        if folder_match:
            folder_name = folder_match.group(1).strip()
            return CommandIntent(
                action="file_create",
                target=folder_name,
                parameters=IntentParameters(destination="Desktop"),
                confidence=0.9,
            )

        # App Launcher: "open [app]" or "launch [app]"
        launch_match = re.search(r"(?:open|launch|start)\s+(.+)$", lower)
        if launch_match:
            app_target = launch_match.group(1).strip()
            return CommandIntent(
                action="open_app",
                target=app_target,
                parameters=IntentParameters(),
                confidence=0.85,
            )

        return CommandIntent(action="unknown", raw_transcript=text, confidence=0.0)
