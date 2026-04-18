"""First-run bootstrap helpers for the desktop app."""

from __future__ import annotations

from pathlib import Path
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import webbrowser
from typing import Any

from .backend import detect_bundled_masscan_executable
from .runtime import install_root, is_frozen, resource_root


APP_DIR_NAME = "masscan-windows-gui"
NPCAP_DOWNLOAD_URL = "https://npcap.com/#download"
SUPPRESS_PROMPTS_ENV = "MASSCAN_WINDOWS_SUPPRESS_PROMPTS"


def project_root() -> Path:
    return install_root()


def app_state_dir() -> Path:
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        path = Path(local_app_data) / APP_DIR_NAME
    else:
        path = project_root() / ".runtime"
    path.mkdir(parents=True, exist_ok=True)
    return path


def state_file() -> Path:
    return app_state_dir() / "bootstrap-state.json"


def load_state() -> dict[str, Any]:
    path = state_file()
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def save_state(state: dict[str, Any]) -> None:
    state_file().write_text(json.dumps(state, indent=2), encoding="utf-8")


def requirements_path() -> Path:
    return project_root() / "requirements.txt"


def requirements_hash() -> str:
    payload = requirements_path().read_bytes()
    return hashlib.sha256(payload).hexdigest()


def module_available(name: str) -> bool:
    return importlib.util.find_spec(name) is not None


def command_available(name: str) -> str | None:
    return shutil.which(name)


def native_message_box(title: str, text: str, *, icon: str = "info") -> None:
    if prompts_suppressed():
        print(f"{title}: {text}")
        return

    if os.name != "nt":
        print(f"{title}: {text}")
        return

    icon_map = {
        "info": 0x40,
        "warning": 0x30,
        "error": 0x10,
    }

    try:
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, text, title, icon_map.get(icon, 0x40))
    except Exception:
        print(f"{title}: {text}")


def prompts_suppressed() -> bool:
    return os.environ.get(SUPPRESS_PROMPTS_ENV, "").strip().lower() in {"1", "true", "yes", "on"}


def native_confirm_box(title: str, text: str, *, icon: str = "warning") -> bool:
    if prompts_suppressed():
        print(f"{title}: {text}")
        return False

    if os.name != "nt":
        print(f"{title}: {text}")
        return False

    icon_map = {
        "info": 0x40,
        "warning": 0x30,
        "error": 0x10,
    }

    try:
        import ctypes

        result = ctypes.windll.user32.MessageBoxW(
            None,
            text,
            title,
            icon_map.get(icon, 0x30) | 0x04,
        )
        return result == 6
    except Exception:
        print(f"{title}: {text}")
        return False


def open_external_url(url: str) -> bool:
    try:
        if os.name == "nt" and hasattr(os, "startfile"):
            os.startfile(url)  # type: ignore[attr-defined]
            return True
        return bool(webbrowser.open(url, new=2))
    except Exception:
        return False


def packet_runtime_prompt_text(*, packaged_app: bool) -> str:
    runtime_label = "This packaged build" if packaged_app else "This source build"
    return (
        f"{runtime_label} is ready, but Windows packet capture is still missing.\n\n"
        "Real Masscan scans require Npcap or another WinPcap-compatible packet driver.\n"
        "Masscan Windows GUI cannot install the free Npcap edition automatically, "
        "so it will guide you to the official Npcap download page instead.\n\n"
        "You can keep using the GUI without Npcap, but real scans will not work until it is installed.\n\n"
        "Open the official Npcap download page now?"
    )


def guide_packet_runtime_install(state: dict[str, Any], *, packaged_app: bool) -> None:
    state["packet_runtime_available"] = False
    state["packet_runtime_prompt_count"] = int(state.get("packet_runtime_prompt_count", 0)) + 1

    if not native_confirm_box("Masscan Windows GUI", packet_runtime_prompt_text(packaged_app=packaged_app), icon="warning"):
        save_state(state)
        return

    opened = open_external_url(NPCAP_DOWNLOAD_URL)
    state["packet_runtime_download_url"] = NPCAP_DOWNLOAD_URL
    state["packet_runtime_download_opened"] = opened
    save_state(state)

    if not opened:
        native_message_box(
            "Masscan Windows GUI",
            "The browser could not be opened automatically.\n\n"
            f"Please visit {NPCAP_DOWNLOAD_URL} to download and install Npcap.",
            icon="warning",
        )


def run_checked(args: list[str], *, cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args,
        cwd=str(cwd),
        check=True,
        text=True,
        capture_output=True,
    )


def ensure_pip() -> None:
    if module_available("pip"):
        return
    run_checked([sys.executable, "-m", "ensurepip", "--upgrade"], cwd=project_root())


def ensure_requirements(state: dict[str, Any]) -> bool:
    target_hash = requirements_hash()
    current_hash = state.get("requirements_hash")

    if current_hash == target_hash and module_available("PySide6"):
        return False

    ensure_pip()
    run_checked([sys.executable, "-m", "pip", "install", "-r", str(requirements_path())], cwd=project_root())
    state["requirements_hash"] = target_hash
    return True


def masscan_binary_path() -> Path:
    detected = detect_bundled_masscan_executable(project_root())
    if detected:
        return detected

    if is_frozen():
        return resource_root() / "masscan.exe"

    return project_root() / "upstream-reference" / "bin" / "masscan.exe"


def ensure_backend(state: dict[str, Any]) -> bool:
    binary = masscan_binary_path()
    if binary.exists():
        state["masscan_binary"] = str(binary)
        return False

    make_cmd = command_available("mingw32-make") or command_available("make")
    if not make_cmd:
        raise RuntimeError(
            "The bundled Masscan backend is missing and no supported build tool was found. "
            "Install MinGW make or ship upstream-reference/bin/masscan.exe with the app."
        )

    run_checked([make_cmd], cwd=project_root() / "upstream-reference")

    if not binary.exists():
        raise RuntimeError("Masscan build finished without producing upstream-reference/bin/masscan.exe.")

    state["masscan_binary"] = str(binary)
    return True


def verify_backend(state: dict[str, Any]) -> None:
    binary = masscan_binary_path()
    if not binary.exists():
        raise RuntimeError("Masscan backend verification failed because the executable is missing.")

    completed = run_checked([str(binary), "--selftest"], cwd=binary.parent)
    state["masscan_selftest_ok"] = completed.returncode == 0


def packet_runtime_available() -> bool:
    if os.name != "nt":
        return True

    try:
        import ctypes

        ctypes.WinDLL("Packet.dll")
        return True
    except OSError:
        return False


def ensure_runtime() -> dict[str, Any]:
    state = load_state()
    first_run = not bool(state)
    changed = False
    installed_requirements = False
    built_backend = False

    if is_frozen():
        binary = masscan_binary_path()
        if not binary.exists():
            message = (
                "The bundled Masscan backend was not found next to the installed application.\n\n"
                "Please reinstall the application."
            )
            native_message_box("Masscan Windows GUI Setup Failed", message, icon="error")
            raise RuntimeError(message)

        if first_run or not state.get("masscan_selftest_ok"):
            verify_backend(state)

        state["bootstrap_complete"] = True
        state["masscan_binary"] = str(binary)
        state["packet_runtime_available"] = packet_runtime_available()
        state["frozen_runtime_initialized"] = True
        save_state(state)

        if not state.get("packet_runtime_available"):
            guide_packet_runtime_install(state, packaged_app=True)

        return {
            "first_run": first_run,
            "installed_requirements": False,
            "built_backend": False,
            "masscan_binary": str(binary),
        }

    if first_run:
        native_message_box(
            "Masscan Windows GUI",
            "First-run setup is starting. The app will install Python requirements and prepare the bundled Masscan backend automatically.",
            icon="info",
        )

    try:
        installed_requirements = ensure_requirements(state)
        built_backend = ensure_backend(state)

        if built_backend or not state.get("masscan_selftest_ok"):
            verify_backend(state)

        changed = installed_requirements or built_backend or first_run
        state["bootstrap_complete"] = True
        state["python_executable"] = sys.executable
        state["packet_runtime_available"] = packet_runtime_available()
        if changed:
            save_state(state)

    except subprocess.CalledProcessError as exc:
        stdout = (exc.stdout or "").strip()
        stderr = (exc.stderr or "").strip()
        details = "\n\n".join(part for part in [stdout, stderr] if part)
        message = f"Automatic setup failed while running:\n{' '.join(exc.cmd)}"
        if details:
            message = f"{message}\n\n{details}"
        native_message_box("Masscan Windows GUI Setup Failed", message, icon="error")
        raise
    except Exception as exc:
        native_message_box("Masscan Windows GUI Setup Failed", str(exc), icon="error")
        raise

    if not state.get("packet_runtime_available"):
        guide_packet_runtime_install(state, packaged_app=False)

    return {
        "first_run": first_run,
        "installed_requirements": installed_requirements,
        "built_backend": built_backend,
        "masscan_binary": state.get("masscan_binary", str(masscan_binary_path())),
    }
