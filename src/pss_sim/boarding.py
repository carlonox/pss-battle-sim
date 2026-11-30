"""Teleporter/boarding: send a targeted crew to an enemy room."""

from __future__ import annotations

from .mechanics import Mechanics
from .model import Event, Room, Ship


def tick_teleport(
    ship: Ship,
    enemy: Ship,
    mechanics: Mechanics,
    frame: int,
) -> list[Event]:
    events: list[Event] = []
    from .engine import tick_weapon  # local import avoids engine<->boarding cycle

    for room in ship.rooms.values():
        if room.design.room_type != "Teleport" or room.hp <= 0:
            continue
        if room.design.power_use > 0 and room.assigned_power <= 0:
            continue
        candidates = [
            crew
            for crew in ship.crew
            if crew.room_instance_id == room.instance_id
            and not crew.on_enemy_ship
            and (not crew.side or crew.side == ship.side)
            and crew.target_room_instance_id in enemy.rooms
            and enemy.rooms[crew.target_room_instance_id].hp > 0
        ]
        if not candidates:
            continue
        crew = candidates[0]
        crew_room = [c for c in ship.crew if c.room_instance_id == room.instance_id]
        if not tick_weapon(room, mechanics, crew_room):
            continue
        target = enemy.rooms[crew.target_room_instance_id]
        ship.crew.remove(crew)
        enemy.crew.append(crew)
        crew.on_enemy_ship = True
        crew.room_instance_id = target.instance_id
        crew.target_room_instance_id = target.instance_id
        events.append(
            Event(
                frame=frame,
                type="crew_teleport",
                side=ship.side,
                room=room.instance_id,
                target=target.instance_id,
                data={"crew": crew.instance_id},
            )
        )
    return events


def _is_moving(crew, ship: Ship) -> bool:
    target = crew.target_room_instance_id
    return (
        target is not None
        and target in ship.rooms
        and target != crew.room_instance_id
    )


def tick_crew_combat(ship: Ship, frame: int) -> list[Event]:
    """Friendly and hostile crew fight in place when neither is moving."""
    events: list[Event] = []
    for room in ship.rooms.values():
        friendlies = [
            crew
            for crew in ship.crew
            if crew.hp > 0
            and crew.room_instance_id == room.instance_id
            and (not crew.side or crew.side == ship.side)
            and not _is_moving(crew, ship)
        ]
        enemies = [
            crew
            for crew in ship.crew
            if crew.hp > 0
            and crew.room_instance_id == room.instance_id
            and crew.side
            and crew.side != ship.side
            and not _is_moving(crew, ship)
        ]
        if not friendlies or not enemies:
            continue
        attacks = []
        for side, targets in ((friendlies, enemies), (enemies, friendlies)):
            for attacker in side:
                if attacker.combat_cooldown > 0:
                    attacker.combat_cooldown -= 1
                    continue
                target = next((c for c in targets if c.hp > 0), None)
                if target is None:
                    continue
                attacks.append((attacker, target, max(1, attacker.attack)))
                attacker.combat_cooldown = 40
        # Resolve simultaneously so both crews can trade a blow.
        for attacker, target, damage in attacks:
            target.hp = max(0, target.hp - damage)
            events.append(
                Event(
                    frame=frame,
                    type="crew_attack",
                    side=attacker.side,
                    room=room.instance_id,
                    target=target.instance_id,
                    data={
                        "crew": attacker.instance_id,
                        "target": target.instance_id,
                        "damage": damage,
                        "hp": target.hp,
                    },
                )
            )
    return events
