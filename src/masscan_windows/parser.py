"""Helpers for parsing Masscan ndjson output."""

from __future__ import annotations

from dataclasses import dataclass
import json


@dataclass(slots=True)
class ScanResult:
    timestamp: str
    ip: str
    port: int
    proto: str
    record_type: str
    status: str = ""
    reason: str = ""
    ttl: int | None = None
    service_name: str = ""
    banner: str = ""


def parse_record(payload: dict) -> ScanResult:
    data = payload.get("data", {})
    record_type = payload.get("rec_type", "")

    if record_type == "banner":
        return ScanResult(
            timestamp=str(payload.get("timestamp", "")),
            ip=str(payload.get("ip", "")),
            port=int(payload.get("port", 0)),
            proto=str(payload.get("proto", "")),
            record_type=record_type,
            service_name=str(data.get("service_name", "")),
            banner=str(data.get("banner", "")),
        )

    return ScanResult(
        timestamp=str(payload.get("timestamp", "")),
        ip=str(payload.get("ip", "")),
        port=int(payload.get("port", 0)),
        proto=str(payload.get("proto", "")),
        record_type=record_type or "status",
        status=str(data.get("status", "")),
        reason=str(data.get("reason", "")),
        ttl=int(data["ttl"]) if "ttl" in data and str(data["ttl"]).isdigit() else None,
    )


class NdjsonTailParser:
    """Incrementally decode newline-delimited JSON records."""

    def __init__(self) -> None:
        self._buffer = ""

    def reset(self) -> None:
        self._buffer = ""

    def feed(self, chunk: str) -> list[ScanResult]:
        self._buffer += chunk
        results: list[ScanResult] = []

        while "\n" in self._buffer:
            line, self._buffer = self._buffer.split("\n", 1)
            line = line.strip()
            if not line:
                continue
            try:
                payload = json.loads(line)
            except json.JSONDecodeError:
                self._buffer = f"{line}\n{self._buffer}"
                break
            results.append(parse_record(payload))

        return results
