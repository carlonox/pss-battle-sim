import unittest
from dataclasses import replace

from pss_sim.combat import tick_evasion
from pss_sim.mechanics.provisional import ProvisionalMechanics
from tests.test_crew import make_room, make_ship


class EvasionTest(unittest.TestCase):
    def test_powered_engine_adds_evasion_in_basis_points(self):
        mechanics = ProvisionalMechanics()
        room = make_room("A-0", room_type="Engine", hp=300, hp_max=300)
        room.design = replace(room.design, capacity=25, power_use=3)
        room.assigned_power = 0
        ship = make_ship([room], [])
        self.assertEqual(mechanics.missile_dodge_chance(ship), 0)

        room.assigned_power = 2
        self.assertEqual(mechanics.missile_dodge_chance(ship), 1600)

        room.assigned_power = 3
        room.hp = 0
        self.assertEqual(mechanics.missile_dodge_chance(ship), 0)

    def test_evasion_pool_drops_and_refills_to_capacity(self):
        room = make_room("A-0", room_type="Engine", hp=300, hp_max=300)
        room.design = replace(room.design, capacity=25, power_use=3)
        room.assigned_power = 3
        ship = make_ship([room], [])
        ship.evasion_max = 25
        ship.evasion = 25

        tick_evasion(ship, 1)
        self.assertEqual((ship.evasion, ship.evasion_max), (25, 25))

        room.assigned_power = 0
        tick_evasion(ship, 2)
        self.assertEqual((ship.evasion, ship.evasion_max), (0, 0))

        room.assigned_power = 3
        tick_evasion(ship, 39)
        self.assertEqual((ship.evasion, ship.evasion_max), (0, 25))
        tick_evasion(ship, 40)
        self.assertEqual((ship.evasion, ship.evasion_max), (1, 25))


if __name__ == "__main__":
    unittest.main()
