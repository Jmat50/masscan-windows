"""Masscan backend discovery helpers."""

from __future__ import annotations

from pathlib import Path
import re
import shutil
import subprocess

from .runtime import app_root, install_root, resource_root


ADAPTER_LINE = re.compile(r"^\s*\d+\s+(?P<name>\S+)\s+\((?P<description>.*)\)\s*$")


def _candidate_roots(base_dir: Path | None = None) -> list[Path]:
    roots: list[Path] = []
    for root in [base_dir, app_root(), install_root(), resource_root()]:
        if root is None:
            continue
        resolved = Path(root).resolve()
        if resolved not in roots:
            roots.append(resolved)

    expanded: list[Path] = []
    for root in roots:
        for candidate in [root, root / "_internal", root / "upstream-reference" / "bin"]:
            if candidate not in expanded:
                expanded.append(candidate)

    return expanded


def _masscan_candidates(base_dir: Path | None = None) -> list[Path]:
    candidates: list[Path] = []
    for root in _candidate_roots(base_dir):
        for name in ["masscan.exe", "masscan"]:
            candidate = root / name
            if candidate not in candidates:
                candidates.append(candidate)
    return candidates


def detect_bundled_masscan_executable(base_dir: Path | None = None) -> Path | None:
    candidates = _masscan_candidates(base_dir)

    for candidate in candidates:
        if candidate.exists():
            return candidate

    return None


def detect_masscan_executable(base_dir: Path | None = None) -> Path | None:
    bundled = detect_bundled_masscan_executable(base_dir)
    if bundled:
        return bundled

    which_hit = shutil.which("masscan.exe") or shutil.which("masscan")
    if which_hit:
        return Path(which_hit)

    return None


def create_default_output_path(base_dir: Path, output_format: str) -> Path:
    runs_dir = base_dir / "runs"
    runs_dir.mkdir(parents=True, exist_ok=True)

    extension = {
        "ndjson": "ndjson",
        "json": "json",
        "sqlite": "sqlite",
        "xml": "xml",
        "grepable": "txt",
        "list": "txt",
        "binary": "scan",
    }.get(output_format, "txt")

    from datetime import datetime

    timestamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    return runs_dir / f"masscan-{timestamp}.{extension}"


def list_adapters(executable_path: str) -> list[tuple[str, str]]:
    if not executable_path:
        return []

    completed = subprocess.run(
        [executable_path, "--iflist"],
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )

    combined = "\n".join([completed.stdout, completed.stderr])
    adapters: list[tuple[str, str]] = []

    for line in combined.splitlines():
        match = ADAPTER_LINE.match(line)
        if match:
            adapters.append((match.group("name"), match.group("description")))

    return adapters
