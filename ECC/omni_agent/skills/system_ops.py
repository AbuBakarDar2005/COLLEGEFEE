"""System operations: Screenshot capture, native volume/media keys, and workstation locking.
"""

from __future__ import annotations

import ctypes
import datetime
import logging
from pathlib import Path
from typing import Any, Dict, Optional

from omni_agent.config.settings import get_settings

logger = logging.getLogger("OmniDesk.Skills.SystemOps")

# Windows Virtual Key Codes
VK_VOLUME_MUTE = 0xAD
VK_VOLUME_DOWN = 0xAE
VK_VOLUME_UP = 0xAF
VK_MEDIA_NEXT_TRACK = 0xB0
VK_MEDIA_PREV_TRACK = 0xB1
VK_MEDIA_STOP = 0xB2
VK_MEDIA_PLAY_PAUSE = 0xB3


def _send_virtual_key(vk_code: int) -> None:
    """Dispatches a hardware-level Windows virtual key press and release event."""
    try:
        import win32api
        import win32con
        win32api.keybd_event(vk_code, 0, 0, 0)
        win32api.keybd_event(vk_code, 0, win32con.KEYEVENTF_KEYUP, 0)
    except ImportError:
        # Fallback to ctypes user32 keybd_event
        user32 = ctypes.windll.user32
        user32.keybd_event(vk_code, 0, 0, 0)
        user32.keybd_event(vk_code, 0, 2, 0)  # 2 is KEYEVENTF_KEYUP


def capture_screenshot(custom_destination: Optional[Path] = None) -> Dict[str, Any]:
    """Captures full screen, auto-names with timestamp, saves to exports/screenshots, and plays chime."""
    settings = get_settings()
    dest_dir = custom_destination or settings.SCREENSHOTS_DIR
    dest_dir.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    filename = f"Screenshot_{timestamp}.png"
    filepath = dest_dir / filename

    try:
        import pyautogui

        screenshot = pyautogui.screenshot()
        screenshot.save(filepath)

        # Trigger Windows chime feedback
        try:
            import winsound
            winsound.MessageBeep(winsound.MB_ICONASTERISK)
        except Exception:
            pass

        logger.info("Screenshot successfully captured: %s", filepath)
        return {
            "success": True,
            "filepath": str(filepath),
            "filename": filename,
            "message": f"Screenshot captured and saved to {filename}",
        }
    except Exception as exc:
        logger.error("Screenshot capture failed: %s", exc)
        return {
            "success": False,
            "filepath": None,
            "message": f"Failed to capture screenshot: {exc}",
        }


def lock_workstation() -> Dict[str, Any]:
    """Locks the current Windows session hands-free."""
    try:
        ctypes.windll.user32.LockWorkStation()
        logger.info("Workstation locked successfully.")
        return {"success": True, "message": "Workstation locked"}
    except Exception as exc:
        logger.error("Lock workstation error: %s", exc)
        return {"success": False, "message": f"Could not lock screen: {exc}"}


def system_control(target: str) -> Dict[str, Any]:
    """Dispatches media, volume, or screen locking commands."""
    cmd = target.lower().strip()

    if cmd in ("screenshot", "fullscreen"):
        return capture_screenshot()

    if cmd in ("lock_screen", "lock", "lock_workstation"):
        return lock_workstation()

    if cmd in ("volume_up", "louder"):
        # Repeat twice for noticeable volume increment
        _send_virtual_key(VK_VOLUME_UP)
        _send_virtual_key(VK_VOLUME_UP)
        return {"success": True, "message": "Volume increased"}

    if cmd in ("volume_down", "quieter"):
        _send_virtual_key(VK_VOLUME_DOWN)
        _send_virtual_key(VK_VOLUME_DOWN)
        return {"success": True, "message": "Volume decreased"}

    if cmd in ("mute", "unmute"):
        _send_virtual_key(VK_VOLUME_MUTE)
        return {"success": True, "message": "Volume muted or unmuted"}

    if cmd in ("play_pause", "pause", "resume"):
        _send_virtual_key(VK_MEDIA_PLAY_PAUSE)
        return {"success": True, "message": "Media playback toggled"}

    if cmd in ("next_track", "skip", "next"):
        _send_virtual_key(VK_MEDIA_NEXT_TRACK)
        return {"success": True, "message": "Skipped to next track"}

    if cmd in ("prev_track", "previous"):
        _send_virtual_key(VK_MEDIA_PREV_TRACK)
        return {"success": True, "message": "Returned to previous track"}

    return {"success": False, "message": f"Unknown system control target: {target}"}

