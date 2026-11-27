"""File system automation: folder creation, file moving/copying, and safe exploration.

All operations enforce strict sandbox directory whitelisting and safety validation.
"""

from __future__ import annotations

import logging
import os
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional

from omni_agent.config.settings import get_settings
from omni_agent.safety.validator import is_safe_path

logger = logging.getLogger("OmniDesk.Skills.FileOps")


def _resolve_user_base_directory(alias_or_name: Optional[str]) -> Path:
    """Maps friendly directory names (e.g. 'desktop', 'documents', 'downloads') to actual paths."""
    user_home = Path.home()
    if not alias_or_name:
        return user_home / "Desktop"

    clean = alias_or_name.strip().lower()
    mapping = {
        "desktop": user_home / "Desktop",
        "documents": user_home / "Documents",
        "doc": user_home / "Documents",
        "downloads": user_home / "Downloads",
        "download": user_home / "Downloads",
        "pictures": user_home / "Pictures",
        "music": user_home / "Music",
        "videos": user_home / "Videos",
    }
    return mapping.get(clean, Path(alias_or_name))


def _find_file_in_whitelisted_roots(filename: str) -> Optional[Path]:
    """Locates a file by name across whitelisted user locations if relative path given."""
    settings = get_settings()
    target_name = Path(filename).name

    # Check direct path first
    direct_path = Path(filename).expanduser()
    if direct_path.is_file():
        return direct_path

    # Search common folders
    for root in settings.ALLOWED_BASE_DIRECTORIES:
        candidate = root / target_name
        if candidate.is_file():
            return candidate

        # Search one level deep
        try:
            for sub in root.glob(f"*{target_name}*"):
                if sub.is_file():
                    return sub
        except Exception:
            continue

    return None


def create_folder(folder_name: str, parent_dir: Optional[str] = None) -> Dict[str, Any]:
    """Creates a new directory safely inside an allowed parent location.

    Args:
        folder_name: Name of the folder to create.
        parent_dir: Optional name of parent directory (e.g. 'Desktop', 'Documents').
    """
    if not folder_name:
        return {"success": False, "message": "Folder name cannot be empty"}

    base = _resolve_user_base_directory(parent_dir)
    target_folder = (base / folder_name).resolve()

    # Safety validation
    safe, reason, valid_path = is_safe_path(target_folder, allow_create=True)
    if not safe or valid_path is None:
        logger.warning("Folder creation blocked by safety policy: %s", reason)
        return {"success": False, "message": f"Security restriction: {reason}"}

    try:
        valid_path.mkdir(parents=True, exist_ok=True)
        logger.info("Created folder: %s", valid_path)
        return {
            "success": True,
            "path": str(valid_path),
            "folder_name": valid_path.name,
            "message": f"Folder '{valid_path.name}' created at {valid_path.parent.name}",
        }
    except Exception as exc:
        logger.error("Failed to create folder '%s': %s", valid_path, exc)
        return {"success": False, "message": f"Error creating folder: {exc}"}


def move_file(
    source_name_or_path: str,
    destination_dir_or_folder: str,
    copy_only: bool = False
) -> Dict[str, Any]:
    """Moves or copies a file into a target directory, creating the target if necessary.

    Satisfies: 'Make a folder named X and put file Y in it'.
    """
    if not source_name_or_path:
        return {"success": False, "message": "Source file name not specified"}
    if not destination_dir_or_folder:
        return {"success": False, "message": "Destination folder not specified"}

    # 1. Resolve source file
    source_path = _find_file_in_whitelisted_roots(source_name_or_path)
    if not source_path or not source_path.is_file():
        return {
            "success": False,
            "message": f"Could not find source file '{source_name_or_path}' in allowed directories."
        }

    # 2. Validate source path safety
    safe_src, src_reason, valid_src = is_safe_path(source_path)
    if not safe_src or valid_src is None:
        return {"success": False, "message": f"Source safety violation: {src_reason}"}

    # 3. Resolve destination directory
    dest_path = _resolve_user_base_directory(destination_dir_or_folder)
    if not dest_path.is_absolute():
        dest_path = (Path.home() / "Desktop" / destination_dir_or_folder).resolve()

    # Create destination directory if it does not exist
    safe_dst, dst_reason, valid_dst = is_safe_path(dest_path, allow_create=True)
    if not safe_dst or valid_dst is None:
        return {"success": False, "message": f"Destination safety violation: {dst_reason}"}

    try:
        valid_dst.mkdir(parents=True, exist_ok=True)
    except Exception as mkdir_err:
        return {"success": False, "message": f"Could not create destination folder: {mkdir_err}"}

    target_file = valid_dst / valid_src.name

    try:
        if copy_only:
            shutil.copy2(valid_src, target_file)
            action_verb = "copied"
        else:
            shutil.move(str(valid_src), str(target_file))
            action_verb = "moved"

        logger.info("Successfully %s '%s' -> '%s'", action_verb, valid_src, target_file)
        return {
            "success": True,
            "source": str(valid_src),
            "destination": str(target_file),
            "message": f"File '{valid_src.name}' successfully {action_verb} to '{valid_dst.name}'",
        }
    except Exception as move_err:
        logger.error("Error moving file: %s", move_err)
        return {"success": False, "message": f"Failed to move file: {move_err}"}


def rename_file(source_name_or_path: str, new_name: str) -> Dict[str, Any]:
    """Renames an existing file within allowed directories."""
    source_path = _find_file_in_whitelisted_roots(source_name_or_path)
    if not source_path or not source_path.is_file():
        return {"success": False, "message": f"Source file '{source_name_or_path}' not found."}

    safe_src, src_reason, valid_src = is_safe_path(source_path)
    if not safe_src or valid_src is None:
        return {"success": False, "message": f"Source safety violation: {src_reason}"}

    clean_new_name = Path(new_name).name
    target_path = valid_src.parent / clean_new_name

    safe_dst, dst_reason, valid_dst = is_safe_path(target_path, allow_create=True)
    if not safe_dst or valid_dst is None:
        return {"success": False, "message": f"Target safety violation: {dst_reason}"}

    try:
        valid_src.rename(valid_dst)
        return {
            "success": True,
            "old_name": valid_src.name,
            "new_name": valid_dst.name,
            "message": f"Renamed '{valid_src.name}' to '{valid_dst.name}'",
        }
    except Exception as exc:
        return {"success": False, "message": f"Rename failed: {exc}"}


def explore_directory(dir_name_or_path: Optional[str] = None) -> Dict[str, Any]:
    """Opens directory in Windows Explorer."""
    dest_path = _resolve_user_base_directory(dir_name_or_path)
    safe, reason, valid_path = is_safe_path(dest_path)
    if not safe or valid_path is None or not valid_path.is_dir():
        return {"success": False, "message": f"Cannot explore path: {reason}"}

    try:
        os.startfile(str(valid_path))
        return {"success": True, "path": str(valid_path), "message": f"Opened {valid_path.name} in Explorer"}
    except Exception as exc:
        return {"success": False, "message": f"Failed to open Explorer: {exc}"}

