import unittest
from pathlib import Path

from pss_sim.abilities import use_ability
from pss_sim.crew_stats import resolve_crew_stats
from pss_sim.data import DataStore
from pss_sim.model import Crew, CrewDesign, Hull, Room, RoomDesign, Ship

FIXTURES = Path(__file__).parent / "fixtures"
STORE = DataStore(FIXTURES)


def make_design() -> RoomDesign:
    return RoomDesign(
        design_id=1,
        name="Test",
        short_name="TST:1",
        room_type="Laser",
        level=1,
        width=1,
        height=1,
        power_use=2,
        power_gen=0,
        hp=200,
        capacity=0,
        default_defence_bonus=0,
        reload_frames=200,
        system_damage=0,
        hull_damage=0,
        shield_damage=0,
        character_damage=0,
        direct_system_damage=0,
        volley=0,
        volley_delay_frames=0,
        min_ship_level=1,
    )


def make_room(
    hp: int = 100,
    hp_max: int = 300,
    instance_id: str = "A-0",
) -> Room:
    return Room(
        instance_id=instance_id,
        design=make_design(),
        x=0,
        y=0,
        hp_max=hp_max,
        hp=hp,
        assigned_power=2,
        reload_remaining=200,
        target_instance_id=None,
        ai=[],
    )


def make_crew(
    ability_type: int = 5,
    ability: int = 100,
    room: str = "A-0",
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
        ai=[],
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


def make_ship(rooms: list[Room], crew: list[Crew]) -> Ship:
    hull = Hull(1, "Test", 1, 10, 10, "1" * 100, 1000)
    return Ship(
        side="attacker",
        hull_design=hull,
        rooms={room.instance_id: room for room in rooms},
        crew=crew,
        hull_max=1000,
        hull=1000,
        shield_max=0,
        shield=0,
        room_graph={},
    )


class AbilitiesTest(unittest.TestCase):
    def test_heal_room_ability_restores_target_room_hp(self):
        room = make_room(hp=100, hp_max=300)
        crew = make_crew(ability_type=5, ability=1)
        ship = make_ship([room], [crew])
        events = use_ability(crew, ship, make_ship([], []), 0)
        self.assertEqual(room.hp, 200)
        self.assertTrue(crew.ability_used)
        self.assertEqual(events[0].type, "crew_ability")

    def test_system_hack_slows_only_the_room_the_crew_occupies(self):
        own = make_room(instance_id="A-0", hp=300, hp_max=300)
        enemy_room = make_room(instance_id="B-0", hp=300, hp_max=300)
        enemy_room.reload_remaining = 100
        crew = make_crew(ability_type=4, ability=240)
        crew.on_enemy_ship = True
        crew.room_instance_id = "B-0"
        ship = make_ship([own], [crew])
        events = use_ability(crew, ship, make_ship([enemy_room], []), 0)
        self.assertEqual(enemy_room.reload_remaining, 340)
        self.assertEqual(events[0].type, "crew_ability")
        self.assertEqual(events[0].room, "B-0")
        self.assertTrue(crew.ability_used)

    def test_system_hack_requires_boarding(self):
        own = make_room(instance_id="A-0", hp=300, hp_max=300)
        enemy_room = make_room(instance_id="B-0", hp=300, hp_max=300)
        crew = make_crew(ability_type=4, ability=240)
        crew.room_instance_id = "B-0"
        ship = make_ship([own], [crew])
        self.assertEqual(
            use_ability(crew, ship, make_ship([enemy_room], []), 0), []
        )
        self.assertFalse(crew.ability_used)

    def test_rush_ability_deducts_reload(self):
        room = make_room(hp=300, hp_max=300)
        room.reload_remaining = 200
        crew = make_crew(ability_type=3, ability=50)
        ship = make_ship([room], [crew])
        use_ability(crew, ship, make_ship([], []), 0)
        self.assertEqual(room.reload_remaining, 150)

    def test_unsupported_ability_is_logged_and_consumed(self):
        room = make_room()
        crew = make_crew(ability_type=13, ability=0)
        ship = make_ship([room], [crew])
        events = use_ability(crew, ship, make_ship([], []), 0)
        self.assertEqual(events[0].type, "ability_unsupported")
        self.assertTrue(crew.ability_used)

    def test_ability_requires_crew_in_the_target_room(self):
        room = make_room()
        other = make_room(instance_id="A-1")
        crew = make_crew(ability_type=5, ability=1)
        crew.target_room_instance_id = "A-1"
        ship = make_ship([room, other], [crew])
        self.assertEqual(use_ability(crew, ship, make_ship([], []), 0), [])
        self.assertFalse(crew.ability_used)

    def test_ability_does_not_fire_twice(self):
        room = make_room()
        crew = make_crew(ability_type=5, ability=1)
        crew.ability_used = True
        ship = make_ship([room], [crew])
        self.assertEqual(use_ability(crew, ship, make_ship([], []), 0), [])

    def test_crew_ability_value_is_raw(self):
        stats = resolve_crew_stats(STORE.crew(1), 1, [], STORE)
        self.assertEqual(stats.ability, 240)


if __name__ == "__main__":
    unittest.main()
