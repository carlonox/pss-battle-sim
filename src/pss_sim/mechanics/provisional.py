"""Provisional mechanics used until Phase 0 recovers client formulas."""

from __future__ import annotations

from ..model import Crew, Room, Ship


class ProvisionalMechanics:
    def reload_modifier(self, room: Room, crew: list[Crew]) -> int:
        return 100

    def damage_reduction(self, room: Room, ship: Ship) -> int:
        from ..combat import armor_contributions, damage_reduction_percent

        return damage_reduction_percent(armor_contributions(ship, room))

    def shield_recharge(self, ship: Ship) -> int:
        return 100

    def repair_per_frame(self, crew: Crew) -> int:
        return crew.repair

    def missile_dodge_chance(self, ship: Ship) -> int:
        from ..combat import evasion_chance_bp

        return evasion_chance_bp(ship)
