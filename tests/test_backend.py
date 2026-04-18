from __future__ import annotations

from pathlib import Path
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from masscan_windows.backend import create_default_output_path, detect_bundled_masscan_executable


class BackendDetectionTests(unittest.TestCase):
    def test_detects_bundled_masscan_under_internal_directory(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            bundled = root / "_internal" / "masscan.exe"
            bundled.parent.mkdir(parents=True, exist_ok=True)
            bundled.write_text("", encoding="utf-8")

            detected = detect_bundled_masscan_executable(root)

        self.assertEqual(detected, bundled)

    def test_create_default_output_path_uses_sqlite_extension(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            output_path = create_default_output_path(Path(temp_dir), "sqlite")

        self.assertEqual(output_path.suffix, ".sqlite")


if __name__ == "__main__":
    unittest.main()
