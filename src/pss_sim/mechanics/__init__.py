"""Mechanics protocol shared by provisional and client-derived formulas."""

from __future__ import annotations

from typing import Protocol

from ..model import Crew, Room, Ship


class Mechanics(Protocol):
    def reload_modifier(self, room: Room, crew: list[Crew]) -> int: ...

    def damage_reduction(self, room: Room, ship: Ship) -> int: ...

    def shield_recharge(self, ship: Ship) -> int: ...

    def repair_per_frame(self, crew: Crew) -> int: ...

    def missile_dodge_chance(self, ship: Ship) -> int: ...
