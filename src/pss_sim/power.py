"""Power allocation and usable-room-power rules."""

from __future__ import annotations

from .model import Room, Ship


def max_usable_power(room: Room) -> int:
    if room.design.power_gen:
        return 0
    return max(
        0,
        min(room.assigned_power, room.design.power_use, room.hp // 100),
    )


def allocate_power(ship: Ship) -> None:
    generation = sum(
        room.design.power_gen * room.hp // room.hp_max
        for room in ship.rooms.values()
        if room.hp > 0 and room.hp_max > 0
    )
    for room in ship.rooms.values():
        if room.design.power_gen:
            room.assigned_power = 0
        else:
            requested = (
                room.desired_power
                if room.desired_power >= 0
                else room.assigned_power
            )
            room.assigned_power = max(
                0,
                min(requested, room.design.power_use, room.hp // 100),
            )

    total = sum(room.assigned_power for room in ship.rooms.values())
    for room in reversed(list(ship.rooms.values())):
        if total <= generation:
            break
        if room.design.power_gen:
            continue
        cut = min(room.assigned_power, total - generation)
        room.assigned_power -= cut
        total -= cut
