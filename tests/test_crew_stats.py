import unittest
from dataclasses import replace
from pathlib import Path

from pss_sim.crew_stats import build_crew, resolve_crew_stats
from pss_sim.data import DataError, DataStore
from pss_sim.model import CrewSpec
from pss_sim.scenario import ScenarioError

FIXTURES = Path(__file__).parent / "fixtures"
STORE = DataStore(FIXTURES)


class CrewStatsTest(unittest.TestCase):
    def test_level_scales_linearly_between_min_and_max(self):
        design = STORE.crew(1)
        self.assertEqual(resolve_crew_stats(design, 1, [], STORE).hp, 200)
        self.assertEqual(resolve_crew_stats(design, 20, [], STORE).hp, 395)
        self.assertEqual(resolve_crew_stats(design, 40, [], STORE).hp, 600)

    def test_ease_in_progression_changes_the_curve(self):
        design = replace(STORE.crew(1), progression_type="EaseIn")
        self.assertEqual(resolve_crew_stats(design, 20, [], STORE).hp, 295)

    def test_equipment_adds_stat_bonuses(self):
        stats = resolve_crew_stats(STORE.crew(1), 1, [2], STORE)
        self.assertEqual(stats.hp, 700)

    def test_unknown_item_raises_data_error(self):
        with self.assertRaises(DataError):
            resolve_crew_stats(STORE.crew(1), 1, [999999], STORE)

    def test_level_out_of_range_raises_scenario_error(self):
        with self.assertRaises(ScenarioError):
            resolve_crew_stats(STORE.crew(1), 41, [], STORE)

    def test_build_crew_applies_stats_and_room(self):
        spec = CrewSpec(design_id=1, level=1, room="attacker-0")
        crew = build_crew(spec, STORE, "attacker", 0)
        self.assertEqual(crew.hp_max, 200)
        self.assertEqual(crew.room_instance_id, "attacker-0")
        self.assertEqual(crew.instance_id, "attacker-0")


if __name__ == "__main__":
    unittest.main()
