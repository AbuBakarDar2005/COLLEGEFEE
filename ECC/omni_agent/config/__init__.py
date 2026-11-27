"""Configuration package for OmniDesk voice assistant.
"""
from omni_agent.config.settings import Settings, get_settings
from omni_agent.config.app_registry import resolve_app, APP_REGISTRY

__all__ = ["Settings", "get_settings", "resolve_app", "APP_REGISTRY"]

