from __future__ import annotations

from pathlib import Path
import os
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from masscan_windows.bootstrap import SUPPRESS_PROMPTS_ENV, packet_runtime_prompt_text, prompts_suppressed


class BootstrapPromptTests(unittest.TestCase):
    def setUp(self) -> None:
        self.previous_env = os.environ.get(SUPPRESS_PROMPTS_ENV)

    def tearDown(self) -> None:
        if self.previous_env is None:
            os.environ.pop(SUPPRESS_PROMPTS_ENV, None)
        else:
            os.environ[SUPPRESS_PROMPTS_ENV] = self.previous_env

    def test_packet_runtime_prompt_text_mentions_packaged_build_guidance(self) -> None:
        message = packet_runtime_prompt_text(packaged_app=True)

        self.assertIn("packaged build", message.lower())
        self.assertIn("official npcap download page", message.lower())
        self.assertIn("real scans will not work", message.lower())

    def test_packet_runtime_prompt_text_mentions_source_build_guidance(self) -> None:
        message = packet_runtime_prompt_text(packaged_app=False)

        self.assertIn("source build", message.lower())
        self.assertIn("npcap", message.lower())

    def test_prompts_suppressed_respects_environment_flag(self) -> None:
        os.environ[SUPPRESS_PROMPTS_ENV] = "1"
        self.assertTrue(prompts_suppressed())

        os.environ[SUPPRESS_PROMPTS_ENV] = "0"
        self.assertFalse(prompts_suppressed())


if __name__ == "__main__":
    unittest.main()
