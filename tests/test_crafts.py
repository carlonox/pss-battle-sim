import random
import shutil
import tempfile
import unittest
from pathlib import Path

from pss_sim.builder import build_ship
from pss_sim.crafts import (
    MAX_CRAFTS_PER_CARRIER,
    allowed_craft_designs,
    tick_crafts,
)
from pss_sim.data import DataStore
from pss_sim.mechanics.provisional import ProvisionalMechanics
from pss_sim.model import Craft, RoomOverride, ShipSpec

FIXTURES = Path(__file__).parent / "fixtures"
STORE = DataStore(FIXTURES)
MECHANICS = ProvisionalMechanics()
CATALOGS = (
    "rooms.json",
    "ships.json",
    "crew.json",
    "items.json",
    "missiles.json",
    "conditions.json",
    "actions.json",
)


def make_ship(rooms: str, side: str, power: dict[str, int] | None = None):
    overrides = {
        key: RoomOverride(power=value) for key, value in (power or {}).items()
    }
    return build_ship(
        ShipSpec(
            builder_url=f"https://pixyship.com/builder?ship=2&rooms={rooms}",
            room_overrides=overrides,
        ),
        STORE,
        side,
    )


def run_crafts(owner, enemy, frames: int, seed: int = 7):
    rng = random.Random(seed)
    events = []
    for frame in range(frames):
        events.extend(
            tick_crafts(owner, enemy, STORE, MECHANICS, frame, rng)
        )
    return events


class CraftDataTest(unittest.TestCase):
    def test_crafts_json_fixture_is_parsed(self):
        design = STORE.craft(1)
        self.assertEqual(design.name, "Interceptor Lv1")
        self.assertEqual(design.hp, 300)
        self.assertEqual(design.flight_speed, 7)
        self.assertEqual(design.attack_distance, 100)
        self.assertEqual(design.attack_range, 500)
        self.assertEqual(design.reload, 180)
        self.assertEqual(design.missile_design_id, 47)
        self.assertEqual(design.attack_type, "Fighter")
        self.assertEqual(design.target_type, "Single")
        self.assertEqual(design.pathing_type, "Attack")
        self.assertEqual(len(STORE.crafts()), 3)

    def test_craft_designs_xml_is_parsed_when_no_cache_file(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for name in CATALOGS:
            shutil.copy(FIXTURES / name, Path(tmp.name) / name)
        store = DataStore(Path(tmp.name), game_data_dir=FIXTURES / "game")
        design = store.craft(1)
        self.assertEqual(design.name, "Interceptor Lv1")
        self.assertEqual(design.hp, 300)
        self.assertEqual(store.craft(67).attack_type, "Kamikaze")

    def test_missile_craft_damage_falls_back_to_game_xml(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for name in CATALOGS:
            shutil.copy(FIXTURES / name, Path(tmp.name) / name)
        store = DataStore(Path(tmp.name), game_data_dir=FIXTURES / "game")
        self.assertEqual(store.missile(4).craft_damage, 50)
        self.assertEqual(STORE.missile(49).craft_damage, 100)


class CraftLaunchTest(unittest.TestCase):
    def test_launch_requires_power(self):
        carrier = make_ship("2,2,509", "attacker")
        enemy = make_ship("4,2,6", "defender")
        events = run_crafts(carrier, enemy, 300)
        self.assertEqual([e for e in events if e.type == "craft_launch"], [])
        self.assertEqual(carrier.crafts, [])

        carrier.rooms["attacker-0"].assigned_power = 2
        events = run_crafts(carrier, enemy, 300)
        launches = [e for e in events if e.type == "craft_launch"]
        self.assertEqual(len(launches), 2)
        self.assertEqual(launches[0].room, "attacker-0")
        self.assertEqual(launches[0].side, "attacker")
        self.assertEqual(len(carrier.crafts), 2)
        self.assertEqual(carrier.crafts[0].design.design_id, 41)
        self.assertEqual(carrier.crafts[0].design.name, "Scout Fighter Lv1")

    def test_live_craft_cap_is_enforced(self):
        carrier = make_ship("2,2,509", "attacker", {"2,2": 2})
        enemy = make_ship("4,2,6", "defender")
        run_crafts(carrier, enemy, 3000)
        self.assertEqual(len(carrier.crafts), MAX_CRAFTS_PER_CARRIER)

    def test_allowed_craft_filter_keeps_fighters_only(self):
        carrier = make_ship("2,2,509", "attacker")
        allowed = allowed_craft_designs(carrier.rooms["attacker-0"], STORE)
        self.assertEqual([design.design_id for design in allowed], [41])
        self.assertNotIn(67, [design.design_id for design in allowed])


class CraftFlightTest(unittest.TestCase):
    def test_craft_flies_to_attack_distance_and_damages_room(self):
        carrier = make_ship("2,2,509", "attacker", {"2,2": 2})
        defender = make_ship("4,2,6", "defender")
        carrier.rooms["attacker-0"].reload_remaining = 1
        target = defender.rooms["defender-0"]
        before = target.hp
        events = run_crafts(carrier, defender, 400)
        types = [event.type for event in events]
        self.assertIn("craft_launch", types)
        self.assertIn("craft_attack", types)
        self.assertIn("craft_hit", types)
        self.assertLess(target.hp, before)
        for event in events:
            if event.type == "craft_attack":
                self.assertLessEqual(
                    int(event.data["distance"]), 500
                )
        self.assertEqual(
            carrier.crafts[0].distance,
            carrier.crafts[0].design.attack_distance + 50,
        )
        hit = next(event for event in events if event.type == "craft_hit")
        self.assertIn("craft", hit.data)


class AntiCraftTest(unittest.TestCase):
    def test_aa_damages_and_destroys_craft_on_reload(self):
        attacker = make_ship("2,2,509", "attacker")
        defender = make_ship("4,2,156", "defender", {"4,2": 2})
        defender.rooms["defender-0"].reload_remaining = 1
        craft = Craft(
            instance_id="attacker-craft-test",
            side="attacker",
            design=STORE.craft(1),
            carrier_room="attacker-0",
            hp=300,
            distance=100,
        )
        attacker.crafts.append(craft)
        events = run_crafts(defender, attacker, 300)
        aa_hits = [event for event in events if event.type == "aa_fire"]
        self.assertEqual(len(aa_hits), 3)
        self.assertEqual(aa_hits[0].room, "defender-0")
        self.assertIn("craft_destroyed", [event.type for event in events])
        self.assertEqual(attacker.crafts, [])

    def test_craft_damages_shield_before_room(self):
        carrier = make_ship("2,2,509", "attacker")
        defender = make_ship("4,2,6", "defender", {"4,2": 2})
        defender.shield = 300
        defender.shield_max = 300
        target = defender.rooms["defender-0"]
        before = target.hp
        carrier.crafts.append(
            Craft(
                instance_id="attacker-craft-shield",
                side="attacker",
                design=STORE.craft(41),
                carrier_room="attacker-0",
                hp=300,
                distance=200,
                target_room="defender-0",
            )
        )
        run_crafts(carrier, defender, 200)
        self.assertLess(defender.shield, 300)
        self.assertEqual(target.hp, before)

    def test_craft_keeps_firing_at_destroyed_last_target(self):
        carrier = make_ship("2,2,509", "attacker")
        defender = make_ship("4,2,6", "defender")
        carrier.rooms["attacker-0"].assigned_power = 2
        target = defender.rooms["defender-0"]
        target.hp = 0
        carrier.crafts.append(
            Craft(
                instance_id="attacker-craft-stubborn",
                side="attacker",
                design=STORE.craft(41),
                carrier_room="attacker-0",
                hp=300,
                distance=200,
                target_room="defender-0",
            )
        )
        hull_before = defender.hull
        events = run_crafts(carrier, defender, 500)
        self.assertIn("craft_hit", [event.type for event in events])
        self.assertLess(defender.hull, hull_before)

    def test_aa_holds_fire_when_craft_is_out_of_range(self):
        attacker = make_ship("2,2,509", "attacker")
        defender = make_ship("4,2,156", "defender", {"4,2": 2})
        defender.rooms["defender-0"].reload_remaining = 1
        attacker.crafts.append(
            Craft(
                instance_id="attacker-craft-far",
                side="attacker",
                design=STORE.craft(1),
                carrier_room="attacker-0",
                hp=300,
                distance=500,
            )
        )
        events = run_crafts(defender, attacker, 200)
        self.assertEqual([event for event in events if event.type == "aa_fire"], [])
        self.assertEqual(len(attacker.crafts), 1)


if __name__ == "__main__":
    unittest.main()
