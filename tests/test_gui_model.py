import tempfile
import unittest
from pathlib import Path

from pss_sim.builder import build_ship
from pss_sim.data import DataStore
from pss_sim.gui_model import default_paths, format_summary
from pss_sim.model import BattleResult, ShipSpec

FIXTURES = Path(__file__).parent / "fixtures"
STORE = DataStore(FIXTURES)


class GuiModelTest(unittest.TestCase):
    def test_bundle_paths_take_precedence(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "base"
            bundle = Path(tmp) / "bundle"
            (base / "scenarios").mkdir(parents=True)
            (bundle / "scenarios").mkdir(parents=True)
            (bundle / "scenarios" / "level4-smoke.json").write_text("{}")
            (bundle / "data" / "cache").mkdir(parents=True)
            paths = default_paths(base, bundle)
            self.assertTrue(paths["scenario"].startswith(str(bundle)))
            self.assertTrue(paths["data_cache"].startswith(str(bundle)))
            self.assertTrue(paths["output"].startswith(str(base)))

    def test_level5_scenario_is_preferred_when_present(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / "base"
            bundle = Path(tmp) / "bundle"
            (bundle / "scenarios").mkdir(parents=True)
            (bundle / "data" / "cache").mkdir(parents=True)
            (bundle / "scenarios" / "level4-smoke.json").write_text("{}")
            (bundle / "scenarios" / "level5-smoke.json").write_text("{}")
            paths = default_paths(base, bundle)
            self.assertTrue(paths["scenario"].endswith("level5-smoke.json"))

    def test_summary_includes_outcome_and_seconds(self):
        attacker = build_ship(
            ShipSpec(
                builder_url="https://pixyship.com/builder?ship=2&rooms=3,4,6-3,2,5"
            ),
            STORE,
            "attacker",
        )
        defender = build_ship(
            ShipSpec(
                builder_url="https://pixyship.com/builder?ship=2&rooms=3,4,8-3,2,5"
            ),
            STORE,
            "defender",
        )
        result = BattleResult(
            outcome="attacker_won",
            frames=80,
            attacker=attacker,
            defender=defender,
            events=[],
        )
        text = format_summary(result, Path("out"))
        self.assertIn("attacker_won", text)
        self.assertIn("2.0 s", text)
        self.assertIn("Reports: out", text)


if __name__ == "__main__":
    unittest.main()
