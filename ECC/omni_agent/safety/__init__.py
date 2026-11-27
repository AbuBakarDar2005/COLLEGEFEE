"""Safety and validation package for OmniDesk.
"""
from omni_agent.safety.validator import (
    is_safe_path,
    sanitize_command_argument,
    sanitize_phone_number,
    SecurityValidationError,
)
from omni_agent.safety.confirmation import request_confirmation

__all__ = [
    "is_safe_path",
    "sanitize_command_argument",
    "sanitize_phone_number",
    "SecurityValidationError",
    "request_confirmation",
]

