"""SQLite export helpers for completed scans."""

from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from ipaddress import ip_address
from pathlib import Path
import sqlite3
from uuid import uuid4

from .models import ScanSettings
from .parser import ScanResult


@dataclass(slots=True)
class OpenPortRecord:
    ip_address: str
    port_number: int
    protocol_name: str
    status: str = ""
    reason: str = ""
    ttl: int | None = None
    first_seen_timestamp: str = ""
    service_name: str = ""
    banner_text: str = ""


@dataclass(slots=True)
class ExportMetadata:
    scan_id: str
    started_at_utc: datetime
    finished_at_utc: datetime
    export_file: str
    capture_file: str
    total_record_count: int
    open_record_count: int
    banner_record_count: int
    process_exit_code: int
    process_exit_status: str
    stopped_by_user: bool


@dataclass(slots=True)
class ExportSummary:
    export_path: Path
    open_host_count: int
    open_port_count: int


def create_scan_id() -> str:
    return uuid4().hex


def normalize_export_path(value: str) -> Path:
    path = Path(value).expanduser()
    if not path.suffix:
        return path.with_suffix(".sqlite")
    if path.suffix.lower() == ".sql":
        return path.with_suffix(".sqlite")
    return path


def create_capture_output_path(export_path: Path) -> Path:
    if export_path.suffix:
        capture_name = f"{export_path.stem}.capture.ndjson"
    else:
        capture_name = f"{export_path.name}.capture.ndjson"
    return export_path.with_name(capture_name)


def update_open_port_record(record_map: dict[tuple[str, int, str], OpenPortRecord], result: ScanResult) -> None:
    if not result.ip or not result.port or not result.proto:
        return

    key = (result.ip, result.port, result.proto)
    record = record_map.get(key)
    if record is None:
        record = OpenPortRecord(
            ip_address=result.ip,
            port_number=result.port,
            protocol_name=result.proto,
            first_seen_timestamp=result.timestamp,
        )
        record_map[key] = record

    if result.timestamp and not record.first_seen_timestamp:
        record.first_seen_timestamp = result.timestamp

    if result.record_type == "status":
        if result.status:
            record.status = result.status
        if result.reason:
            record.reason = result.reason
        if result.ttl is not None:
            record.ttl = result.ttl
    elif result.record_type == "banner":
        if not record.status:
            record.status = "open"
        if result.service_name:
            record.service_name = result.service_name
        if result.banner:
            record.banner_text = result.banner


def _sorted_open_port_records(record_map: dict[tuple[str, int, str], OpenPortRecord]) -> list[OpenPortRecord]:
    records = [
        record
        for record in record_map.values()
        if record.status == "open" or record.service_name or record.banner_text
    ]

    def sort_key(record: OpenPortRecord) -> tuple:
        try:
            parsed = ip_address(record.ip_address)
            return (parsed.version, parsed.packed, record.port_number, record.protocol_name)
        except ValueError:
            return (99, record.ip_address.encode("utf-8", errors="ignore"), record.port_number, record.protocol_name)

    return sorted(records, key=sort_key)


def _open_hosts(records: list[OpenPortRecord]) -> list[tuple[str, str | None]]:
    host_map: dict[str, str | None] = {}
    for record in records:
        first_seen = _masscan_timestamp_to_utc(record.first_seen_timestamp)
        existing = host_map.get(record.ip_address)
        if existing is None or (first_seen is not None and first_seen < existing):
            host_map[record.ip_address] = first_seen

    def sort_key(item: tuple[str, str | None]) -> tuple:
        try:
            parsed = ip_address(item[0])
            return (parsed.version, parsed.packed)
        except ValueError:
            return (99, item[0].encode("utf-8", errors="ignore"))

    return sorted(host_map.items(), key=sort_key)


def _masscan_timestamp_to_utc(value: str | None) -> str | None:
    if not value:
        return None
    try:
        seconds = int(float(value))
    except ValueError:
        return value
    return datetime.fromtimestamp(seconds, tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def _datetime_to_utc(value: datetime) -> str:
    return value.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def write_sqlite_database(
    export_path: Path,
    settings: ScanSettings,
    metadata: ExportMetadata,
    record_map: dict[tuple[str, int, str], OpenPortRecord],
) -> ExportSummary:
    export_path.parent.mkdir(parents=True, exist_ok=True)
    open_port_records = _sorted_open_port_records(record_map)
    open_hosts = _open_hosts(open_port_records)

    with closing(sqlite3.connect(export_path)) as connection:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS scan_runs (
                scan_id TEXT PRIMARY KEY,
                started_at_utc TEXT NOT NULL,
                finished_at_utc TEXT NOT NULL,
                profile_name TEXT NOT NULL,
                target_mode TEXT NOT NULL,
                targets TEXT,
                include_file TEXT,
                ports_preset TEXT NOT NULL,
                ports TEXT,
                rate_preset TEXT NOT NULL,
                rate INTEGER NOT NULL,
                discovery_mode TEXT NOT NULL,
                banner_mode TEXT NOT NULL,
                show_mode TEXT NOT NULL,
                adapter TEXT,
                adapter_ip TEXT,
                adapter_port TEXT,
                router_mac TEXT,
                exclude_targets TEXT,
                exclude_file TEXT,
                retries INTEGER NOT NULL,
                wait_preset TEXT NOT NULL,
                wait_value TEXT NOT NULL,
                output_format TEXT NOT NULL,
                capture_output_format TEXT NOT NULL,
                export_file TEXT NOT NULL,
                capture_file TEXT,
                append_output INTEGER NOT NULL,
                packet_trace INTEGER NOT NULL,
                offline INTEGER NOT NULL,
                total_record_count INTEGER NOT NULL,
                open_record_count INTEGER NOT NULL,
                banner_record_count INTEGER NOT NULL,
                open_host_count INTEGER NOT NULL,
                open_port_count INTEGER NOT NULL,
                process_exit_code INTEGER NOT NULL,
                process_exit_status TEXT NOT NULL,
                stopped_by_user INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS open_hosts (
                scan_id TEXT NOT NULL,
                ip_address TEXT NOT NULL,
                first_seen_utc TEXT,
                PRIMARY KEY (scan_id, ip_address),
                FOREIGN KEY (scan_id) REFERENCES scan_runs(scan_id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS open_ports (
                scan_id TEXT NOT NULL,
                ip_address TEXT NOT NULL,
                port_number INTEGER NOT NULL,
                protocol_name TEXT NOT NULL,
                status TEXT NOT NULL,
                reason TEXT,
                ttl INTEGER,
                first_seen_utc TEXT,
                service_name TEXT,
                banner_text TEXT,
                PRIMARY KEY (scan_id, ip_address, port_number, protocol_name),
                FOREIGN KEY (scan_id) REFERENCES scan_runs(scan_id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_open_ports_ip_port
                ON open_ports (ip_address, port_number, protocol_name);
            """
        )

        with connection:
            connection.execute(
                """
                INSERT OR REPLACE INTO scan_runs (
                    scan_id, started_at_utc, finished_at_utc, profile_name, target_mode, targets,
                    include_file, ports_preset, ports, rate_preset, rate, discovery_mode, banner_mode,
                    show_mode, adapter, adapter_ip, adapter_port, router_mac, exclude_targets,
                    exclude_file, retries, wait_preset, wait_value, output_format,
                    capture_output_format, export_file, capture_file, append_output, packet_trace,
                    offline, total_record_count, open_record_count, banner_record_count,
                    open_host_count, open_port_count, process_exit_code, process_exit_status,
                    stopped_by_user
                ) VALUES (
                    ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
                )
                """,
                (
                    metadata.scan_id,
                    _datetime_to_utc(metadata.started_at_utc),
                    _datetime_to_utc(metadata.finished_at_utc),
                    settings.profile_name,
                    settings.target_mode,
                    settings.targets or None,
                    settings.include_file or None,
                    settings.ports_preset,
                    settings.ports or None,
                    settings.rate_preset,
                    settings.rate,
                    settings.discovery_mode,
                    settings.banner_mode,
                    settings.show_mode,
                    settings.adapter or None,
                    settings.adapter_ip or None,
                    settings.adapter_port or None,
                    settings.router_mac or None,
                    settings.exclude_targets or None,
                    settings.exclude_file or None,
                    settings.retries,
                    settings.wait_preset,
                    settings.wait_value,
                    settings.output_format,
                    settings.masscan_output_format(),
                    metadata.export_file,
                    metadata.capture_file or None,
                    int(settings.append_output),
                    int(settings.packet_trace),
                    int(settings.offline),
                    metadata.total_record_count,
                    metadata.open_record_count,
                    metadata.banner_record_count,
                    len(open_hosts),
                    len(open_port_records),
                    metadata.process_exit_code,
                    metadata.process_exit_status,
                    int(metadata.stopped_by_user),
                ),
            )

            connection.executemany(
                """
                INSERT OR REPLACE INTO open_hosts (
                    scan_id, ip_address, first_seen_utc
                ) VALUES (?, ?, ?)
                """,
                [
                    (
                        metadata.scan_id,
                        ip_value,
                        first_seen,
                    )
                    for ip_value, first_seen in open_hosts
                ],
            )

            connection.executemany(
                """
                INSERT OR REPLACE INTO open_ports (
                    scan_id, ip_address, port_number, protocol_name, status, reason, ttl,
                    first_seen_utc, service_name, banner_text
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        metadata.scan_id,
                        record.ip_address,
                        record.port_number,
                        record.protocol_name,
                        record.status or "open",
                        record.reason or None,
                        record.ttl,
                        _masscan_timestamp_to_utc(record.first_seen_timestamp),
                        record.service_name or None,
                        record.banner_text or None,
                    )
                    for record in open_port_records
                ],
            )

    return ExportSummary(
        export_path=export_path,
        open_host_count=len(open_hosts),
        open_port_count=len(open_port_records),
    )
