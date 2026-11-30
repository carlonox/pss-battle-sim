import json
import tempfile
import unittest
import urllib.request
from pathlib import Path

from pss_sim.desktop import DesktopApi, start_control_server

FIXTURES = Path(__file__).parent / "fixtures"


class DesktopTest(unittest.TestCase):
    def test_control_page_has_form_and_api_bridge(self):
        with tempfile.TemporaryDirectory() as tmp:
            server, url = start_control_server(
                Path(tmp),
                {
                    "scenario": "scenarios/level4-smoke.json",
                    "data_cache": "data/cache",
                    "game_data": "",
                    "output": tmp,
                    "seed": "12345",
                },
            )
            try:
                body = urllib.request.urlopen(url, timeout=5).read().decode()
            finally:
                server.shutdown()
                server.server_close()
            self.assertIn("Run battle", body)
            self.assertIn("scan_layouts", body)
            self.assertIn("run_battle", body)
            self.assertIn('id="viewer"', body)

    def test_scan_layouts_returns_hull_specs_rooms_and_ai_options(self):
        with tempfile.TemporaryDirectory() as tmp:
            api = DesktopApi(
                Path(tmp),
                {
                    "scenario": str(FIXTURES / "level4-scenario.json"),
                    "data_cache": str(FIXTURES),
                    "game_data": "",
                    "output": tmp,
                    "seed": "12345",
                },
            )
            url = "https://pixyship.com/builder?ship=16&rooms=2,2,82-5,2,6-8,2,5"
            result = api.scan_layouts(
                {
                    "attacker_url": url,
                    "defender_url": url,
                    "data_cache": str(FIXTURES),
                }
            )
            self.assertTrue(result["ok"], result)
            self.assertEqual(result["attacker"]["hull"]["level"], 4)
            self.assertEqual(len(result["attacker"]["rooms"]), 3)
            self.assertTrue(result["conditions"])
            mlz = next(
                room
                for room in result["attacker"]["rooms"]
                if room["short_name"] == "MLZ:1"
            )
            self.assertTrue(any(action["id"] == 21 for action in mlz["actions"]))
            self.assertFalse(any(action["id"] == 6 for action in mlz["actions"]))

    def test_scan_layouts_preloads_scenario_rooms_and_crew(self):
        with tempfile.TemporaryDirectory() as tmp:
            api = DesktopApi(
                Path(tmp),
                {
                    "scenario": str(FIXTURES / "level4-scenario.json"),
                    "data_cache": str(FIXTURES),
                    "game_data": "",
                    "output": tmp,
                    "seed": "12345",
                },
            )
            url = "https://pixyship.com/builder?ship=16&rooms=2,2,82-5,2,6-8,2,5"
            result = api.scan_layouts(
                {
                    "scenario": str(FIXTURES / "level4-scenario.json"),
                    "attacker_url": url,
                    "defender_url": url,
                    "data_cache": str(FIXTURES),
                }
            )
            self.assertTrue(result["ok"], result)
            self.assertEqual(result["attacker"]["draft_rooms"]["5,2"]["power"], 2)
            self.assertEqual(result["attacker"]["draft_crew"][0]["design_id"], 1)

    def test_draft_run_uses_builder_urls_and_room_ai(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp)
            api = DesktopApi(
                output,
                {
                    "scenario": str(FIXTURES / "level4-scenario.json"),
                    "data_cache": str(FIXTURES),
                    "game_data": "",
                    "output": tmp,
                    "seed": "12345",
                },
            )
            url = "https://pixyship.com/builder?ship=16&rooms=2,2,82-5,2,6-8,2,5"
            result = api.run_battle(
                {
                    "data_cache": str(FIXTURES),
                    "seed": 12345,
                    "draft": {
                        "attacker": {
                            "builder_url": url,
                            "rooms": {
                                "5,2": {
                                    "power": 2,
                                    "ai": [{"condition": 1, "action": 21}],
                                }
                            },
                            "crew": [],
                        },
                        "defender": {
                            "builder_url": url,
                            "rooms": {},
                            "crew": [],
                        },
                    },
                }
            )
            self.assertTrue(result["ok"], result)
            report = json.loads((output / "report.json").read_text())
            mlz = next(
                room
                for room in report["attacker"]["rooms"]
                if room["short_name"] == "MLZ:1"
            )
            self.assertEqual(
                mlz["ai"][0]["action_name"], "Target Random Enemy Room"
            )

    def test_run_battle_writes_visualizer_and_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp)
            api = DesktopApi(
                output,
                {
                    "scenario": str(FIXTURES / "level4-scenario.json"),
                    "data_cache": str(FIXTURES),
                    "game_data": "",
                    "output": tmp,
                    "seed": "12345",
                },
            )
            result = api.run_battle(
                {
                    "scenario": str(FIXTURES / "level4-scenario.json"),
                    "data_cache": str(FIXTURES),
                    "game_data": "",
                    "seed": 12345,
                }
            )
            self.assertTrue(result["ok"], result)
            self.assertIn("attacker_won", str(result["summary"]))
            self.assertTrue((output / "visualizer.html").is_file())

    def test_server_serves_visualizer_with_cache_buster(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp)
            (output / "visualizer.html").write_text("visualizer", encoding="utf-8")
            server, url = start_control_server(
                output,
                {
                    "scenario": "scenarios/level4-smoke.json",
                    "data_cache": "data/cache",
                    "game_data": "",
                    "output": tmp,
                    "seed": "12345",
                },
            )
            try:
                body = urllib.request.urlopen(
                    f"{url}visualizer.html?v=1", timeout=5
                ).read().decode()
            finally:
                server.shutdown()
                server.server_close()
            self.assertEqual(body, "visualizer")


if __name__ == "__main__":
    unittest.main()
