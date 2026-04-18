from __future__ import annotations

from pathlib import Path
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from masscan_windows.parser import NdjsonTailParser


class NdjsonParserTests(unittest.TestCase):
    def test_ndjson_tail_parser_handles_partial_lines(self) -> None:
        parser = NdjsonTailParser()
        chunk_one = '{"ip":"10.0.0.5","timestamp":"1","port":443,"proto":"tcp","rec_type":"status","data":{"status":"open","reason":"syn-ack","ttl":58}}\n{"ip":"10.'
        chunk_two = '0.0.5","timestamp":"2","port":443,"proto":"tcp","rec_type":"banner","data":{"service_name":"http","banner":"hello"}}\n'

        first = parser.feed(chunk_one)
        second = parser.feed(chunk_two)

        self.assertEqual(len(first), 1)
        self.assertEqual(first[0].status, "open")
        self.assertEqual(len(second), 1)
        self.assertEqual(second[0].service_name, "http")


if __name__ == "__main__":
    unittest.main()
