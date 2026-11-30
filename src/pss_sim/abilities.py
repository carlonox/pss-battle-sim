"""Supported crew special abilities."""

from __future__ import annotations

from .model import Crew, Event, Ship

HEAL_SELF = 1
HEAL_SAME_ROOM = 2
DEDUCT_RELOAD = 4
HEAL_ROOM = 5
SUPPORTED = {HEAL_SELF, HEAL_SAME_ROOM, DEDUCT_RELOAD, HEAL_ROOM}


def _event(crew: Crew, ship: Ship, frame: int, ability: int, amount: int) -> Event:
    return Event(
        frame=frame,
        type="crew_ability",
        side=ship.side,
        room=crew.room_instance_id,
        data={"crew": crew.instance_id, "ability": ability, "amount": amount},
    )


def use_ability(
    crew: Crew,
    ship: Ship,
    enemy: Ship,
    frame: int,
) -> list[Event]:
    if crew.ability_used or crew.hp <= 0:
        return []
    target_id = crew.target_room_instance_id or crew.room_instance_id
    if target_id != crew.room_instance_id:
        return []
    if crew.ability_type not in SUPPORTED:
        crew.ability_used = True
        return [
            Event(
                frame=frame,
                type="ability_unsupported",
                side=ship.side,
                room=crew.room_instance_id,
                data={"crew": crew.instance_id, "ability": crew.ability_type},
            )
        ]

    room = ship.rooms.get(target_id)
    if room is None:
        return []

    if crew.ability_type == HEAL_ROOM:
        heal = crew.ability * 100
        amount = min(heal, room.hp_max - room.hp)
        room.hp += amount
        crew.ability_used = True
        return [_event(crew, ship, frame, crew.ability_type, amount)]

    if crew.ability_type == HEAL_SELF:
        heal = crew.ability * 100
        amount = min(heal, crew.hp_max - crew.hp)
        crew.hp += amount
        crew.ability_used = True
        return [_event(crew, ship, frame, crew.ability_type, amount)]

    if crew.ability_type == HEAL_SAME_ROOM:
        heal = crew.ability * 100
        total = 0
        for other in ship.crew:
            if other.room_instance_id != room.instance_id:
                continue
            amount = min(heal, other.hp_max - other.hp)
            other.hp += amount
            total += amount
        crew.ability_used = True
        return [_event(crew, ship, frame, crew.ability_type, total)]

    if crew.ability_type == DEDUCT_RELOAD:
        amount = min(crew.ability, room.reload_remaining)
        room.reload_remaining -= amount
        crew.ability_used = True
        return [_event(crew, ship, frame, crew.ability_type, amount)]

    return []
