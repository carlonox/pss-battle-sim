import unittest

from pss_sim.combat import (
    apply_damage,
    armor_contributions,
    damage_reduction_percent,
    recharge_shield,
)
from pss_sim.mechanics.provisional import ProvisionalMechanics
from pss_sim.model import (
    Crew,
    CrewDesign,
    DamagePacket,
    Hull,
    Room,
    RoomDesign,
    Ship,
)

MECHANICS = ProvisionalMechanics()


def make_design(
    room_type: str = "Laser",
    power_use: int = 2,
    capacity: int = 0,
) -> RoomDesign:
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
        capacity=capacity,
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
    )


def make_room(
    instance_id: str,
    design: RoomDesign,
    hp: int,
    x: int = 0,
    y: int = 0,
) -> Room:
    return Room(
        instance_id=instance_id,
        design=design,
        x=x,
        y=y,
        hp_max=hp,
        hp=hp,
        assigned_power=0,
        reload_remaining=0,
        target_instance_id=None,
        ai=[],
    )


def make_crew(room: str = "A-0") -> Crew:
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
        target_room_instance_id=room,
        ai=[],
        attack=10,
        repair=10,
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
    shield: int = 0,
    shield_max: int = 0,
    hull: int = 1000,
) -> Ship:
    hull_design = Hull(1, "Test", 1, 10, 10, "1" * 100, 1000)
    return Ship(
        side="attacker",
        hull_design=hull_design,
        rooms={room.instance_id: room for room in rooms},
        crew=[],
        hull_max=1000,
        hull=hull,
        shield_max=shield_max,
        shield=shield,
        room_graph={},
    )


class CombatTest(unittest.TestCase):
    def test_armor_only_counts_adjacent_rooms(self):
        target = make_room("A-0", make_design(), 300)
        adjacent_a = make_room(
            "A-1", make_design(room_type="Wall", power_use=0, capacity=1), 100, 1, 0
        )
        adjacent_b = make_room(
            "A-2", make_design(room_type="Wall", power_use=0, capacity=1), 100, 0, 1
        )
        diagonal = make_room(
            "A-3", make_design(room_type="Wall", power_use=0, capacity=1), 100, 1, 1
        )
        ship = make_ship([target, adjacent_a, adjacent_b, diagonal])
        self.assertEqual(armor_contributions(ship, target), 2)

    def test_room_own_defense_counts_as_armor(self):
        design = make_design(room_type="Command", power_use=0)
        design = type(design)(
            **{**design.__dict__, "default_defence_bonus": 40000}
        )
        room = make_room("A-0", design, 40000)
        ship = make_ship([room])
        self.assertEqual(armor_contributions(ship, room), 400)
        self.assertEqual(damage_reduction_percent(400), 80)

    def test_indestructible_support_room_damages_hull(self):
        room = make_room(
            "A-0", make_design(room_type="Bedroom", power_use=0), 100
        )
        ship = make_ship([room])
        result = apply_damage(
            ship, room, DamagePacket(system=100, direct_system=20), MECHANICS
        )
        self.assertEqual(room.hp, 100)
        self.assertEqual(result.room_damage, 0)
        self.assertEqual(result.hull_damage, 120)
        self.assertEqual(ship.hull, 880)

    def test_command_is_indestructible_and_armor_reduces_hull(self):
        design = make_design(room_type="Command", power_use=0)
        design = type(design)(
            **{**design.__dict__, "default_defence_bonus": 40000}
        )
        room = make_room("A-0", design, 40000)
        ship = make_ship([room])
        result = apply_damage(
            ship, room, DamagePacket(system=1000), MECHANICS
        )
        self.assertEqual(room.hp, 40000)
        self.assertEqual(result.room_damage, 0)
        self.assertEqual(result.hull_damage, 200)
        self.assertEqual(ship.hull, 800)

    def test_damage_reduction_uses_armor_points(self):
        self.assertEqual(damage_reduction_percent(0), 0)
        self.assertEqual(damage_reduction_percent(1), 1)
        self.assertEqual(damage_reduction_percent(100), 50)

    def test_ap_damage_ignores_armor(self):
        room = make_room("A-0", make_design(), 300)
        ship = make_ship([room])
        apply_damage(ship, room, DamagePacket(direct_system=100), MECHANICS)
        self.assertEqual(room.hp, 200)

    def test_armor_reduces_system_damage(self):
        room = make_room("A-0", make_design(), 1000)
        armor = make_room(
            "A-1", make_design(room_type="Wall", power_use=0, capacity=100), 100, 1, 0
        )
        ship = make_ship([room, armor])
        apply_damage(ship, room, DamagePacket(system=200), MECHANICS)
        self.assertEqual(room.hp, 900)

    def test_shield_absorbs_shield_damage_and_clamps_at_zero(self):
        room = make_room("A-0", make_design(), 300)
        ship = make_ship([room], shield=50)
        apply_damage(ship, room, DamagePacket(shield=80), MECHANICS)
        self.assertEqual(ship.shield, 0)

    def test_shield_blocks_room_and_hull_damage_until_depleted(self):
        room = make_room("A-0", make_design(), 300)
        ship = make_ship([room], shield=100)
        apply_damage(ship, room, DamagePacket(system=50, hull=50), MECHANICS)
        self.assertEqual(ship.shield, 0)
        self.assertEqual(room.hp, 300)
        self.assertEqual(ship.hull, 1000)

    def test_surplus_system_damage_becomes_hull_damage(self):
        room = make_room("A-0", make_design(), 0)
        ship = make_ship([room], hull=500)
        apply_damage(ship, room, DamagePacket(system=200), MECHANICS)
        self.assertEqual(ship.hull, 300)
        self.assertEqual(room.hp, 0)

    def test_overkill_counters_record_full_packet(self):
        room = make_room("A-0", make_design(), 100)
        ship = make_ship([room], hull=500)
        apply_damage(ship, room, DamagePacket(system=300), MECHANICS)
        self.assertEqual(room.damage_taken, 300)
        self.assertEqual(ship.hull_damage_taken, 200)

    def test_room_armor_does_not_reduce_character_damage(self):
        design = make_design(room_type="Laser", power_use=2)
        design = type(design)(
            **{**design.__dict__, "default_defence_bonus": 40000}
        )
        room = make_room("A-0", design, 200)
        crew = make_crew("A-0")
        ship = make_ship([room])
        ship.crew.append(crew)
        apply_damage(ship, room, DamagePacket(character=50), MECHANICS)
        self.assertEqual(crew.hp, 50)

    def test_character_damage_hits_crew_in_room(self):
        room = make_room("A-0", make_design(), 300)
        ship = make_ship([room])
        crew = make_crew("A-0")
        ship.crew.append(crew)
        apply_damage(ship, room, DamagePacket(character=50), MECHANICS)
        self.assertEqual(crew.hp, 50)

    def test_missile_shield_bypass_keeps_shield_and_hits_room(self):
        room = make_room("A-0", make_design(), 300)
        ship = make_ship([room], shield=100)
        result = apply_damage(
            ship,
            room,
            DamagePacket(system=50, hull=50, shield=10),
            MECHANICS,
            bypass_shields=True,
        )
        self.assertEqual(ship.shield, 100)
        self.assertEqual(result.shield_damage, 0)
        self.assertEqual(result.hull_damage, 50)
        self.assertLess(room.hp, 300)

    def test_shield_recharges_and_clamps_at_max(self):
        room = make_room("A-0", make_design(), 300)
        ship = make_ship([room], shield=0, shield_max=200)
        recharge_shield(ship, MECHANICS)
        self.assertEqual(ship.shield, 100)
        recharge_shield(ship, MECHANICS)
        recharge_shield(ship, MECHANICS)
        self.assertEqual(ship.shield, 200)


if __name__ == "__main__":
    unittest.main()
