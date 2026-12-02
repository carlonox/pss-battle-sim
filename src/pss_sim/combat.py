"""Armor, shield and damage application."""

from __future__ import annotations

from dataclasses import dataclass
from math import exp, log

from .mechanics import Mechanics
from .model import DamagePacket, Room, Ship

def engine_evasion_capacity(ship: Ship) -> float:
    """Combined engine dodge from the live client formula."""
    total = 0.0
    for room in ship.rooms.values():
        if room.design.room_type != "Engine" or room.hp <= 0:
            continue
        engine_stat = sum(
            max(0, crew.engine)
            for crew in ship.crew
            if crew.hp > 0 and crew.room_instance_id == room.instance_id
        )
        dodge = room.design.capacity * (100 + engine_stat) / 100
        if room.design.power_use > 0:
            dodge *= max(
                0, min(1, room.assigned_power / room.design.power_use)
            )
        total += dodge
    return total


def evasion_chance_bp(ship: Ship) -> int:
    """Return the ship evasion chance in basis points, using the client formula."""
    combined = engine_evasion_capacity(ship)
    chance = 100 * (1 - exp((combined / 100) * log(0.2)))
    return max(0, min(100, int(chance))) * 100


def tick_evasion(ship: Ship, frame: int) -> None:
    """Refresh the displayed engine dodge chance."""
    chance = evasion_chance_bp(ship)
    ship.evasion = chance
    ship.evasion_max = chance


INDESTRUCTIBLE_ROOM_TYPES = {
    "Command",
    "Lift",
    "Wall",
    "Armor",
    "Storage",
    "Mineral",
    "Gas",
    "Bedroom",
    "Corridor",
}


@dataclass
class DamageResult:
    room_damage: int = 0
    hull_damage: int = 0
    shield_damage: int = 0
    character_damage: int = 0


def armor_contributions(ship: Ship, room: Room) -> int:
    # default_defence_bonus is stored in hundredths; the client formula uses points.
    total = room.design.default_defence_bonus // 100
    for other in ship.rooms.values():
        if other is room or other.design.room_type != "Wall" or other.hp <= 0:
            continue
        x_overlap = (
            room.x < other.x + other.design.width
            and other.x < room.x + room.design.width
        )
        y_overlap = (
            room.y < other.y + other.design.height
            and other.y < room.y + room.design.height
        )
        horizontal = (
            room.x + room.design.width == other.x
            or other.x + other.design.width == room.x
        )
        vertical = (
            room.y + room.design.height == other.y
            or other.y + other.design.height == room.y
        )
        if (horizontal and y_overlap) or (vertical and x_overlap):
            total += other.design.capacity
    return total


def damage_reduction_percent(armor: int) -> int:
    """Client formula: 100 * (1 - 100 / (100 + defence)).

    Recovered from RoomBattleEntity.get_DamageReduction in Phase 0.
    """
    if armor <= 0:
        return 0
    denominator = 100 + armor
    return (armor * 100 + denominator // 2) // denominator


def recharge_shield(ship: Ship, mechanics: Mechanics) -> None:
    ship.shield = min(
        ship.shield_max,
        ship.shield + mechanics.shield_recharge(ship),
    )


def _absorb_shield(ship: Ship, packet: DamagePacket) -> tuple[DamagePacket, int]:
    """Shields absorb system/hull damage before rooms; shield-only damage is
    applied separately and does not overflow into rooms."""
    absorbed = 0
    shield_packet = max(0, packet.shield)
    if shield_packet and ship.shield > 0:
        take = min(ship.shield, shield_packet)
        ship.shield -= take
        ship.shield_damage_taken += take
        absorbed += take
    system = max(0, packet.system)
    hull = max(0, packet.hull)
    incoming = system + hull
    if incoming and ship.shield > 0:
        take = min(ship.shield, incoming)
        ship.shield -= take
        ship.shield_damage_taken += take
        absorbed += take
        remaining = incoming - take
        if remaining:
            # Leftover after the shield breaks hits the room/hull.
            return DamagePacket(system=remaining, character=packet.character), absorbed
        return DamagePacket(character=packet.character), absorbed
    return DamagePacket(system=system, hull=hull, character=packet.character), absorbed


def apply_hull_damage(
    ship: Ship,
    packet: DamagePacket,
) -> DamageResult:
    result = DamageResult()
    direct = max(0, packet.direct_system)
    if direct:
        result.hull_damage += direct
        ship.hull_damage_taken += direct
        ship.hull -= min(direct, ship.hull)
    packet, absorbed = _absorb_shield(ship, packet)
    result.shield_damage += absorbed
    amount = max(0, packet.system) + max(0, packet.hull) + max(0, packet.shield)
    if amount:
        result.hull_damage += amount
        ship.hull_damage_taken += amount
        ship.hull -= min(amount, ship.hull)
    return result


def apply_damage(
    ship: Ship,
    room: Room,
    packet: DamagePacket,
    mechanics: Mechanics,
    bypass_shields: bool = False,
) -> DamageResult:
    result = DamageResult()
    direct = max(0, packet.direct_system)
    if direct:
        if room.design.room_type in INDESTRUCTIBLE_ROOM_TYPES:
            result.hull_damage += direct
            ship.hull_damage_taken += direct
            ship.hull -= min(direct, ship.hull)
        else:
            result.room_damage += direct
            room.damage_taken += direct
            room.hp -= min(direct, room.hp)

    if bypass_shields:
        # Missiles pass through the shield pool. Their shield-channel damage
        # is treated as hull damage; no shield points are consumed.
        packet = DamagePacket(
            system=max(0, packet.system),
            hull=max(0, packet.hull) + max(0, packet.shield),
            character=max(0, packet.character),
        )
        absorbed = 0
    else:
        packet, absorbed = _absorb_shield(ship, packet)
    result.shield_damage += absorbed
    system = max(0, packet.system)
    if system:
        reduction = mechanics.damage_reduction(room, ship)
        if room.design.room_type in INDESTRUCTIBLE_ROOM_TYPES:
            # These rooms cannot be destroyed; armour reduces the hull hit.
            effective = system * (100 - reduction) // 100
            result.hull_damage += effective
            ship.hull_damage_taken += effective
            ship.hull -= min(effective, ship.hull)
        else:
            effective = system * (100 - reduction) // 100
            result.room_damage += effective
            room.damage_taken += effective
            applied = min(effective, room.hp)
            room.hp -= applied
            surplus = effective - applied
            if surplus:
                result.hull_damage += surplus
                ship.hull_damage_taken += surplus
                ship.hull -= min(surplus, ship.hull)

    character = max(0, packet.character)
    if character:
        result.character_damage += character
        for member in ship.crew:
            if member.room_instance_id == room.instance_id:
                member.hp = max(0, member.hp - character)

    hull = max(0, packet.hull)
    if hull:
        result.hull_damage += hull
        ship.hull_damage_taken += hull
        ship.hull -= min(hull, ship.hull)
    return result
