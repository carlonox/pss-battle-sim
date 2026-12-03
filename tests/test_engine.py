import random
import unittest
from dataclasses import replace
from pathlib import Path

from pss_sim.builder import build_ship
from pss_sim.data import DataStore
from pss_sim.engine import BattleEngine, launch_missile, tick_missiles
from pss_sim.mechanics.provisional import ProvisionalMechanics
from pss_sim.model import AICommand, RoomOverride, ShipSpec
from pss_sim.scenario import Scenario as ScenarioRecord

FIXTURES = Path(__file__).parent / "fixtures"
STORE = DataStore(FIXTURES)
MECHANICS = ProvisionalMechanics()


def make_scenario(
    attacker_rooms: str,
    defender_rooms: str,
    attacker_overrides: dict[str, RoomOverride] | None = None,
    defender_overrides: dict[str, RoomOverride] | None = None,
    max_frames: int = 7200,
    seed: int = 7,
) -> ScenarioRecord:
    return ScenarioRecord(
        seed=seed,
        max_frames=max_frames,
        attacker=ShipSpec(
            builder_url=(
                "https://pixyship.com/builder?ship=2&rooms=" + attacker_rooms
            ),
            room_overrides=attacker_overrides or {},
        ),
        defender=ShipSpec(
            builder_url=(
                "https://pixyship.com/builder?ship=2&rooms=" + defender_rooms
            ),
            room_overrides=defender_overrides or {},
        ),
    )


def laser_scenario(max_frames: int = 7200, seed: int = 7) -> ScenarioRecord:
    return make_scenario(
        "3,4,6-3,2,5",
        "3,4,8-3,2,5",
        attacker_overrides={
            "3,4": RoomOverride(power=2, ai=[AICommand(1, 6)]),
        },
        max_frames=max_frames,
        seed=seed,
    )


def no_weapons_scenario() -> ScenarioRecord:
    return make_scenario("3,2,5", "3,2,5", max_frames=100)


class FixedMechanics(ProvisionalMechanics):
    def __init__(self, dodge_chance: int) -> None:
        self._dodge_chance = dodge_chance

    def missile_dodge_chance(self, ship) -> int:
        return self._dodge_chance


class EngineTest(unittest.TestCase):
    def test_laser_destroys_unarmed_ship(self):
        result = BattleEngine(laser_scenario(), STORE).run()
        self.assertEqual(result.outcome, "attacker_won")
        self.assertEqual(result.defender.hull, 0)

    def test_timeout_is_a_draw(self):
        result = BattleEngine(no_weapons_scenario(), STORE).run()
        self.assertEqual(result.outcome, "draw")

    def test_same_seed_produces_identical_result(self):
        a = BattleEngine(laser_scenario(seed=7), STORE).run()
        b = BattleEngine(laser_scenario(seed=7), STORE).run()
        self.assertEqual(a, b)

    def test_hp_never_goes_negative(self):
        result = BattleEngine(laser_scenario(), STORE).run()
        self.assertGreaterEqual(result.defender.hull, 0)
        self.assertGreaterEqual(result.defender.shield, 0)

    def test_missile_launch_creates_flight_event(self):
        attacker = build_ship(
            ShipSpec(
                builder_url=(
                    "https://pixyship.com/builder?ship=2&rooms="
                    "3,4,9-3,2,5-5,2,5"
                )
            ),
            STORE,
            "attacker",
        )
        defender = build_ship(
            ShipSpec(
                builder_url="https://pixyship.com/builder?ship=2&rooms=3,2,5"
            ),
            STORE,
            "defender",
        )
        room = attacker.rooms["attacker-0"]
        flight = launch_missile(attacker, defender, room, STORE.missile(4))
        self.assertGreaterEqual(flight.remaining_frames, 105)
        self.assertLessEqual(flight.remaining_frames, 120)
        self.assertEqual(flight.side, "attacker")

    def test_missile_applies_damage_after_flight(self):
        attacker = build_ship(
            ShipSpec(
                builder_url=(
                    "https://pixyship.com/builder?ship=2&rooms="
                    "3,4,9-3,2,5-5,2,5"
                )
            ),
            STORE,
            "attacker",
        )
        defender = build_ship(
            ShipSpec(
                builder_url="https://pixyship.com/builder?ship=2&rooms=3,2,5"
            ),
            STORE,
            "defender",
        )
        room = attacker.rooms["attacker-0"]
        target = defender.rooms["defender-0"]
        before = target.hp
        flight = launch_missile(attacker, defender, room, STORE.missile(4))
        events = []
        for _ in range(flight.remaining_frames):
            events = tick_missiles(
                attacker, defender, MECHANICS, 0, random.Random(7)
            )
        self.assertIn("missile_hit", [event.type for event in events])
        self.assertLess(target.hp, before)

    def test_shield_room_recharges_in_weapon_tick(self):
        ship = build_ship(
            ShipSpec(
                builder_url="https://pixyship.com/builder?ship=2&rooms=3,4,8-3,2,5"
            ),
            STORE,
            "defender",
        )
        shield_room = ship.rooms["defender-0"]
        shield_room.assigned_power = 2
        shield_room.reload_remaining = 0
        ship.shield = 0
        enemy = build_ship(
            ShipSpec(
                builder_url="https://pixyship.com/builder?ship=2&rooms=3,2,5"
            ),
            STORE,
            "attacker",
        )
        engine = BattleEngine(laser_scenario(), STORE)
        events = engine._tick_weapons(ship, enemy, 0, random.Random(7))
        self.assertEqual(ship.shield, 100)
        self.assertIn("shield_recharge", [event.type for event in events])

    def test_missile_hits_hull_when_no_rooms_are_alive(self):
        attacker = build_ship(
            ShipSpec(
                builder_url=(
                    "https://pixyship.com/builder?ship=2&rooms="
                    "3,4,9-3,2,5-5,2,5"
                )
            ),
            STORE,
            "attacker",
        )
        defender = build_ship(
            ShipSpec(
                builder_url="https://pixyship.com/builder?ship=2&rooms=3,2,5"
            ),
            STORE,
            "defender",
        )
        for room in defender.rooms.values():
            room.hp = 0
        defender.hull = 400
        flight = launch_missile(
            attacker, defender, attacker.rooms["attacker-0"], STORE.missile(4)
        )
        events = []
        for _ in range(flight.remaining_frames):
            events = tick_missiles(
                attacker, defender, MECHANICS, 0, random.Random(7)
            )
        self.assertLess(defender.hull, 400)
        self.assertIn("missile_hit", [event.type for event in events])

    def test_volley_fires_multiple_shots(self):
        attacker = build_ship(
            ShipSpec(
                builder_url="https://pixyship.com/builder?ship=2&rooms=3,4,6-3,2,5"
            ),
            STORE,
            "attacker",
        )
        defender = build_ship(
            ShipSpec(
                builder_url="https://pixyship.com/builder?ship=2&rooms=3,2,5"
            ),
            STORE,
            "defender",
        )
        room = attacker.rooms["attacker-0"]
        room.design = replace(
            room.design,
            reload_frames=100,
            volley=3,
            volley_delay_frames=5,
        )
        room.assigned_power = 2
        room.reload_remaining = 100
        engine = BattleEngine(laser_scenario(), STORE)
        events = []
        for frame in range(120):
            events.extend(
                engine._tick_weapons(
                    attacker, defender, frame, random.Random(7)
                )
            )
        shots = [event for event in events if event.type == "weapon_fire"]
        self.assertEqual(len(shots), 3)

    def test_missile_dodge_is_seeded_and_can_skip_damage(self):
        attacker = build_ship(
            ShipSpec(
                builder_url=(
                    "https://pixyship.com/builder?ship=2&rooms="
                    "3,4,9-3,2,5-5,2,5"
                )
            ),
            STORE,
            "attacker",
        )
        defender = build_ship(
            ShipSpec(
                builder_url="https://pixyship.com/builder?ship=2&rooms=3,2,5"
            ),
            STORE,
            "defender",
        )
        room = attacker.rooms["attacker-0"]
        target = defender.rooms["defender-0"]
        before = target.hp
        flight = launch_missile(attacker, defender, room, STORE.missile(4))
        events = []
        for _ in range(flight.remaining_frames):
            events = tick_missiles(
                attacker, defender, FixedMechanics(10000), 0, random.Random(7)
            )
        self.assertIn("missile_dodged", [event.type for event in events])
        self.assertEqual(target.hp, before)


if __name__ == "__main__":
    unittest.main()
