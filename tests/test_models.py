from __future__ import annotations

from pathlib import Path
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from masscan_windows.models import ScanSettings


class ScanSettingsTests(unittest.TestCase):
    def test_build_arguments_with_common_options(self) -> None:
        settings = ScanSettings(
            executable_path="masscan.exe",
            targets="10.0.0.0/24",
            ports="80,443",
            rate=5000,
            discovery_mode="SYN scan + ICMP ping",
            banner_mode="Enabled",
            wait_value="30",
            output_format="ndjson",
            output_file="runs\\test.ndjson",
        )

        args = settings.build_arguments()

        self.assertIn("10.0.0.0/24", args)
        self.assertIn("--ports", args)
        self.assertIn("--ping", args)
        self.assertIn("--banners", args)
        self.assertIn("--open", args)
        self.assertIn("--output-format", args)
        self.assertIn("--output-file", args)
        self.assertNotIn("--output-filename", args)
        self.assertIn("ndjson", args)

    def test_validation_requires_targets_and_ports(self) -> None:
        settings = ScanSettings()
        errors = settings.validate(require_executable=False)
        self.assertTrue(any("target" in error.lower() for error in errors))
        self.assertTrue(any("port" in error.lower() for error in errors))

    def test_sqlite_output_uses_ndjson_pipeline(self) -> None:
        settings = ScanSettings(
            targets="10.0.0.0/24",
            ports="80",
            output_format="sqlite",
            output_file="runs\\scan-export.sqlite",
        )

        args = settings.build_arguments()

        self.assertIn("--output-format", args)
        self.assertEqual(args[args.index("--output-format") + 1], "ndjson")
        self.assertEqual(settings.masscan_output_format(), "ndjson")
        self.assertTrue(settings.uses_ndjson_pipeline())

    def test_validation_reports_unparseable_target_entries(self) -> None:
        settings = ScanSettings(
            targets='"unterminated',
            ports="80",
        )

        errors = settings.validate(require_executable=False)

        self.assertTrue(any("could not be parsed" in error.lower() for error in errors))

    def test_from_profile_migrates_legacy_mysql_export_to_sqlite_output(self) -> None:
        settings = ScanSettings.from_profile(
            {
                "targets": "10.0.0.0/24",
                "ports": "443",
                "output_format": "ndjson",
                "output_file": "runs\\scan.ndjson",
                "mysql_export_file": "runs\\scan-export.sql",
            }
        )

        self.assertEqual(settings.output_format, "sqlite")
        self.assertEqual(settings.output_file, "runs\\scan-export.sql")


if __name__ == "__main__":
    unittest.main()
