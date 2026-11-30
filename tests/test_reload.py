import unittest

from pss_sim.engine import tick_weapon
from pss_sim.mechanics.provisional import ProvisionalMechanics
from pss_sim.model import Room, RoomDesign

NEUTRAL = ProvisionalMechanics()


def make_design(reload_frames: int) -> RoomDesign:
    return RoomDesign(
        design_id=1,
        name="Test Weapon",
        short_name="TST:1",
        room_type="Laser",
        level=1,
        width=2,
        height=2,
        power_use=2,
        power_gen=0,
        hp=200,
        capacity=0,
        default_defence_bonus=0,
        reload_frames=reload_frames,
        system_damage=100,
        hull_damage=0,
        shield_damage=50,
        character_damage=0,
        direct_system_damage=0,
        volley=1,
        volley_delay_frames=0,
        min_ship_level=1,
    )


def make_room(reload_frames: int) -> Room:
    design = make_design(reload_frames)
    return Room(
        instance_id="A-0",
        design=design,
        x=0,
        y=0,
        hp_max=200,
        hp=200,
        assigned_power=2,
        reload_remaining=reload_frames,
        target_instance_id=None,
        ai=[],
    )


class FixedMechanics(ProvisionalMechanics):
    def __init__(self, reload_modifier: int) -> None:
        self._reload_modifier = reload_modifier

    def reload_modifier(self, room: Room, crew: list) -> int:
        return self._reload_modifier


class ReloadTest(unittest.TestCase):
    def test_bt10_fires_17_times_in_1917_frames(self):
        room = make_room(reload_frames=110)
        shots = sum(tick_weapon(room, NEUTRAL, []) for _ in range(1917))
        self.assertEqual(shots, 17)

    def test_mlz10_fires_9_times_in_1917_frames(self):
        room = make_room(reload_frames=195)
        shots = sum(tick_weapon(room, NEUTRAL, []) for _ in range(1917))
        self.assertEqual(shots, 9)

    def test_zero_reload_never_fires(self):
        room = make_room(reload_frames=0)
        self.assertFalse(any(tick_weapon(room, NEUTRAL, []) for _ in range(100)))

    def test_reload_modifier_changes_the_interval(self):
        room = make_room(reload_frames=110)
        shots = sum(
            tick_weapon(room, FixedMechanics(reload_modifier=200), [])
            for _ in range(1917)
        )
        self.assertEqual(shots, 34)


if __name__ == "__main__":
    unittest.main()
