"""Runtime path helpers for source and frozen builds."""

from __future__ import annotations

from pathlib import Path
import os
import sys


APP_DIR_NAME = "masscan-windows-gui"


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def install_root() -> Path:
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def resource_root() -> Path:
    if is_frozen():
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            return Path(meipass).resolve()
    return install_root()


def user_data_root() -> Path:
    if is_frozen():
        local_app_data = os.environ.get("LOCALAPPDATA")
        if local_app_data:
            path = Path(local_app_data) / APP_DIR_NAME
            path.mkdir(parents=True, exist_ok=True)
            return path
    return install_root()


def runs_root() -> Path:
    path = user_data_root() / "runs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def profiles_root() -> Path:
    path = user_data_root() / "profiles"
    path.mkdir(parents=True, exist_ok=True)
    return path


def logs_root() -> Path:
    path = user_data_root() / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def app_root() -> Path:
    return install_root()
