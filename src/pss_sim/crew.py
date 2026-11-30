"""Crew pathfinding, movement and repair."""

from __future__ import annotations

from collections import deque

from .mechanics import Mechanics
from .model import Event, Ship

WALKING_INTERVAL = 40
REPAIR_INTERVAL = 40


def shortest_path(
    graph: dict[str, set[str]],
    start: str,
    goal: str,
) -> list[str]:
    if start == goal:
        return [start]
    queue: deque[list[str]] = deque([[start]])
    visited = {start}
    while queue:
        path = queue.popleft()
        for neighbor in sorted(graph.get(path[-1], ())):
            if neighbor == goal:
                return path + [neighbor]
            if neighbor not in visited:
                visited.add(neighbor)
                queue.append(path + [neighbor])
    return []


def tick_crew(ship: Ship, mechanics: Mechanics, frame: int) -> list[Event]:
    events: list[Event] = []
    for crew in ship.crew:
        if crew.hp <= 0:
            continue
        if crew.stun_frames > 0:
            crew.stun_frames -= 1
            continue
        hostile = bool(crew.side and crew.side != ship.side)
        if crew.target_room_instance_id is None:
            crew.target_room_instance_id = crew.room_instance_id
        target_id = crew.target_room_instance_id
        if target_id not in ship.rooms:
            continue
        current_id = crew.room_instance_id
        if current_id != target_id:
            path = shortest_path(ship.room_graph, current_id, target_id)
            if len(path) < 2:
                continue
            crew.move_cooldown += 1
            if crew.move_cooldown < WALKING_INTERVAL:
                continue
            crew.move_cooldown = 0
            current_id = path[1]
            crew.room_instance_id = current_id
            events.append(
                Event(
                    frame=frame,
                    type="crew_move",
                    side=ship.side,
                    room=current_id,
                    data={"crew": crew.instance_id},
                )
            )
        if current_id == target_id:
            if hostile:
                continue
            room = ship.rooms[current_id]
            if room.hp >= room.hp_max:
                crew.repair_cooldown = 0
                continue
            if crew.repair_cooldown > 0:
                crew.repair_cooldown -= 1
                continue
            amount = min(
                mechanics.repair_per_frame(crew),
                room.hp_max - room.hp,
            )
            if amount > 0:
                room.hp += amount
                room.repaired += amount
                crew.repair_cooldown = REPAIR_INTERVAL - 1
                events.append(
                    Event(
                        frame=frame,
                        type="crew_repair",
                        side=ship.side,
                        room=room.instance_id,
                        data={
                            "crew": crew.instance_id,
                            "amount": amount,
                            "hp": room.hp,
                        },
                    )
                )
    return events


def tick_medical(ship: Ship, frame: int) -> list[Event]:
    """Heal crew standing in powered medical rooms on their cooldown."""
    events: list[Event] = []
    for room in ship.rooms.values():
        if room.design.room_type != "Medical" or room.design.healing <= 0:
            continue
        patients = [
            crew
            for crew in ship.crew
            if crew.room_instance_id == room.instance_id
            and 0 < crew.hp < crew.hp_max
            and (not crew.side or crew.side == ship.side)
        ]
        if room.assigned_power <= 0 or room.hp <= 0 or not patients:
            room.heal_cooldown = 0
            continue
        if room.heal_cooldown > 0:
            room.heal_cooldown -= 1
            continue
        room.heal_cooldown = max(0, room.design.cooldown_frames - 1)
        for crew in patients:
            amount = min(room.design.healing, crew.hp_max - crew.hp)
            crew.hp += amount
            events.append(
                Event(
                    frame=frame,
                    type="crew_heal",
                    side=ship.side,
                    room=room.instance_id,
                    data={
                        "crew": crew.instance_id,
                        "amount": amount,
                        "hp": crew.hp,
                    },
                )
            )
    return events
