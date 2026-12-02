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
        # Current evasion is a pool capped by the engine contribution. The
        # client dodge formula is not decoded; use the current points as percent.
        from ..combat import engine_evasion_capacity

        current = ship.evasion if ship.evasion_max else engine_evasion_capacity(ship)
        return min(10_000, max(0, current) * 100)
