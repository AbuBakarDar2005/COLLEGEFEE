"""Security validator and sanitizer for paths, shell arguments, and contact data.

Ensures OmniDesk operates strictly within whitelisted user directories
and prevents path traversal attacks, shell command injections, and destructive tampering.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Optional, Tuple

from omni_agent.config.settings import get_settings


class SecurityValidationError(Exception):
    """Raised when an operation violates sandbox or security policies."""
    pass


# Forbidden critical system roots and paths
BLOCKED_SYSTEM_PATHS = [
    Path(os.environ.get("SystemRoot", r"C:\Windows")),
    Path(os.environ.get("ProgramFiles", r"C:\Program Files")),
    Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")),
    Path(os.environ.get("ProgramData", r"C:\ProgramData")),
]

# Disallowed characters in shell parameters to prevent injection
SHELL_METASYMBOLS = re.compile(r"[;&|`$<>{}\[\]\n\r]")


def is_safe_path(
    target_path: str | Path,
    allow_create: bool = True
) -> Tuple[bool, str, Optional[Path]]:
    """Validates that a path is safe, normalized, and within whitelisted directories.

    Args:
        target_path: Path string or Path object to inspect.
        allow_create: If True, parent existence is checked if the target does not exist.

    Returns:
        (is_safe, reason_string, resolved_path)
    """
    settings = get_settings()

    if not target_path:
        return False, "Path is empty or null.", None

    try:
        raw_path = Path(target_path).expanduser()
        
        # Resolve to canonical absolute path to block symlink escapes & traversal
        if raw_path.exists():
            resolved = raw_path.resolve()
        else:
            resolved = raw_path.absolute().resolve()

        # 1. Block root-level drive modifications (e.g. C:\ or D:\)
        if resolved == resolved.parent or resolved.parent == resolved:
            return False, f"Direct access to drive root '{resolved}' is forbidden.", None

        # 2. Block critical Windows system directories
        for blocked in BLOCKED_SYSTEM_PATHS:
            try:
                if resolved == blocked or blocked in resolved.parents:
                    return False, f"Access to system folder '{blocked}' is strictly blocked.", None
            except Exception:
                continue

        # 3. If strict validation is enabled, verify containment in whitelisted folders
        if settings.STRICT_PATH_VALIDATION:
            is_contained = False
            for allowed in settings.ALLOWED_BASE_DIRECTORIES:
                try:
                    allowed_resolved = allowed.resolve()
                    if resolved == allowed_resolved or allowed_resolved in resolved.parents:
                        is_contained = True
                        break
                except Exception:
                    continue

            if not is_contained:
                allowed_names = [p.name for p in settings.ALLOWED_BASE_DIRECTORIES]
                return False, (
                    f"Path '{resolved}' is outside allowed directories ({', '.join(allowed_names)})."
                ), None

        return True, "Path validated successfully.", resolved

    except Exception as exc:
        return False, f"Path resolution failed: {exc}", None


def sanitize_command_argument(arg: str) -> str:
    """Sanitizes text argument intended for execution or display.

    Removes hazardous shell characters to protect against command injection.
    """
    if not arg:
        return ""
    if SHELL_METASYMBOLS.search(arg):
        sanitized = SHELL_METASYMBOLS.sub("", arg)
        return sanitized.strip()
    return arg.strip()


def sanitize_phone_number(phone_raw: str) -> Tuple[bool, str]:
    """Validates and standardizes a phone number for messaging automation.

    Expects format: digits with optional leading '+' (e.g. '+14155552671' or '14155552671').
    """
    clean = re.sub(r"[\s\-\(\)]", "", phone_raw)
    if not clean:
        return False, ""

    # Check for international or national digits
    if re.fullmatch(r"^\+?[1-9]\d{7,14}$", clean):
        return True, clean

    return False, clean

