import json
import tempfile
import unittest
from pathlib import Path

from pss_sim.data import DataError, DataStore

FIXTURES = Path(__file__).parent / "fixtures"


class DataStoreTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        bad = Path(cls.tmp.name) / "manifest.json"
        bad.write_text(
            json.dumps({"schema_version": 1, "files": {"rooms.json": "0" * 64}}),
            encoding="utf-8",
        )
        cls.bad_manifest = bad

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_loads_room_and_converts_to_hundredths(self):
        store = DataStore(FIXTURES)
        room = store.room(6)
        self.assertEqual(room.short_name, "MLZ:1")
        self.assertEqual(room.reload_frames, 240)
        self.assertEqual(room.system_damage, 100)
        self.assertEqual(room.shield_damage, 50)

    def test_unknown_design_raises_data_error(self):
        store = DataStore(FIXTURES)
        with self.assertRaises(DataError):
            store.room(999999)

    def test_loads_hull_crew_and_missile(self):
        store = DataStore(FIXTURES)
        self.assertEqual(store.hull(2).columns, 16)
        self.assertEqual(store.crew(1).name, "Laura")
        self.assertEqual(store.crew(1).hp, (200, 600))
        self.assertEqual(store.item(1).weapon, 500)
        missile = store.missile(4)
        self.assertEqual(missile.shield_damage, 500)
        self.assertEqual(missile.sprite_source, 688)
        self.assertEqual(missile.sprite_width, 20)

    def test_shield_room_capacity_is_kept_in_points(self):
        store = DataStore(FIXTURES)
        self.assertEqual(store.room(8).capacity, 2)

    def test_armor_room_type_is_normalized_to_wall(self):
        store = DataStore(FIXTURES)
        self.assertEqual(store.room(103).room_type, "Wall")

    def test_crew_ability_name_maps_to_client_id(self):
        store = DataStore(FIXTURES)
        self.assertEqual(store.crew(1).ability_type, 4)

    def test_ai_research_metadata_is_loaded(self):
        store = DataStore(FIXTURES)
        self.assertEqual(store.condition(53).required_research, 94)
        self.assertEqual(store.action(86).required_research, 213)

    def test_manifest_mismatch_raises_data_error(self):
        with self.assertRaises(DataError):
            DataStore(FIXTURES, manifest_path=self.bad_manifest)

    def test_valid_manifest_loads(self):
        DataStore(FIXTURES, manifest_path=FIXTURES / "manifest.json")


if __name__ == "__main__":
    unittest.main()
