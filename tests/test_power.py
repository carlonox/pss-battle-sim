import unittest

from pss_sim.model import Hull, Room, RoomDesign, Ship, room_hp_max
from pss_sim.power import allocate_power, max_usable_power


def make_design(
    power_use: int = 0,
    power_gen: int = 0,
    default_defence_bonus: int = 0,
) -> RoomDesign:
    return RoomDesign(
        design_id=1,
        name="Test",
        short_name="TST:1",
        room_type="Reactor" if power_gen else "Laser",
        level=1,
        width=1,
        height=1,
        power_use=power_use,
        power_gen=power_gen,
        hp=power_use * 100,
        capacity=0,
        default_defence_bonus=default_defence_bonus,
        reload_frames=0,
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
    instance_id: str,
    design: RoomDesign,
    hp: int,
    assigned_power: int = 0,
) -> Room:
    return Room(
        instance_id=instance_id,
        design=design,
        x=0,
        y=0,
        hp_max=room_hp_max(design),
        hp=hp,
        assigned_power=assigned_power,
        desired_power=assigned_power,
        reload_remaining=0,
        target_instance_id=None,
        ai=[],
    )


def make_ship(reactor: int = 0, rooms: list[Room] | None = None) -> Ship:
    all_rooms = list(rooms or [])
    if reactor:
        all_rooms.insert(
            0,
            make_room("R-0", make_design(power_gen=reactor), reactor * 100),
        )
    hull = Hull(1, "Test", 1, 1, 1, "1", 100)
    return Ship(
        side="attacker",
        hull_design=hull,
        rooms={room.instance_id: room for room in all_rooms},
        crew=[],
        hull_max=100,
        hull=100,
        shield_max=0,
        shield=0,
        room_graph={},
    )


class PowerTest(unittest.TestCase):
    def test_damaged_room_cannot_use_more_power_than_hp(self):
        ship = make_ship(
            reactor=3,
            rooms=[make_room("A-0", make_design(power_use=3), 250, 3)],
        )
        allocate_power(ship)
        self.assertEqual(ship.rooms["A-0"].assigned_power, 2)
        self.assertEqual(max_usable_power(ship.rooms["A-0"]), 2)

    def test_non_powered_room_gets_defence_bonus_not_zero_hp(self):
        design = make_design(power_use=0, power_gen=0, default_defence_bonus=40000)
        self.assertEqual(room_hp_max(design), 40000)

    def test_zero_defence_room_gets_base_hp(self):
        design = make_design(power_use=0, power_gen=0, default_defence_bonus=0)
        self.assertEqual(room_hp_max(design), 100)

    def test_power_reallocates_when_a_room_is_destroyed_and_repaired(self):
        reactor = make_room("R-0", make_design(power_gen=2), 200)
        first = make_room("A-0", make_design(power_use=2), 200, 2)
        second = make_room("A-1", make_design(power_use=2), 200, 2)
        shipping = make_ship(rooms=[reactor, first, second])
        allocate_power(shipping)
        first.hp = 0
        allocate_power(shipping)
        self.assertEqual(first.assigned_power, 0)
        self.assertGreater(second.assigned_power, 0)
        first.hp = 200
        allocate_power(shipping)
        self.assertEqual(first.assigned_power, 2)

    def test_damaged_reactor_reduces_generation(self):
        reactor = make_room("R-0", make_design(power_gen=2), 200)
        laser = make_room("A-0", make_design(power_use=2), 200, 2)
        ship = make_ship(rooms=[reactor, laser])
        allocate_power(ship)
        self.assertEqual(laser.assigned_power, 2)
        reactor.hp = 100
        allocate_power(ship)
        self.assertEqual(laser.assigned_power, 1)
        reactor.hp = 0
        allocate_power(ship)
        self.assertEqual(laser.assigned_power, 0)

    def test_power_never_exceeds_generation(self):
        ship = make_ship(
            reactor=2,
            rooms=[
                make_room("A-0", make_design(power_use=3), 300, 3),
                make_room("A-1", make_design(power_use=3), 300, 3),
            ],
        )
        allocate_power(ship)
        total = sum(room.assigned_power for room in ship.rooms.values())
        self.assertLessEqual(total, 2)


if __name__ == "__main__":
    unittest.main()
