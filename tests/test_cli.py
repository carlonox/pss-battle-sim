import io
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from pss_sim.cli import main

FIXTURES = Path(__file__).parent / "fixtures"
SCENARIO = FIXTURES / "level4-scenario.json"
BAD_SCENARIO = FIXTURES / "bad-ai-level-scenario.json"


class CliTest(unittest.TestCase):
    def test_cli_writes_reports_and_prints_winner(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = io.StringIO()
            with redirect_stdout(output):
                code = main(
                    [
                        "--scenario",
                        str(SCENARIO),
                        "--out",
                        tmp,
                        "--data-cache",
                        str(FIXTURES),
                        "--seed",
                        "7",
                    ]
                )
            self.assertEqual(code, 0)
            self.assertTrue((Path(tmp) / "report.json").exists())
            self.assertTrue((Path(tmp) / "game_report.json").exists())
            self.assertTrue((Path(tmp) / "timeline.jsonl").exists())
            self.assertIn("attacker_won", output.getvalue())

    def test_cli_rejects_invalid_scenario(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = io.StringIO()
            with redirect_stdout(output):
                code = main(
                    [
                        "--scenario",
                        str(BAD_SCENARIO),
                        "--out",
                        tmp,
                        "--data-cache",
                        str(FIXTURES),
                    ]
                )
            self.assertEqual(code, 2)
            self.assertIn("error", output.getvalue().lower())


if __name__ == "__main__":
    unittest.main()
