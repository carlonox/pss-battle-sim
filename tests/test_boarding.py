import unittest
from dataclasses import replace

from pss_sim.boarding import tick_crew_combat, tick_teleport
from pss_sim.crew import tick_crew
from pss_sim.data import DataStore
from pss_sim.mechanics.provisional import ProvisionalMechanics
from tests.test_crew import make_crew, make_room, make_ship

MECHANICS = ProvisionalMechanics()


class TeleportTest(unittest.TestCase):
    def test_teleporter_requires_charge_target_and_crew_in_room(self):
        tlp = make_room("A-0", room_type="Teleport")
        tlp.design = replace(tlp.design, reload_frames=10)
        tlp.reload_remaining = 9
        target = make_room("B-0")
        crew = make_crew(room="A-0")
        crew.side = "attacker"
        crew.target_room_instance_id = "B-0"
        ship = make_ship([tlp], [crew])
        enemy = make_ship([target])
        self.assertEqual(tick_teleport(ship, enemy, MECHANICS, 0), [])
        tlp.reload_remaining = 0
        events = tick_teleport(ship, enemy, MECHANICS, 1)
        self.assertEqual(events[0].type, "crew_teleport")
        self.assertEqual(crew.room_instance_id, "B-0")
        self.assertTrue(crew.on_enemy_ship)
        self.assertIn(crew, enemy.crew)
        self.assertEqual(tlp.reload_remaining, 10)

    def test_crew_combat_only_when_both_are_stationary(self):
        room = make_room("A-0")
        friendly = make_crew(room="A-0")
        friendly.side = "attacker"
        enemy = make_crew(room="A-0")
        enemy.side = "defender"
        ship = make_ship([room], [friendly, enemy])
        before = (friendly.hp, enemy.hp)
        tick_crew_combat(ship, 0, MECHANICS)
        self.assertLess(friendly.hp, before[0])
        self.assertLess(enemy.hp, before[1])

        other = make_room("A-1")
        ship.rooms["A-1"] = other
        friendly.hp = enemy.hp = 100
        friendly.target_room_instance_id = "A-1"
        enemy.target_room_instance_id = None
        tick_crew_combat(ship, 40, MECHANICS)
        self.assertEqual(friendly.hp, 100)
        self.assertEqual(enemy.hp, 100)

    def test_boarder_damages_room_after_defenders_die(self):
        room = make_room("A-0", hp=300, hp_max=300)
        boarder = make_crew(room="A-0")
        boarder.side = "defender"
        boarder.attack = 100
        ship = make_ship([room], [boarder])
        events = tick_crew_combat(ship, 0, MECHANICS)
        self.assertEqual(room.hp, 200)
        self.assertEqual(events[0].type, "crew_room_attack")

    def test_boarder_does_not_damage_hull_in_indestructible_room(self):
        room = make_room("A-0", room_type="Bedroom", hp=300, hp_max=300)
        boarder = make_crew(room="A-0")
        boarder.side = "defender"
        boarder.attack = 100
        ship = make_ship([room], [boarder])
        events = tick_crew_combat(ship, 0, MECHANICS)
        self.assertEqual(room.hp, 200)
        self.assertEqual(ship.hull, 1000)
        self.assertEqual(events[0].type, "crew_room_attack")

    def test_boarder_stops_when_room_is_destroyed(self):
        room = make_room("A-0", hp=0, hp_max=300)
        boarder = make_crew(room="A-0")
        boarder.side = "defender"
        boarder.attack = 100
        ship = make_ship([room], [boarder])
        events = tick_crew_combat(ship, 0, MECHANICS)
        self.assertEqual(ship.hull, 1000)
        self.assertEqual(events, [])

    def test_stunned_boarder_is_hit_but_does_not_attack(self):
        room = make_room("A-0")
        friendly = make_crew(room="A-0")
        friendly.side = "attacker"
        boarder = make_crew(room="A-0")
        boarder.side = "defender"
        boarder.stun_frames = 20
        ship = make_ship([room], [friendly, boarder])
        tick_crew_combat(ship, 40, MECHANICS)
        self.assertLess(boarder.hp, 100)
        self.assertEqual(friendly.hp, 100)


if __name__ == "__main__":
    unittest.main()
