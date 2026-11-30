"""Teleporter/boarding: send a targeted crew to an enemy room."""

from __future__ import annotations

from .mechanics import Mechanics
from .combat import apply_damage
from .model import DamagePacket, Event, Room, Ship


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
        crew.stun_frames = 80  # provisional boarding stun (2 seconds at 40 fps)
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


COMBAT_INTERVAL = 80  # provisional 2 seconds between crew blows


def tick_crew_combat(ship: Ship, frame: int, mechanics: Mechanics) -> list[Event]:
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
        if friendlies and enemies:
            attacks = []
            for side, targets in ((friendlies, enemies), (enemies, friendlies)):
                for attacker in side:
                    if attacker.stun_frames > 0:
                        continue
                    if attacker.combat_cooldown > 0:
                        attacker.combat_cooldown -= 1
                        continue
                    target = next((c for c in targets if c.hp > 0), None)
                    if target is None:
                        continue
                    attacks.append((attacker, target, max(1, attacker.attack)))
                    attacker.combat_cooldown = COMBAT_INTERVAL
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

        # Once the room has no living defenders, boarders damage the host room.
        if any(c.hp > 0 for c in friendlies):
            continue
        for boarder in [
            c for c in ship.crew
            if c.hp > 0 and c.side and c.side != ship.side
            and c.room_instance_id == room.instance_id
            and not _is_moving(c, ship)
            and c.stun_frames <= 0
        ]:
            if boarder.combat_cooldown > 0:
                boarder.combat_cooldown -= 1
                continue
            if room.hp <= 0:
                # Boarders cannot damage hull; they stay in the broken room
                # unless their AI gives them another movement target.
                continue
            result = apply_damage(
                ship, room, DamagePacket(direct_system=max(1, boarder.attack)), mechanics
            )
            boarder.combat_cooldown = COMBAT_INTERVAL
            events.append(
                Event(
                    frame=frame,
                    type="crew_room_attack",
                    side=boarder.side,
                    room=room.instance_id,
                    data={
                        "crew": boarder.instance_id,
                        "damage": result.room_damage,
                        "room_hp": room.hp,
                    },
                )
            )
    return events
