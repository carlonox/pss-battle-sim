"""Parse pixyship builder URLs and validate ship layouts."""

from __future__ import annotations

from dataclasses import dataclass
from urllib.parse import parse_qs, urlparse

from .combat import engine_evasion_capacity
from .data import DataError, DataStore
from .model import Room, Ship, ShipSpec, room_hp_max


class BuilderError(Exception):
    """Raised when a builder URL is malformed or names an unknown design."""


class LayoutError(Exception):
    """Raised when rooms overlap, leave the hull or break level gates."""


@dataclass(frozen=True)
class RoomPlacement:
    x: int
    y: int
    design_id: int


@dataclass(frozen=True)
class ParsedBuilderURL:
    hull_id: int
    placements: tuple[RoomPlacement, ...]


def parse_builder_url(url: str) -> ParsedBuilderURL:
    parsed = urlparse(url)
    query = parse_qs(parsed.query)
    ship_values = query.get("ship", [])
    if len(ship_values) != 1:
        raise BuilderError("builder URL must contain exactly one ship parameter")
    try:
        hull_id = int(ship_values[0])
    except ValueError as exc:
        raise BuilderError(f"ship id is not an integer: {ship_values[0]}") from exc
    if hull_id <= 0:
        raise BuilderError(f"ship id must be positive: {hull_id}")

    room_values = query.get("rooms", [])
    if len(room_values) != 1 or not room_values[0]:
        raise BuilderError("builder URL must contain a non-empty rooms parameter")

    placements: list[RoomPlacement] = []
    seen: set[tuple[int, int, int]] = set()
    for chunk in room_values[0].split("-"):
        fields = chunk.split(",")
        if len(fields) != 3:
            raise BuilderError(f"invalid room placement: {chunk}")
        try:
            x, y, design_id = (int(field) for field in fields)
        except ValueError as exc:
            raise BuilderError(f"invalid room placement: {chunk}") from exc
        if x < 0 or y < 0:
            raise BuilderError(f"room coordinates must be non-negative: {chunk}")
        if design_id <= 0:
            raise BuilderError(f"room design id must be positive: {chunk}")
        key = (x, y, design_id)
        if key in seen:
            raise BuilderError(f"duplicate room placement: {chunk}")
        seen.add(key)
        placements.append(RoomPlacement(x, y, design_id))

    return ParsedBuilderURL(hull_id, tuple(placements))


def _floor_adjacent(left: Room, right: Room) -> bool:
    left_floor = left.y + left.design.height - 1
    right_floor = right.y + right.design.height - 1
    if left_floor != right_floor:
        return False
    return (
        left.x + left.design.width == right.x
        or right.x + right.design.width == left.x
    )


def _lift_adjacent(left: Room, right: Room) -> bool:
    return (
        left.design.room_type == "Lift"
        and right.design.room_type == "Lift"
        and left.x == right.x
        and abs(left.y - right.y) == 1
    )


def build_room_graph(rooms: dict[str, Room]) -> dict[str, set[str]]:
    graph: dict[str, set[str]] = {room_id: set() for room_id in rooms}
    items = list(rooms.values())
    for index, left in enumerate(items):
        for right in items[index + 1 :]:
            if _floor_adjacent(left, right) or _lift_adjacent(left, right):
                graph[left.instance_id].add(right.instance_id)
                graph[right.instance_id].add(left.instance_id)
    return graph


def build_ship(spec: ShipSpec, data: DataStore, side: str) -> Ship:
    parsed = parse_builder_url(spec.builder_url)
    try:
        hull = data.hull(parsed.hull_id)
    except DataError as exc:
        raise BuilderError(f"unknown hull design {parsed.hull_id}") from exc

    rooms: dict[str, Room] = {}
    occupied: set[tuple[int, int]] = set()
    shield_max = 0

    for index, placement in enumerate(parsed.placements):
        try:
            design = data.room(placement.design_id)
        except DataError as exc:
            raise BuilderError(
                f"unknown room design {placement.design_id}"
            ) from exc

        if design.min_ship_level > hull.level:
            raise LayoutError(
                f"{design.short_name} requires ship level "
                f"{design.min_ship_level}, hull is {hull.level}"
            )

        cells: list[tuple[int, int]] = []
        for dx in range(design.width):
            for dy in range(design.height):
                x = placement.x + dx
                y = placement.y + dy
                if x >= hull.columns or y >= hull.rows:
                    raise LayoutError(
                        f"{design.short_name} at {placement.x},{placement.y} "
                        "leaves the hull"
                    )
                if hull.mask[y * hull.columns + x] != "1":
                    raise LayoutError(
                        f"{design.short_name} at {placement.x},{placement.y} "
                        "is outside the hull mask"
                    )
                if (x, y) in occupied:
                    raise LayoutError(
                        f"{design.short_name} at {placement.x},{placement.y} "
                        "overlaps another room"
                    )
                cells.append((x, y))

        occupied.update(cells)
        key = f"{placement.x},{placement.y}"
        override = spec.room_overrides.get(key)
        hp_max = room_hp_max(design)
        assigned_power = override.power if override is not None else 0
        if design.power_gen:
            assigned_power = 0
        else:
            assigned_power = max(0, min(assigned_power, design.power_use))
        ammo_design_id = override.ammo if override is not None else 0
        ammo_name = ""
        if ammo_design_id > 0:
            try:
                ammo_name = data.missile(ammo_design_id).name
            except DataError:
                ammo_name = ""
        room = Room(
            instance_id=f"{side}-{index}",
            design=design,
            x=placement.x,
            y=placement.y,
            hp_max=hp_max,
            hp=hp_max,
            assigned_power=assigned_power,
            reload_remaining=design.reload_frames,
            target_instance_id=None,
            ai=list(override.ai) if override is not None else [],
            ammo_design_id=ammo_design_id,
            hp_initial=hp_max,
            power_initial=assigned_power,
            ammo_initial=ammo_design_id,
            ammo_name=ammo_name,
            desired_power=assigned_power,
        )
        rooms[room.instance_id] = room
        if design.room_type == "Shield":
            shield_max += design.capacity * 100

    placed_keys = {f"{placement.x},{placement.y}" for placement in parsed.placements}
    unknown_overrides = set(spec.room_overrides) - placed_keys
    if unknown_overrides:
        raise LayoutError(
            "room overrides reference missing placements: "
            + ", ".join(sorted(unknown_overrides))
        )

    ship = Ship(
        side=side,
        hull_design=hull,
        rooms=rooms,
        crew=[],
        hull_max=hull.hp,
        hull=hull.hp,
        shield_max=shield_max,
        shield=shield_max,
        room_graph=build_room_graph(rooms),
    )
    ship.evasion_max = engine_evasion_capacity(ship)
    ship.evasion = ship.evasion_max
    ship.evasion_initial = ship.evasion
    ship.evasion_max_initial = ship.evasion_max
    return ship
