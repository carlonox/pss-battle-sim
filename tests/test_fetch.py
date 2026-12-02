import json
import tempfile
import unittest
from pathlib import Path

from pss_sim.data import DataError, DataStore
from pss_sim.fetch import build_manifest, fetch_game_xml, fetch_pixyship

FIXTURES = Path(__file__).parent / "fixtures"
GAME_FIXTURES = FIXTURES / "game"


class FakeOpener:
    def __call__(self, url: str, headers: dict[str, str]) -> bytes:
        name = url.rsplit("/", 1)[-1]
        return (FIXTURES / f"{name}.json").read_bytes()


class FetchTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cache = Path(self.tmp.name) / "cache"
        self.cache.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def test_fetch_writes_api_data_and_returns_hashes(self):
        hashes = fetch_pixyship(self.cache, opener=FakeOpener())
        self.assertTrue((self.cache / "rooms.json").exists())
        self.assertEqual(len(hashes["rooms.json"]), 64)
        rooms = json.loads((self.cache / "rooms.json").read_text(encoding="utf-8"))
        self.assertEqual(rooms["6"]["short_name"], "MLZ:1")

    def test_fetch_game_xml_writes_conditions_actions_and_crafts(self):
        fetch_pixyship(self.cache, opener=FakeOpener())
        hashes = fetch_game_xml(self.cache, GAME_FIXTURES)
        self.assertIn("conditions.json", hashes)
        conditions = json.loads(
            (self.cache / "conditions.json").read_text(encoding="utf-8")
        )
        self.assertEqual(conditions["1"]["name"], "None")
        actions = json.loads((self.cache / "actions.json").read_text(encoding="utf-8"))
        self.assertEqual(actions["3"]["key"], "IncreasePowerBy1")
        store = DataStore(self.cache)
        self.assertEqual(store.craft(1).name, "Interceptor Lv1")

    def test_build_manifest_hashes_cache_and_game_xml(self):
        fetch_pixyship(self.cache, opener=FakeOpener())
        fetch_game_xml(self.cache, GAME_FIXTURES)
        manifest = build_manifest(self.cache, GAME_FIXTURES)
        self.assertIn("rooms.json", manifest["files"])
        self.assertIn("CraftDesigns.txt", manifest["files"])
        self.assertEqual(manifest["schema_version"], 1)

    def test_missing_game_xml_raises_data_error(self):
        with tempfile.TemporaryDirectory() as empty:
            with self.assertRaises(DataError):
                build_manifest(self.cache, Path(empty))


if __name__ == "__main__":
    unittest.main()
