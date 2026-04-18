"""Structured diagnostics logging for scans and runtime issues."""

from __future__ import annotations

from dataclasses import asdict, is_dataclass
from datetime import datetime, timezone
from pathlib import Path
import json
import platform
import traceback
import uuid


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def timestamp_slug(moment: datetime | None = None) -> str:
    return (moment or utc_now()).strftime("%Y%m%d-%H%M%S")


def _normalize_value(value: object) -> object:
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    if is_dataclass(value):
        return _normalize_value(asdict(value))
    if isinstance(value, dict):
        return {str(key): _normalize_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_normalize_value(item) for item in value]
    return str(value)


class DiagnosticSession:
    """Persist structured per-run diagnostics plus human-readable traces."""

    def __init__(self, root: Path, *, category: str) -> None:
        self.root = root
        self.category = category
        self.session_id = f"{timestamp_slug()}-{uuid.uuid4().hex[:8]}"
        self.directory = self.root / self.session_id
        self.directory.mkdir(parents=True, exist_ok=True)
        self.events_path = self.directory / "events.jsonl"
        self.stdout_path = self.directory / "stdout.log"
        self.stderr_path = self.directory / "stderr.log"
        self.summary_path = self.directory / "summary.json"
        self._summary: dict[str, object] = {
            "session_id": self.session_id,
            "category": category,
            "started_at_utc": utc_now().isoformat(),
            "platform": platform.platform(),
            "python_version": platform.python_version(),
        }
        self._write_summary()

    def _write_summary(self) -> None:
        self.summary_path.write_text(json.dumps(self._summary, indent=2), encoding="utf-8")

    def update_summary(self, **fields: object) -> None:
        for key, value in fields.items():
            self._summary[key] = _normalize_value(value)
        self._write_summary()

    def log(self, level: str, event: str, message: str, **fields: object) -> None:
        payload = {
            "timestamp_utc": utc_now().isoformat(),
            "level": level,
            "event": event,
            "message": message,
        }
        if fields:
            payload["data"] = _normalize_value(fields)
        with self.events_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, ensure_ascii=True) + "\n")

    def append_stdout(self, text: str) -> None:
        if not text:
            return
        with self.stdout_path.open("a", encoding="utf-8", errors="replace") as handle:
            handle.write(text)

    def append_stderr(self, text: str) -> None:
        if not text:
            return
        with self.stderr_path.open("a", encoding="utf-8", errors="replace") as handle:
            handle.write(text)

    def capture_exception(self, event: str, exc: BaseException, **fields: object) -> None:
        self.log(
            "error",
            event,
            str(exc),
            traceback="".join(traceback.format_exception(type(exc), exc, exc.__traceback__)),
            **fields,
        )


def create_session(root: Path, *, category: str) -> DiagnosticSession:
    return DiagnosticSession(root, category=category)
