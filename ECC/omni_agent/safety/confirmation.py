"""Confirmation engine for potentially destructive or high-impact actions.

Intercepts requests like file overwrite, deletion, or batch moves,
prompting the user via voice and/or terminal before proceeding.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Optional

logger = logging.getLogger("OmniDesk.Safety")


async def request_confirmation(
    action_desc: str,
    target_name: str,
    speaker: Optional[object] = None,
    timeout_sec: float = 10.0
) -> bool:
    """Prompts the user to confirm a critical or destructive action.

    Args:
        action_desc: Human-readable description of the action (e.g. "overwrite file", "delete folder").
        target_name: Target item name or path.
        speaker: Optional Speaker instance to announce the question via TTS.
        timeout_sec: Maximum time to wait for a terminal confirmation response.

    Returns:
        True if the user confirmed, False otherwise.
    """
    prompt_message = f"Warning: {action_desc} on '{target_name}'. Do you want to proceed?"
    logger.warning("SAFETY CONFIRMATION TRIGGERED: %s", prompt_message)

    # Voice prompt if speaker is available
    if speaker and hasattr(speaker, "speak"):
        try:
            await speaker.speak(f"Confirmation required. Do you want to {action_desc}?")
        except Exception as exc:
            logger.debug("Failed voice prompt for confirmation: %s", exc)

    print(f"\n[SAFETY GUARD] {prompt_message}")
    print("[SAFETY GUARD] Type 'yes' / 'y' to confirm, or press Enter / 'no' to abort: ", end="", flush=True)

    # Run terminal input check asynchronously with timeout
    loop = asyncio.get_running_loop()
    try:
        # Non-blocking read from stdin using run_in_executor
        user_input = await asyncio.wait_for(
            loop.run_in_executor(None, input),
            timeout=timeout_sec
        )
        normalized = user_input.strip().lower()
        if normalized in ("yes", "y", "confirm", "proceed", "sure"):
            logger.info("Action confirmed by user.")
            if speaker and hasattr(speaker, "speak"):
                await speaker.speak("Proceeding.")
            return True
        else:
            logger.info("Action cancelled by user response '%s'.", normalized)
            if speaker and hasattr(speaker, "speak"):
                await speaker.speak("Operation cancelled.")
            return False

    except asyncio.TimeoutError:
        logger.warning("Confirmation timed out after %s seconds. Aborting for safety.", timeout_sec)
        if speaker and hasattr(speaker, "speak"):
            await speaker.speak("Confirmation timed out. Operation cancelled.")
        return False
    except Exception as exc:
        logger.error("Error during confirmation prompt: %s. Defaulting to safe abort.", exc)
        return False

