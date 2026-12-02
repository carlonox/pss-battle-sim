"""Carrier launch, craft flight/attack and anti-craft fire.

Client research (CraftScout): the launch path has no per-room allowlist; the
craft item loaded into the carrier supplies the design and the UI only filters
the picker. The simulator pins the Launch Pad fighter set as its documented
rule: CraftAttackType Fighter/Default (Interceptor, Scout Fighter). Specialist
types (Bomber, Kamikaze, ...) need launcher semantics that are out of scope.
"""

from __future__ import annotations

import random

from .ai import is_targetable
from .combat import apply_damage, apply_hull_damage
from .data import DataError, DataStore
from .mechanics import Mechanics
from .model import Craft, CraftDesign, Crew, DamagePacket, Event, Room, Ship

# Client ships are a few hundred units wide; craft X values (100-200) orbit
# inside that scale. Same unit as engine.launch_missile's flight distance.
CELL_UNITS = 25
# Client: orbit radius = 50 + AttackDistance (ship half-extent not modeled).
ORBIT_PADDING = 50
ALLOWED_CRAFT_TYPES = {"Fighter", "Default"}
# Client: a Carrier room's Range is MaxDeploy (Launch Pad Lv1 = 2, Hangar = 5).
# Fallback cap when the room data omits it.
MAX_CRAFTS_PER_CARRIER = 2
# Game sprites are atlas entries; these are the atlas image files used by the
# remote asset CDN for the representative Launch Pad fighter and its bolt.
CRAFT_SPRITE_URLS = {
    1: "https://pixelstarships.s3.amazonaws.com/10431.png",
    41: "https://pixelstarships.s3.amazonaws.com/7331.png",
}
MISSILE_SPRITE_URLS = {
    47: "https://pixyship.com/sprites/1557.png",
    105: "https://pixyship.com/sprites/1557.png",
    49: "https://pixyship.com/sprites/1557.png",
}


def _tick_reload(
    room: Room, mechanics: Mechanics, crew: list[Crew]
) -> bool:
    from .engine import tick_weapon  # local import: engine imports this module

    return tick_weapon(room, mechanics, crew)


def _crew_in_room(ship: Ship, room: Room) -> list[Crew]:
    return [
        member
        for member in ship.crew
        if member.room_instance_id == room.instance_id
    ]


def allowed_craft_designs(room: Room, data: DataStore) -> list[CraftDesign]:
    """Launch Pad fields only Scout Fighters; hangars use other fighters."""
    if room.design.manufacture_type != "Craft":
        return []
    crafts = data.crafts()
    if room.design.short_name.startswith("LP"):
        return [design for design in crafts if design.name.startswith("Scout Fighter")]
    return [
        design
        for design in crafts
        if design.attack_type in ALLOWED_CRAFT_TYPES
    ]


CRAFT_IMPACT_DISTANCE = 3500
CRAFT_ORBIT_DISTANCE = 3050


def _fleet_distance(left: Ship, right: Ship, design: CraftDesign) -> int:
    # Bombshell Lv4 (speed 17, orbit 50) reaches the target in ~5.1 s at 3500.
    # Corsair Lv6 (speed 7, orbit 250) reaches the top orbit in ~10 s at 3050.
    base = (
        CRAFT_IMPACT_DISTANCE
        if design.attack_type == "Kamikaze"
        else CRAFT_ORBIT_DISTANCE
    )
    return max(
        base,
        (left.hull_design.columns + right.hull_design.columns) * CELL_UNITS,
    )


def _front_offset(ship: Ship, room: Room) -> int:
    """Distance from the hull edge facing the enemy back to a room (X axis).

    The visualizer and builder place the attacker on the left and mirror the
    defender, so the defender's front edge is x=0 and the attacker's is the
    right edge.
    """
    if ship.side == "defender":
        return room.x * CELL_UNITS
    return (ship.hull_design.columns - (room.x + room.design.width)) * CELL_UNITS


def _nearest_room(craft: Craft, enemy: Ship) -> tuple[Room, int] | None:
    # Keep firing at the current/last target even after the room is destroyed;
    # the client keeps shooting until the hull dies. Only re-target when the
    # room has disappeared or is out of range.
    if craft.target_room is not None:
        target = enemy.rooms.get(craft.target_room)
        if target is not None:
            distance = craft.distance + _front_offset(enemy, target)
            if distance <= craft.design.attack_range:
                return (target, distance)
    best: tuple[Room, int] | None = None
    for room in enemy.rooms.values():
        if not is_targetable(room):
            continue
        distance = craft.distance + _front_offset(enemy, room)
        if distance > craft.design.attack_range:
            continue
        if best is None or distance < best[1]:
            best = (room, distance)
    return best


def _representative(room: Room, designs: list[CraftDesign]) -> CraftDesign:
    # Launch Pad rooms field the compact Scout Fighter line; Hangars field
    # interceptors. The client itself has no type allowlist.
    wanted = "Scout Fighter Lv1" if room.design.short_name.startswith("LP") else "Interceptor Lv1"
    for design in designs:
        if design.name == wanted:
            return design
    return designs[0]


def _launch_craft(
    ship: Ship,
    enemy: Ship,
    room: Room,
    designs: list[CraftDesign],
    frame: int,
) -> list[Event]:
    live = sum(
        1
        for craft in ship.crafts
        if craft.carrier_room == room.instance_id and craft.hp > 0
    )
    if live >= (room.design.range_units or MAX_CRAFTS_PER_CARRIER):
        return []
    design = _representative(room, designs)
    craft = Craft(
        instance_id=f"{room.instance_id}-craft{room.shots_fired}",
        side=ship.side,
        design=design,
        carrier_room=room.instance_id,
        hp=design.hp,
        distance=_fleet_distance(ship, enemy, design),
        reload_remaining=design.reload,
    )
    room.shots_fired += 1
    ship.crafts.append(craft)
    return [
        Event(
            frame=frame,
            type="craft_launch",
            side=ship.side,
            room=room.instance_id,
            target=craft.instance_id,
            data={
                "craft": craft.instance_id,
                "design": design.design_id,
                "name": design.name,
                "sprite_id": design.sprite_id,
                "sprite_url": CRAFT_SPRITE_URLS.get(design.design_id, ""),
                "hp": design.hp,
                "max_hp": design.hp,
                "attack_distance": design.attack_distance,
                "attack_range": design.attack_range,
                "distance": craft.distance,
                "speed": design.flight_speed,
                "hangar": room.instance_id,
            },
        )
    ]


def _craft_hit(
    craft: Craft,
    enemy: Ship,
    data: DataStore,
    mechanics: Mechanics,
    target: Room | None,
    frame: int,
) -> list[Event]:
    try:
        missile = data.missile(craft.design.missile_design_id)
    except DataError:
        return []
    packet = DamagePacket(
        system=missile.system_damage,
        hull=missile.hull_damage,
        shield=missile.shield_damage,
        character=missile.character_damage,
        direct_system=missile.direct_system_damage,
    )
    base = {
        "craft": craft.instance_id,
        "design": craft.design.design_id,
    }
    if target is None:
        result = apply_hull_damage(enemy, packet)
        return [
            Event(
                frame=frame,
                type="craft_hit",
                side=craft.side,
                room=craft.carrier_room,
                data={
                    **base,
                    "system": 0,
                    "hull": result.hull_damage,
                    "shield": result.shield_damage,
                    "hull_hp": enemy.hull,
                    "shield_hp": enemy.shield,
                },
            )
        ]
    result = apply_damage(enemy, target, packet, mechanics)
    return [
        Event(
            frame=frame,
            type="craft_hit",
            side=craft.side,
            room=craft.carrier_room,
            target=target.instance_id,
            data={
                **base,
                "system": result.room_damage,
                "hull": result.hull_damage,
                "shield": result.shield_damage,
                "character": result.character_damage,
                "room_hp": target.hp,
                "hull_hp": enemy.hull,
                "shield_hp": enemy.shield,
            },
        )
    ]


def _tick_craft(
    craft: Craft,
    enemy: Ship,
    data: DataStore,
    mechanics: Mechanics,
    frame: int,
) -> list[Event]:
    events: list[Event] = []
    if craft.attack_delay > 0:
        craft.attack_delay -= 1
        if craft.attack_delay == 0:
            target = (
                enemy.rooms.get(craft.target_room)
                if craft.target_room is not None
                else None
            )
            if target is not None and target.hp <= 0:
                target = None
            events.extend(
                _craft_hit(craft, enemy, data, mechanics, target, frame)
            )
        return events
    orbit = craft.design.attack_distance + ORBIT_PADDING
    if craft.distance > orbit:
        craft.distance = max(
            orbit, craft.distance - craft.design.flight_speed
        )
    choice = _nearest_room(craft, enemy)
    if choice is None:
        return events
    target, distance = choice
    if craft.reload_remaining > 0:
        craft.reload_remaining -= 1
        if craft.reload_remaining > 0:
            return events
    try:
        missile = data.missile(craft.design.missile_design_id)
    except DataError:
        return events
    craft.reload_remaining = max(1, craft.design.reload)
    craft.target_room = target.instance_id
    craft.attack_delay = 1 if missile.speed <= 1 else max(1, distance // missile.speed)
    events.append(
        Event(
            frame=frame,
            type="craft_attack",
            side=craft.side,
            room=craft.carrier_room,
            target=target.instance_id,
            data={
                "craft": craft.instance_id,
                "design": craft.design.design_id,
                "distance": distance,
                "projectile_sprite_id": missile.sprite_id,
                "projectile_sprite_url": MISSILE_SPRITE_URLS.get(
                    missile.design_id, ""
                ),
            },
        )
    )
    return events


def _tick_anti_craft(
    ship: Ship,
    enemy: Ship,
    room: Room,
    data: DataStore,
    mechanics: Mechanics,
    frame: int,
    rng: random.Random,
) -> list[Event]:
    if room.design.missile_design_id <= 0:
        return []
    try:
        missile = data.missile(room.design.missile_design_id)
    except DataError:
        return []
    if missile.craft_damage <= 0:
        return []
    offset = _front_offset(ship, room)
    candidates = [
        (craft.distance + offset, craft)
        for craft in enemy.crafts
        if craft.hp > 0 and craft.distance + offset <= room.design.range_units
    ]
    if not candidates:
        return []
    if not _tick_reload(room, mechanics, _crew_in_room(ship, room)):
        return []
    nearest = min(distance for distance, _ in candidates)
    tied = [craft for distance, craft in candidates if distance == nearest]
    craft = tied[rng.randrange(len(tied))] if len(tied) > 1 else tied[0]
    craft.hp -= missile.craft_damage
    events = [
        Event(
            frame=frame,
            type="aa_fire",
            side=ship.side,
            room=room.instance_id,
            target=craft.instance_id,
            data={
                "craft": craft.instance_id,
                "design": craft.design.design_id,
                "damage": missile.craft_damage,
                "hp": max(0, craft.hp),
                "projectile_sprite_id": missile.sprite_id,
                "projectile_sprite_url": MISSILE_SPRITE_URLS.get(
                    missile.design_id, ""
                ),
            },
        )
    ]
    if craft.hp <= 0:
        enemy.crafts.remove(craft)
        events.append(
            Event(
                frame=frame,
                type="craft_destroyed",
                side=craft.side,
                room=craft.carrier_room,
                target=craft.instance_id,
                data={
                    "craft": craft.instance_id,
                    "design": craft.design.design_id,
                    "by": room.instance_id,
                },
            )
        )
    return events


def tick_crafts(
    ship: Ship,
    enemy: Ship,
    data: DataStore,
    mechanics: Mechanics,
    frame: int,
    rng: random.Random,
) -> list[Event]:
    """Launch, fly, attack and shoot down crafts for one side."""
    special = [
        room
        for room in ship.rooms.values()
        if room.design.room_type in ("Carrier", "AntiCraft")
    ]
    if not special and not ship.crafts:
        return []
    events: list[Event] = []
    for room in special:
        if room.hp <= 0:
            continue
        if room.design.power_use > 0 and room.assigned_power <= 0:
            continue
        if room.design.room_type == "Carrier":
            designs = allowed_craft_designs(room, data)
            if not designs:
                continue
            if _tick_reload(room, mechanics, _crew_in_room(ship, room)):
                events.extend(
                    _launch_craft(ship, enemy, room, designs, frame)
                )
        else:
            events.extend(
                _tick_anti_craft(
                    ship, enemy, room, data, mechanics, frame, rng
                )
            )
    for craft in list(ship.crafts):
        if craft.hp > 0:
            events.extend(
                _tick_craft(craft, enemy, data, mechanics, frame)
            )
    ship.crafts = [craft for craft in ship.crafts if craft.hp > 0]
    return events
