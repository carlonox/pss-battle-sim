import unittest
from dataclasses import replace
from math import exp, log

from pss_sim.mechanics.provisional import ProvisionalMechanics
from tests.test_crew import make_crew, make_room, make_ship


def chance_bp(combined_dodge):
    return int(100 * (1 - exp((combined_dodge / 100) * log(0.2)))) * 100


class EvasionTest(unittest.TestCase):
    def test_powered_engine_uses_evasion_formula(self):
        mechanics = ProvisionalMechanics()
        room = make_room("A-0", room_type="Engine", hp=300, hp_max=300)
        room.design = replace(room.design, capacity=25, power_use=3)
        room.assigned_power = 0
        ship = make_ship([room], [])
        self.assertEqual(mechanics.missile_dodge_chance(ship), 0)

        room.assigned_power = 2
        self.assertEqual(
            mechanics.missile_dodge_chance(ship), chance_bp(25 * 2 / 3)
        )

        room.hp = 0
        self.assertEqual(mechanics.missile_dodge_chance(ship), 0)

    def test_engine_crew_stat_only_affects_that_engine(self):
        mechanics = ProvisionalMechanics()
        room = make_room("A-0", room_type="Engine", hp=300, hp_max=300)
        room.design = replace(room.design, capacity=25, power_use=3)
        room.assigned_power = 3
        crew = make_crew("A-0")
        crew.engine = 50
        ship = make_ship([room], [crew])
        self.assertEqual(
            mechanics.missile_dodge_chance(ship),
            chance_bp(25 * (100 + 50) / 100),
        )


if __name__ == "__main__":
    unittest.main()
