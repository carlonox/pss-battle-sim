import random
import unittest
from pathlib import Path

from pss_sim.ai import (
    AIContext,
    choose_friendly_target,
    choose_target,
    process_room_ai,
    process_ship_ai,
)
from pss_sim.data import DataStore
from pss_sim.model import AICommand, Crew, CrewDesign, Hull, Room, RoomDesign, Ship

FIXTURES = Path(__file__).parent / "fixtures"
STORE = DataStore(FIXTURES)


def make_design(room_type: str = "Laser", power_use: int = 3) -> RoomDesign:
    return RoomDesign(
        design_id=1,
        name="Test",
        short_name="TST:1",
        room_type=room_type,
        level=1,
        width=1,
        height=1,
        power_use=power_use,
        power_gen=0,
        hp=power_use * 100,
        capacity=0,
        default_defence_bonus=0,
        reload_frames=100,
        system_damage=100,
        hull_damage=0,
        shield_damage=100,
        character_damage=0,
        direct_system_damage=0,
        volley=1,
        volley_delay_frames=0,
        min_ship_level=1,
    )


def make_room(instance_id: str, room_type: str = "Laser") -> Room:
    design = make_design(room_type=room_type)
    return Room(
        instance_id=instance_id,
        design=design,
        x=0,
        y=0,
        hp_max=300,
        hp=300,
        assigned_power=0,
        reload_remaining=100,
        target_instance_id=None,
        ai=[],
    )


def make_ship(
    rooms: list[Room],
    side: str = "attacker",
    crew: list[Crew] | None = None,
    graph: dict[str, set[str]] | None = None,
) -> Ship:
    hull = Hull(1, "Test", 1, 1, 1, "1", 1000)
    return Ship(
        side=side,
        hull_design=hull,
        rooms={room.instance_id: room for room in rooms},
        crew=list(crew or []),
        hull_max=1000,
        hull=1000,
        shield_max=0,
        shield=0,
        room_graph=graph or {},
    )


def make_crew(
    room: str = "A-0",
    ability_type: int = 5,
    ability: int = 1,
    ai: list[AICommand] | None = None,
) -> Crew:
    design = CrewDesign(
        design_id=1,
        name="Tester",
        max_level=40,
        hp=(100, 100),
        attack=(10, 10),
        repair=(10, 10),
        weapon=(0, 0),
        science=(0, 0),
        pilot=(0, 0),
        engine=(0, 0),
        ability=(ability, ability),
        ability_type=ability_type,
        fire_resist=0,
    )
    return Crew(
        instance_id="C-0",
        design=design,
        level=1,
        hp_max=100,
        hp=100,
        room_instance_id=room,
        target_room_instance_id=room,
        ai=list(ai or []),
        attack=10,
        repair=10,
        weapon=0,
        science=0,
        pilot=0,
        engine=0,
        ability=ability,
        ability_type=ability_type,
        fire_resist=0,
    )


class AITest(unittest.TestCase):
    def setUp(self):
        self.room = make_room("A-0")
        self.enemy_room = make_room("B-0", "Shield")
        self.ship = make_ship([self.room])
        self.enemy = make_ship([self.enemy_room], side="defender")
        self.ctx = AIContext(
            data=STORE,
            ship=self.ship,
            enemy=self.enemy,
            frame=0,
            rng=random.Random(7),
        )

    def test_power_action_precedes_targeting(self):
        commands = [AICommand(1, 3), AICommand(1, 6)]
        events = process_room_ai(self.room, self.enemy, commands, self.ctx)
        self.assertEqual(events[0].type, "power_change")

    def test_only_one_action_per_type_per_frame(self):
        commands = [AICommand(1, 3), AICommand(1, 3)]
        events = process_room_ai(self.room, self.enemy, commands, self.ctx)
        self.assertEqual(len([e for e in events if e.type == "power_change"]), 1)

    def test_unsupported_condition_is_skipped_once(self):
        commands = [AICommand(999999, 3)]
        events = process_room_ai(self.room, self.enemy, commands, self.ctx)
        self.assertEqual([event.type for event in events], ["ai_unsupported"])
        again = process_room_ai(self.room, self.enemy, commands, self.ctx)
        self.assertEqual(again, [])

    def test_random_target_skips_indestructible_rooms(self):
        command = make_room("C-0", "Command")
        lift = make_room("C-1", "Lift")
        laser = make_room("C-2", "Laser")
        chosen = choose_target([command, lift, laser], "Any", self.ctx)
        self.assertEqual(chosen, "C-2")

    def test_same_random_target_for_same_category_in_one_frame(self):
        room_a = make_room("C-0", "Laser")
        room_b = make_room("C-1", "Laser")
        first = choose_target([room_a, room_b], "Laser", self.ctx)
        second = choose_target([room_a, room_b], "Laser", self.ctx)
        self.assertEqual(first, second)

    def test_quantum_gate_is_unsupported_at_python_1(self):
        commands = [AICommand(1, 86), AICommand(1, 6)]
        events = process_room_ai(self.room, self.enemy, commands, self.ctx)
        self.assertNotIn("ai_skip", [event.type for event in events])
        self.assertIn("ai_unsupported", [event.type for event in events])
        self.assertIn("target_change", [event.type for event in events])

    def test_quantum_special_gate_is_unsupported_at_python_1(self):
        room = make_room("A-0")
        room.hp = 100
        crew = make_crew(ai=[AICommand(1, 88), AICommand(1, 34)])
        ship = make_ship([room], crew=[crew])
        events = process_ship_ai(ship, self.enemy, 0, STORE, random.Random(7))
        self.assertNotIn("ai_skip", [event.type for event in events])
        self.assertTrue(crew.ability_used)

    def test_python_1_current_hp_condition_is_supported(self):
        self.room.hp = 100
        events = process_room_ai(
            self.room, self.enemy, [AICommand(53, 3)], self.ctx
        )
        self.assertEqual([event.type for event in events], ["power_change"])

    def test_python_2_condition_is_unsupported(self):
        events = process_room_ai(
            self.room, self.enemy, [AICommand(54, 3)], self.ctx
        )
        self.assertEqual([event.type for event in events], ["ai_unsupported"])

    def test_crew_ai_uses_ability_when_condition_is_true(self):
        room = make_room("A-0")
        room.hp = 100
        crew = make_crew(ai=[AICommand(1, 34)])
        ship = make_ship([room], crew=[crew])
        events = process_ship_ai(ship, self.enemy, 0, STORE, random.Random(7))
        self.assertEqual(room.hp, 200)
        self.assertTrue(crew.ability_used)
        self.assertIn("crew_ability", [event.type for event in events])

    def test_crew_ai_targets_the_damaged_room(self):
        full = make_room("A-0")
        damaged = make_room("A-1")
        damaged.hp = 100
        crew = make_crew(ai=[AICommand(33, 29)])
        ship = make_ship(
            [full, damaged],
            crew=[crew],
            graph={"A-0": {"A-1"}, "A-1": {"A-0"}},
        )
        process_ship_ai(ship, self.enemy, 0, STORE, random.Random(7))
        self.assertEqual(crew.target_room_instance_id, "A-1")

    def test_crew_ai_can_target_destroyed_room_for_repair(self):
        destroyed = make_room("A-0")
        destroyed.hp = 0
        other = make_room("A-1")
        crew = make_crew("A-1", ai=[AICommand(33, 29)])
        ship = make_ship(
            [destroyed, other],
            crew=[crew],
            graph={"A-0": {"A-1"}, "A-1": {"A-0"}},
        )
        process_ship_ai(ship, self.enemy, 0, STORE, random.Random(7))
        self.assertEqual(crew.target_room_instance_id, "A-0")

    def test_crew_ability_precedes_target_assignment(self):
        room = make_room("A-0")
        room.hp = 100
        crew = make_crew(
            ai=[AICommand(1, 21), AICommand(1, 34)],
        )
        crew.ability_type = 5
        ship = make_ship([room], crew=[crew])
        events = process_ship_ai(ship, self.enemy, 0, STORE, random.Random(7))
        self.assertIn("crew_ability", [event.type for event in events])
        self.assertTrue(crew.ability_used)

    def test_crew_enemy_target_requires_a_teleporter(self):
        room = make_room("A-0", "Laser")
        crew = make_crew("A-0", ai=[AICommand(1, 21)])
        ship = make_ship([room], crew=[crew])
        process_ship_ai(ship, self.enemy, 0, STORE, random.Random(7))
        self.assertEqual(crew.target_room_instance_id, "A-0")

    def test_do_not_use_special_power_skips_ability(self):
        room = make_room("A-0")
        room.hp = 100
        crew = make_crew(ai=[AICommand(1, 58)])
        ship = make_ship([room], crew=[crew])
        events = process_ship_ai(ship, self.enemy, 0, STORE, random.Random(7))
        self.assertEqual(room.hp, 100)
        self.assertFalse(crew.ability_used)
        self.assertNotIn("crew_ability", [event.type for event in events])

    def test_target_origin_room_uses_the_starting_room(self):
        start = make_room("A-0")
        current = make_room("A-1")
        crew = make_crew("A-0")
        crew.room_instance_id = "A-1"
        crew.initial_room_instance_id = "A-0"
        ship = make_ship([start, current], crew=[crew])
        self.assertEqual(choose_friendly_target(ship, crew, "Origin", self.ctx), "A-0")

    def test_random_targets_share_one_cached_choice(self):
        rooms = [make_room("A-0"), make_room("A-1")]
        calls = []
        self.ctx.rng = type("Rng", (), {"choice": lambda _self, seq: calls.append(1) or seq[0]})()
        first = choose_target(rooms, "Any", self.ctx)
        second = choose_target(rooms, "Any", self.ctx)
        self.assertEqual(first, second)
        self.assertEqual(len(calls), 1)

    def test_crew_ai_unsupported_condition_is_safe(self):
        crew = make_crew(ai=[AICommand(999999, 34)])
        ship = make_ship([make_room("A-0")], crew=[crew])
        events = process_ship_ai(ship, self.enemy, 0, STORE, random.Random(7))
        self.assertEqual([event.type for event in events], ["ai_unsupported"])
        self.assertFalse(crew.ability_used)


if __name__ == "__main__":
    unittest.main()
