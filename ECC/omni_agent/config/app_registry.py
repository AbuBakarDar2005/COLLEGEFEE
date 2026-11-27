"""Application registry and alias resolver for Windows desktop programs.

Maps spoken natural language names (e.g. "Antigravity", "Word", "Photos", "Explorer")
to Windows executable paths, system protocols (URIs), or shell commands.
"""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple


@dataclass
class AppEntry:
    name: str
    target: str
    launch_type: str  # "executable", "uri", "shell"
    aliases: List[str]
    description: str


def _detect_antigravity_path() -> str:
    """Dynamically locates Antigravity IDE executable on Windows."""
    # Check PATH first
    which_agy = shutil.which("antigravity") or shutil.which("agy")
    if which_agy:
        return which_agy

    # Check common Windows installation paths
    local_app_data = os.environ.get("LOCALAPPDATA", "")
    program_files = os.environ.get("ProgramFiles", "")
    program_files_x86 = os.environ.get("ProgramFiles(x86)", "")

    candidates = [
        Path(local_app_data) / "Programs" / "Antigravity" / "Antigravity.exe",
        Path(local_app_data) / "Antigravity" / "Antigravity.exe",
        Path(program_files) / "Antigravity" / "Antigravity.exe",
        Path(program_files_x86) / "Antigravity" / "Antigravity.exe",
        Path.home() / ".antigravity" / "bin" / "antigravity.exe",
    ]

    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)

    # Fallback to general command invocation
    return "agy"


# Master Registry of Windows Applications
APP_REGISTRY: Dict[str, AppEntry] = {
    "antigravity": AppEntry(
        name="Antigravity IDE",
        target=_detect_antigravity_path(),
        launch_type="executable",
        aliases=["antigravity", "antigravity ide", "agy", "anti gravity", "gravity ide"],
        description="Google Antigravity AI Development Environment",
    ),
    "word": AppEntry(
        name="Microsoft Word",
        target="winword.exe",
        launch_type="executable",
        aliases=["word", "ms word", "microsoft word", "doc", "winword"],
        description="Microsoft Word Document Processor",
    ),
    "excel": AppEntry(
        name="Microsoft Excel",
        target="excel.exe",
        launch_type="executable",
        aliases=["excel", "ms excel", "microsoft excel", "spreadsheet"],
        description="Microsoft Excel Spreadsheet",
    ),
    "powerpoint": AppEntry(
        name="Microsoft PowerPoint",
        target="powerpnt.exe",
        launch_type="executable",
        aliases=["powerpoint", "ppt", "power point", "slides"],
        description="Microsoft PowerPoint Presentations",
    ),
    "photos": AppEntry(
        name="Windows Photos",
        target="ms-photos:",
        launch_type="uri",
        aliases=["photos", "gallery", "photo viewer", "pictures", "image viewer"],
        description="Windows Modern Photos & Gallery Application",
    ),
    "explorer": AppEntry(
        name="File Explorer",
        target="explorer.exe",
        launch_type="executable",
        aliases=["explorer", "file explorer", "files", "my files", "my computer", "this pc", "folder"],
        description="Windows File Explorer",
    ),
    "notepad": AppEntry(
        name="Notepad",
        target="notepad.exe",
        launch_type="executable",
        aliases=["notepad", "text editor", "note pad", "notes"],
        description="Windows Text Notepad",
    ),
    "calculator": AppEntry(
        name="Calculator",
        target="calc.exe",
        launch_type="executable",
        aliases=["calculator", "calc", "math"],
        description="Windows System Calculator",
    ),
    "terminal": AppEntry(
        name="Windows Terminal",
        target="wt.exe",
        launch_type="executable",
        aliases=["terminal", "cmd", "command prompt", "powershell", "console", "wt"],
        description="Windows Terminal / Command Shell",
    ),
    "chrome": AppEntry(
        name="Google Chrome",
        target="chrome.exe",
        launch_type="executable",
        aliases=["chrome", "google chrome", "browser"],
        description="Google Chrome Web Browser",
    ),
    "edge": AppEntry(
        name="Microsoft Edge",
        target="msedge.exe",
        launch_type="executable",
        aliases=["edge", "ms edge", "microsoft edge"],
        description="Microsoft Edge Web Browser",
    ),
    "settings": AppEntry(
        name="Windows Settings",
        target="ms-settings:",
        launch_type="uri",
        aliases=["settings", "control panel", "system settings", "windows settings"],
        description="Windows System Settings",
    ),
    "taskmgr": AppEntry(
        name="Task Manager",
        target="taskmgr.exe",
        launch_type="executable",
        aliases=["task manager", "taskmgr", "processes", "task monitor"],
        description="Windows Task Manager",
    ),
    "paint": AppEntry(
        name="Paint",
        target="mspaint.exe",
        launch_type="executable",
        aliases=["paint", "mspaint", "draw", "drawing"],
        description="Microsoft Paint",
    ),
    "spotify": AppEntry(
        name="Spotify",
        target="spotify:",
        launch_type="uri",
        aliases=["spotify", "music player", "music"],
        description="Spotify Music Streaming",
    ),
    "vscode": AppEntry(
        name="Visual Studio Code",
        target="code",
        launch_type="shell",
        aliases=["vscode", "vs code", "visual studio code", "code editor"],
        description="Visual Studio Code Editor",
    ),
}


def resolve_app(query: str) -> Optional[AppEntry]:
    """Finds the best matching application entry from a spoken query string.

    Performs case-insensitive exact matching, alias lookup, and keyword containment.
    """
    clean_query = query.strip().lower()
    if not clean_query:
        return None

    # 1. Exact match on registry keys
    if clean_query in APP_REGISTRY:
        return APP_REGISTRY[clean_query]

    # 2. Match against aliases
    for entry in APP_REGISTRY.values():
        for alias in entry.aliases:
            if clean_query == alias:
                return entry

    # 3. Substring containment: query in alias or alias in query
    for entry in APP_REGISTRY.values():
        for alias in entry.aliases:
            if alias in clean_query or clean_query in alias:
                return entry

    return None

