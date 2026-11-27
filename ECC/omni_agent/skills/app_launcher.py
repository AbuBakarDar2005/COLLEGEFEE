"""Desktop Application Launcher for Windows 10/11.

Launches Antigravity IDE, Microsoft Word, Windows Photos/Gallery, File Explorer,
and other registered local software via os.startfile and subprocess.Popen.
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
from typing import Any, Dict, Optional

from omni_agent.config.app_registry import AppEntry, resolve_app

logger = logging.getLogger("OmniDesk.Skills.AppLauncher")


def launch_app(target_app_name: str, argument: Optional[str] = None) -> Dict[str, Any]:
    """Resolves and launches a desktop application or protocol handler on Windows.

    Args:
        target_app_name: Alias or name of application (e.g. "antigravity", "word", "photos", "explorer").
        argument: Optional argument or file path to open in the app.

    Returns:
        Structured result dictionary.
    """
    clean_target = target_app_name.strip()
    if not clean_target:
        return {"success": False, "message": "No application name provided."}

    entry = resolve_app(clean_target)

    # 1. Registered Entry Launch
    if entry:
        return _execute_app_entry(entry, argument)

    # 2. Dynamic Fallback: Check if target exists on system PATH or as executable
    which_path = shutil.which(clean_target)
    if which_path:
        try:
            cmd = [which_path]
            if argument:
                cmd.append(argument)
            subprocess.Popen(cmd, creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP)
            logger.info("Launched executable from PATH: %s", which_path)
            return {
                "success": True,
                "app_name": clean_target,
                "target": which_path,
                "message": f"Launched '{clean_target}'",
            }
        except Exception as exc:
            logger.error("Failed launching from PATH: %s", exc)

    # 3. Direct os.startfile fallback for system protocols (e.g. ms-photos:, calc:)
    try:
        os.startfile(clean_target)
        logger.info("Executed startfile for target '%s'", clean_target)
        return {
            "success": True,
            "app_name": clean_target,
            "target": clean_target,
            "message": f"Opened '{clean_target}'",
        }
    except Exception as exc:
        logger.error("All launch strategies failed for '%s': %s", clean_target, exc)
        return {
            "success": False,
            "message": f"Could not launch application '{clean_target}'. Ensure it is installed.",
        }


def _execute_app_entry(entry: AppEntry, argument: Optional[str] = None) -> Dict[str, Any]:
    """Handles execution based on entry launch_type."""
    try:
        if entry.launch_type == "uri":
            # Protocol URI (e.g. ms-photos:, ms-settings:, spotify:)
            target_uri = f"{entry.target}{argument}" if argument else entry.target
            os.startfile(target_uri)
            logger.info("Launched URI protocol: %s", target_uri)
            return {
                "success": True,
                "app_name": entry.name,
                "target": entry.target,
                "message": f"Opened {entry.name}",
            }

        elif entry.launch_type == "executable":
            # Special check for File Explorer
            if entry.target.lower() == "explorer.exe":
                cmd = ["explorer.exe"]
                if argument:
                    cmd.append(argument)
                subprocess.Popen(
                    cmd,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    close_fds=True,
                )
                return {
                    "success": True,
                    "app_name": entry.name,
                    "target": entry.target,
                    "message": f"Opened {entry.name}",
                }

            # If absolute path, verify existence
            if "\\" in entry.target or "/" in entry.target:
                if not os.path.exists(entry.target):
                    fallback = shutil.which(os.path.basename(entry.target))
                    if fallback:
                        entry.target = fallback
                    else:
                        return {
                            "success": False,
                            "message": f"{entry.name} executable not found at '{entry.target}'.",
                        }

            # Try os.startfile first for Windows App Paths registration (e.g. winword.exe, calc.exe)
            try:
                os.startfile(entry.target)
                logger.info("Launched %s via os.startfile: %s", entry.name, entry.target)
                return {
                    "success": True,
                    "app_name": entry.name,
                    "target": entry.target,
                    "message": f"Launched {entry.name}",
                }
            except Exception as start_err:
                logger.debug("os.startfile failed for %s (%s). Attempting subprocess fallback.", entry.name, start_err)

            # Subprocess fallback with detached flags
            cmd = [entry.target]
            if argument:
                cmd.append(argument)

            flags = 0
            if hasattr(subprocess, "DETACHED_PROCESS"):
                flags |= subprocess.DETACHED_PROCESS
            if hasattr(subprocess, "CREATE_NEW_PROCESS_GROUP"):
                flags |= subprocess.CREATE_NEW_PROCESS_GROUP

            subprocess.Popen(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                close_fds=True,
                creationflags=flags,
                shell=False
            )
            logger.info("Launched application '%s' with target '%s'", entry.name, entry.target)
            return {
                "success": True,
                "app_name": entry.name,
                "target": entry.target,
                "message": f"Launched {entry.name}",
            }

        elif entry.launch_type == "shell":
            cmd = f"{entry.target} {argument or ''}".strip()
            subprocess.Popen(cmd, shell=True)
            return {
                "success": True,
                "app_name": entry.name,
                "target": entry.target,
                "message": f"Started {entry.name}",
            }

    except Exception as exc:
        logger.error("Failed executing %s: %s", entry.name, exc)
        return {
            "success": False,
            "message": f"Failed to start {entry.name}: {exc}",
        }

    return {"success": False, "message": f"Unsupported launch type for {entry.name}"}

