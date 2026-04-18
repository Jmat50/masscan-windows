from __future__ import annotations

from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
import sqlite3
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from masscan_windows.models import ScanSettings
from masscan_windows.sqlite_export import (
    ExportMetadata,
    create_scan_id,
    update_open_port_record,
    write_sqlite_database,
)
from masscan_windows.parser import ScanResult


class SQLiteExportTests(unittest.TestCase):
    def test_write_sqlite_database_includes_scan_and_open_port_data(self) -> None:
        settings = ScanSettings(
            targets="10.0.0.0/24",
            ports="80,443",
            output_format="sqlite",
            output_file="runs\\scan-export.sqlite",
        )
        metadata = ExportMetadata(
            scan_id=create_scan_id(),
            started_at_utc=datetime(2026, 4, 7, 12, 0, tzinfo=timezone.utc),
            finished_at_utc=datetime(2026, 4, 7, 12, 5, tzinfo=timezone.utc),
            export_file=settings.output_file,
            capture_file="runs\\scan.capture.ndjson",
            total_record_count=2,
            open_record_count=1,
            banner_record_count=1,
            process_exit_code=0,
            process_exit_status="normal",
            stopped_by_user=False,
        )

        records = {}
        update_open_port_record(
            records,
            ScanResult(
                timestamp="1775563200",
                ip="10.0.0.5",
                port=443,
                proto="tcp",
                record_type="status",
                status="open",
                reason="syn-ack",
                ttl=54,
            ),
        )
        update_open_port_record(
            records,
            ScanResult(
                timestamp="1775563201",
                ip="10.0.0.5",
                port=443,
                proto="tcp",
                record_type="banner",
                service_name="https",
                banner="Apache",
            ),
        )

        with tempfile.TemporaryDirectory() as temp_dir:
            export_path = Path(temp_dir) / "scan-export.sqlite"
            summary = write_sqlite_database(export_path, settings, metadata, records)
            with closing(sqlite3.connect(export_path)) as connection:
                run_row = connection.execute(
                    "SELECT output_format, capture_output_format, open_host_count, open_port_count FROM scan_runs"
                ).fetchone()
                port_row = connection.execute(
                    "SELECT ip_address, port_number, protocol_name, service_name, banner_text FROM open_ports"
                ).fetchone()

        self.assertEqual(summary.open_host_count, 1)
        self.assertEqual(summary.open_port_count, 1)
        self.assertEqual(run_row, ("sqlite", "ndjson", 1, 1))
        self.assertEqual(port_row, ("10.0.0.5", 443, "tcp", "https", "Apache"))


if __name__ == "__main__":
    unittest.main()
