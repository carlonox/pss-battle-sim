import unittest

from pss_sim.builder import build_room_graph
from pss_sim.crew import shortest_path, tick_crew, tick_medical
from pss_sim.mechanics.provisional import ProvisionalMechanics
from pathlib import Path

from pss_sim.data import DataStore
from pss_sim.model import Crew, CrewDesign, Hull, Room, RoomDesign, Ship

MECHANICS = ProvisionalMechanics()


def make_design(room_type: str = "Laser", width: int = 2, height: int = 2, healing: int = 0, cooldown_frames: int = 0) -> RoomDesign:
    return RoomDesign(
        design_id=1,
        name="Test",
        short_name="TST:1",
        room_type=room_type,
        level=1,
        width=width,
        height=height,
        power_use=2,
        power_gen=0,
        hp=200,
        capacity=0,
        default_defence_bonus=0,
        reload_frames=0,
        system_damage=0,
        hull_damage=0,
        shield_damage=0,
        character_damage=0,
        direct_system_damage=0,
        volley=0,
        volley_delay_frames=0,
        min_ship_level=1,
        healing=healing,
        cooldown_frames=cooldown_frames,
    )


def make_room(
    instance_id: str,
    x: int = 0,
    y: int = 0,
    room_type: str = "Laser",
    width: int = 2,
    height: int = 2,
    hp: int = 300,
    hp_max: int = 300,
    healing: int = 0,
    cooldown_frames: int = 0,
) -> Room:
    design = make_design(room_type=room_type, width=width, height=height, healing=healing, cooldown_frames=cooldown_frames)
    return Room(
        instance_id=instance_id,
        design=design,
        x=x,
        y=y,
        hp_max=hp_max,
        hp=hp,
        assigned_power=2,
        reload_remaining=0,
        target_instance_id=None,
        ai=[],
    )


def make_crew(
    room: str = "A-0",
    repair: int = 50,
    target: str | None = None,
) -> Crew:
    design = CrewDesign(
        design_id=1,
        name="Tester",
        max_level=40,
        hp=(100, 100),
        attack=(10, 10),
        repair=(repair, repair),
        weapon=(0, 0),
        science=(0, 0),
        pilot=(0, 0),
        engine=(0, 0),
        ability=(0, 0),
        ability_type=0,
        fire_resist=0,
    )
    return Crew(
        instance_id="C-0",
        design=design,
        level=1,
        hp_max=100,
        hp=100,
        room_instance_id=room,
        target_room_instance_id=target,
        ai=[],
        attack=10,
        repair=repair,
        weapon=0,
        science=0,
        pilot=0,
        engine=0,
        ability=0,
        ability_type=0,
        fire_resist=0,
    )


def make_ship(
    rooms: list[Room],
    crew: list[Crew] | None = None,
) -> Ship:
    hull = Hull(1, "Test", 1, 10, 10, "1" * 100, 1000)
    room_map = {room.instance_id: room for room in rooms}
    return Ship(
        side="attacker",
        hull_design=hull,
        rooms=room_map,
        crew=list(crew or []),
        hull_max=1000,
        hull=1000,
        shield_max=0,
        shield=0,
        room_graph=build_room_graph(room_map),
    )


class CrewTest(unittest.TestCase):
    def test_side_by_side_rooms_are_connected(self):
        left = make_room("A-0", x=3, y=4)
        right = make_room("A-1", x=5, y=4)
        graph = build_room_graph({"A-0": left, "A-1": right})
        self.assertIn("A-1", graph["A-0"])

    def test_lift_connects_floors_but_vents_do_not(self):
        lower = make_room("A-1", x=0, y=0, room_type="Lift", width=1, height=1)
        upper = make_room("A-2", x=0, y=1, room_type="Lift", width=1, height=1)
        vent = make_room("A-3", x=0, y=2, room_type="Vent", width=1, height=1)
        graph = build_room_graph({"A-1": lower, "A-2": upper, "A-3": vent})
        self.assertIn("A-2", graph["A-1"])
        self.assertNotIn("A-3", graph["A-2"])

    def test_repair_increases_hp_but_not_above_max(self):
        room = make_room("A-0", hp=100, hp_max=300)
        crew = make_crew(room="A-0", repair=50)
        ship = make_ship([room], [crew])
        tick_crew(ship, MECHANICS, 0)
        self.assertEqual(room.hp, 150)
        for frame in range(1, 40):
            tick_crew(ship, MECHANICS, frame)
        self.assertEqual(room.hp, 150)
        tick_crew(ship, MECHANICS, 40)
        self.assertEqual(room.hp, 200)

    def test_medical_room_heals_crew_on_cooldown(self):
        room = make_room("A-0", room_type="Medical", healing=30, cooldown_frames=20)
        crew = make_crew(room="A-0")
        crew.hp = 50
        ship = make_ship([room], [crew])
        tick_medical(ship, 0)
        self.assertEqual(crew.hp, 80)
        for frame in range(1, 20):
            tick_medical(ship, frame)
        self.assertEqual(crew.hp, 80)
        tick_medical(ship, 20)
        self.assertEqual(crew.hp, 100)

    def test_wc_data_has_healing_and_half_second_cooldown(self):
        store = DataStore(Path(__file__).parent / "fixtures")
        wc = store.room(421)
        self.assertEqual((wc.room_type, wc.healing, wc.cooldown_frames), ("Medical", 30, 20))

    def test_unreachable_target_is_not_moved_to(self):
        room = make_room("A-0")
        crew = make_crew(room="A-0", target="A-9")
        ship = make_ship([room], [crew])
        events = tick_crew(ship, MECHANICS, 0)
        self.assertEqual(events, [])

    def test_shortest_path_walks_the_room_graph(self):
        graph = {"A-0": {"A-1"}, "A-1": {"A-0", "A-2"}, "A-2": {"A-1"}}
        self.assertEqual(shortest_path(graph, "A-0", "A-2"), ["A-0", "A-1", "A-2"])


if __name__ == "__main__":
    unittest.main()
