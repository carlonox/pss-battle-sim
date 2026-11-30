import unittest
from pathlib import Path

from pss_sim.builder import (
    BuilderError,
    LayoutError,
    RoomPlacement,
    build_ship,
    parse_builder_url,
)
from pss_sim.data import DataStore
from pss_sim.model import ShipSpec

FIXTURES = Path(__file__).parent / "fixtures"
STORE = DataStore(FIXTURES)


def make_ship_spec(url: str) -> ShipSpec:
    return ShipSpec(builder_url=url)


class BuilderTest(unittest.TestCase):
    def test_parses_ship_and_room_placements(self):
        parsed = parse_builder_url(
            "https://pixyship.com/builder?ship=2&rooms=3,4,6-5,4,6"
        )
        self.assertEqual(parsed.hull_id, 2)
        self.assertEqual(parsed.placements[0], RoomPlacement(3, 4, 6))

    def test_unknown_room_design_names_the_id(self):
        spec = make_ship_spec("https://pixyship.com/builder?ship=2&rooms=3,4,999999")
        with self.assertRaises(BuilderError) as ctx:
            build_ship(spec, STORE, "attacker")
        self.assertIn("999999", str(ctx.exception))

    def test_overlapping_rooms_raise_layout_error(self):
        spec = make_ship_spec("https://pixyship.com/builder?ship=2&rooms=3,4,6-4,4,6")
        with self.assertRaises(LayoutError):
            build_ship(spec, STORE, "attacker")

    def test_room_outside_hull_raises_layout_error(self):
        spec = make_ship_spec("https://pixyship.com/builder?ship=2&rooms=15,8,6")
        with self.assertRaises(LayoutError):
            build_ship(spec, STORE, "attacker")

    def test_shield_max_comes_from_shield_room_capacity(self):
        spec = make_ship_spec("https://pixyship.com/builder?ship=2&rooms=3,4,8")
        ship = build_ship(spec, STORE, "attacker")
        self.assertEqual(ship.shield_max, 200)
        self.assertEqual(ship.shield, 200)

    def test_floor_adjacent_rooms_share_an_edge(self):
        spec = make_ship_spec(
            "https://pixyship.com/builder?ship=2&rooms=3,4,6-5,4,6"
        )
        ship = build_ship(spec, STORE, "attacker")
        self.assertIn("attacker-1", ship.room_graph["attacker-0"])


if __name__ == "__main__":
    unittest.main()
