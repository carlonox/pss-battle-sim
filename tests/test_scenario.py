import json
import tempfile
import unittest
from pathlib import Path

from pss_sim.data import DataStore
from pss_sim.scenario import ScenarioError, load_scenario

FIXTURES = Path(__file__).parent / "fixtures"
STORE = DataStore(FIXTURES)
SCENARIO_PATH = FIXTURES / "level4-scenario.json"
BAD_CONDITION_PATH = FIXTURES / "bad-condition-scenario.json"
BAD_AI_LEVEL_PATH = FIXTURES / "bad-ai-level-scenario.json"
BAD_LEVEL_PATH = FIXTURES / "bad-level-scenario.json"
QUANTUM_GATE_PATH = FIXTURES / "quantum-gate-scenario.json"
PYTHON3_CONDITION_PATH = FIXTURES / "python3-condition-scenario.json"


class ScenarioTest(unittest.TestCase):
    def test_loads_level_4_ships_and_ai_scripts(self):
        scenario = load_scenario(SCENARIO_PATH, STORE)
        self.assertEqual(scenario.seed, 12345)
        self.assertEqual(scenario.attacker.room_overrides["5,2"].power, 2)
        self.assertEqual(scenario.attacker.crew[0].design_id, 1)
        self.assertEqual(
            scenario.attacker.room_overrides["5,2"].ai[0].condition_type_id,
            1,
        )

    def test_unknown_condition_raises_scenario_error(self):
        with self.assertRaises(ScenarioError):
            load_scenario(BAD_CONDITION_PATH, STORE)

    def test_ai_requires_ship_level_4(self):
        with self.assertRaises(ScenarioError) as ctx:
            load_scenario(BAD_AI_LEVEL_PATH, STORE)
        self.assertIn("levels 1-3", str(ctx.exception))

    def test_levels_1_to_3_are_rejected_even_without_ai(self):
        with self.assertRaises(ScenarioError) as ctx:
            load_scenario(BAD_LEVEL_PATH, STORE)
        self.assertIn("below 4", str(ctx.exception))

    def test_quantum_gate_is_rejected_at_python_1(self):
        with self.assertRaises(ScenarioError) as ctx:
            load_scenario(QUANTUM_GATE_PATH, STORE)
        self.assertIn("Python Lv1", str(ctx.exception))

    def test_python_3_condition_is_rejected(self):
        with self.assertRaises(ScenarioError) as ctx:
            load_scenario(PYTHON3_CONDITION_PATH, STORE)
        self.assertIn("Python Lv1", str(ctx.exception))

    def test_battle_limit_is_three_minutes(self):
        raw = json.loads(SCENARIO_PATH.read_text(encoding="utf-8"))
        raw["max_frames"] = 100
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "scenario.json"
            path.write_text(json.dumps(raw), encoding="utf-8")
            with self.assertRaises(ScenarioError) as ctx:
                load_scenario(path, STORE)
            self.assertIn("3 minutes", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
