"""Skills and operational automations for OmniDesk.
"""
from omni_agent.skills.system_ops import capture_screenshot, system_control
from omni_agent.skills.file_ops import create_folder, move_file, rename_file, explore_directory
from omni_agent.skills.app_launcher import launch_app
from omni_agent.skills.web_media import play_youtube, control_media
from omni_agent.skills.messaging import send_whatsapp_message

__all__ = [
    "capture_screenshot",
    "system_control",
    "create_folder",
    "move_file",
    "rename_file",
    "explore_directory",
    "launch_app",
    "play_youtube",
    "control_media",
    "send_whatsapp_message",
]

