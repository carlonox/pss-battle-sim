import copy
import json
import tempfile
import unittest
from pathlib import Path

from pss_sim.builder import build_ship
from pss_sim.data import DataStore
from pss_sim.model import AICommand, BattleResult, Event, ShipSpec
from pss_sim.report import build_native_report, to_game_report, write_report
from pss_sim.timeline import write_timeline

FIXTURES = Path(__file__).parent / "fixtures"
STORE = DataStore(FIXTURES)
ATTACKER = build_ship(
    ShipSpec(
        builder_url="https://pixyship.com/builder?ship=2&rooms=3,4,6-3,2,5"
    ),
    STORE,
    "attacker",
)
DEFENDER = build_ship(
    ShipSpec(
        builder_url="https://pixyship.com/builder?ship=2&rooms=3,4,8-3,2,5"
    ),
    STORE,
    "defender",
)
RESULT = BattleResult(
    outcome="attacker_won",
    frames=1917,
    attacker=ATTACKER,
    defender=DEFENDER,
    events=[
        Event(
            frame=110,
            type="weapon_fire",
            side="attacker",
            room="attacker-0",
            target="defender-0",
        )
    ],
    seed=7,
)


class ReportTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.out = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_native_report_has_outcome_and_frames(self):
        report = build_native_report(RESULT)
        self.assertEqual(report["outcome"], "attacker_won")
        self.assertEqual(report["frames"], 1917)
        self.assertEqual(report["seed"], 7)
        self.assertIn("data_manifest_hash", report)
        self.assertIn("evasion_initial", report["attacker"])

    def test_native_report_includes_room_ai_names(self):
        result = copy.deepcopy(RESULT)
        result.attacker.rooms["attacker-0"].ai.append(AICommand(1, 3))
        report = build_native_report(result, STORE)
        room = report["attacker"]["rooms"][0]
        self.assertEqual(room["ai"][0]["condition_name"], "None")
        self.assertEqual(room["ai"][0]["action_name"], "Increase Power By 1")

    def test_game_report_matches_battlestats_keys(self):
        report = to_game_report(RESULT)
        self.assertIn("battleReport", report)
        self.assertIn("a", report["battleReport"])
        self.assertIn("b", report["battleReport"])
        self.assertIn("e", report["battleReport"])
        self.assertIn("f", report["battleReport"])
        self.assertEqual(report["battleReport"]["e"], 1)

    def test_timeline_is_one_json_object_per_line(self):
        path = self.out / "timeline.jsonl"
        write_timeline(RESULT.events, path)
        lines = path.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), 1)
        self.assertEqual(json.loads(lines[0])["type"], "weapon_fire")

    def test_write_report_creates_all_outputs(self):
        write_report(RESULT, self.out)
        self.assertTrue((self.out / "report.json").is_file())
        self.assertTrue((self.out / "game_report.json").is_file())
        self.assertTrue((self.out / "timeline.jsonl").is_file())
        self.assertTrue((self.out / "visualizer.html").is_file())


if __name__ == "__main__":
    unittest.main()
